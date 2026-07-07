#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
taiger_strategy 超参数搜索（阶段1 重做版）。

用户阶段1新需求（见 docs/开发任务2.md）：
  - 信号参数收紧：放量大涨日 量≥前20~30日均量×2倍 且 涨幅>8%；二次放量 量≥首次×1.5 且 破首次高点。
  - 在"突破日第二天"买入（B+1 买入），不再是 B 日收盘买入。
  - 为提高胜率/收益，允许降低入选频率（每 10~20 天出 1 次信号即可）。
  - 交付一张图：不同参数组合下，信号频率 vs 隔天/隔两天卖的平均收益率。

本脚本对每组超参 + 回测维度组合：
  1. 在股票池深历史上 generate_signals() 枚举所有"二次放量大涨突破"B 日；
  2. 应用趋势过滤(trend_ma) + 按买入时机(buy_mode)确定买入日 buy_idx 与买入价；
  3. 对每个信号算 买入后隔 1 / 2 / 3 个交易日卖出的净收益(扣双边成本)；
     ★ forward 相对【买入日】计算：sell_idx = buy_idx + fwd（修复旧版 b1_open 时 f1 误算成同日的 bug）。
  4. 统计：信号数 / 有信号天 / 入选频率 / 三持有期的 胜率/均收/中位/夏普。
按 f2(隔两天卖)收益率排名（胜率优先≥0.55、信号数≥10），全部结果落盘 strategy_recall/tiger_strategy/。
另生成 频率-收益 散点图 frequency_vs_return.html（纯 HTML+SVG，无 matplotlib 依赖）。

回测维度（params 中，非策略超参）：
  - buy_mode: 'b1_open'(B+1开盘买入,默认) / 'b1_close'(B+1收盘买入) / 'b_close'(B收盘买入,对照)
  - trend_ma: None / 20 / 60 —— B日收盘须站上该均线才入选(趋势过滤)

用法：
    python tune_taiger.py --grid stage1 --universe csi300    # 阶段1严格参数网格(288组)
    python tune_taiger.py --grid enhanced --universe csi300   # 旧宽松网格(对照)
"""
import os
import sys
import json
import time
import itertools
import argparse
import csv

try:
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
except Exception:
    pass

for _k in ('HTTP_PROXY', 'HTTPS_PROXY', 'http_proxy', 'https_proxy', 'ALL_PROXY', 'all_proxy'):
    os.environ.pop(_k, None)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import numpy as np
import asyncio

from config.strategy_config import STRATEGY_PARAMS
from config.stock_universe import get_universe_stocks
from src.data.history_fetcher import DeepHistoryFetcher, fetch_benchmark_history_sync
from src.analysis.strategies.taiger_strategy import TaigerStrategy

# ===================== 全局配置 =====================
HISTORY_COUNT = 320
MAX_CONCURRENT = 20
COST_BPS = 5.0
FORWARD_DAYS = [1, 2, 3]
BENCHMARK_SYM = 'sh000300'
RECENT_DAYS_FIXED = 3
OUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                       'strategy_recall', 'tiger_strategy')

# 阶段1：用户允许低频，不再用频率做硬约束；改用统计显著性 + 胜率下限
MIN_SIGNALS = 10            # 样本下限：信号数 < 此值不计入"最优"候选(避免小样本偶然)
WIN_RATE_FLOOR = 0.55       # 胜率下限：f2 胜率 >= 此值才优先选为最优

# ===================== 参数网格 =====================
# 阶段1：严格参数(对齐用户新spec) + B+1买入 + 低频可接受
GRID_STAGE1 = {
    'buy_mode': ['b1_open', 'b1_close'],      # 用户: 突破日第二天买入
    'trend_ma': [None, 20],                    # 趋势过滤
    'price_change_pct': [8.0, 9.0, 10.0],      # 用户: 涨幅>8%
    'volume_mult': [2.0, 2.5],                 # 用户: 量≥2倍均量
    'retest_volume_mult': [1.5, 2.0],          # 用户: 二次量≥1.5倍首次
    'volume_avg_days': [20, 30],               # 用户: 前20-30日均量
    'lookback_days': [40, 60, 90],             # A→B 窗口(洗盘可数周)
}   # 2*2*3*2*2*2*3 = 288

# 诊断：严格参数 + B日收盘买入(对照B+1)，隔离"第二天买入"本身的影响
GRID_DIAG = {
    'buy_mode': ['b_close'],                  # 对照组：B日收盘买入(非B+1)
    'trend_ma': [None, 20],
    'price_change_pct': [8.0, 9.0, 10.0],
    'volume_mult': [2.0, 2.5],
    'retest_volume_mult': [1.5, 2.0],
    'volume_avg_days': [20, 30],
    'lookback_days': [40, 90],
}   # 1*2*3*2*2*2*2 = 48

# 底部分位调优：严格参数 + 底部前提(扫分位/窗口)，找能保信号又改善收益的设置
GRID_BOTTOM = {
    'buy_mode': ['b1_close', 'b1_open'],
    'price_change_pct': [8.0, 9.0],          # 严格(用户spec)
    'volume_mult': [2.0],
    'retest_volume_mult': [1.5],
    'volume_avg_days': [20],
    'lookback_days': [40],
    'trend_ma': [None],
    'bottom_enabled': [True],
    'bottom_quantile': [0.5, 0.6, 0.7, 0.8], # 0.5=下半区, 0.8=仅滤掉顶部20%
    'bottom_lookback': [40, 60],
}   # 2*2*1*1*1*1*1*1*4*2 = 32

# 放宽参数 + 底部前提：测底部过滤对"已知可用"的放宽策略是否有加持
GRID_RELAXED_BOTTOM = {
    'buy_mode': ['b_close', 'b1_close'],
    'trend_ma': [None],
    'price_change_pct': [6.0],
    'volume_mult': [1.2],
    'retest_volume_mult': [1.0],
    'volume_avg_days': [5],
    'lookback_days': [20],
    'bottom_enabled': [False, True],
    'bottom_quantile': [0.5, 0.6, 0.7],
    'bottom_lookback': [60],
}   # 2*1*1*1*1*1*1*2*3*1 = 12

# 真实洗盘条件（阶段1第4轮）：在已标定最优(放宽+底部q0.6)上叠加"A→B间须实质回撤"。
# 对照 washout_enabled=False(基线) vs True(开洗盘)，并扫回撤阈值 -2%/-3%/-5%。
GRID_WASHOUT = {
    'buy_mode': ['b1_close', 'b_close'],            # B+1收(最优) vs B收(对照)
    'trend_ma': [None],
    'price_change_pct': [6.0],
    'volume_mult': [1.2],
    'retest_volume_mult': [1.0],
    'volume_avg_days': [5],
    'lookback_days': [20],
    'bottom_enabled': [True],
    'bottom_quantile': [0.6],
    'bottom_lookback': [60],
    'washout_enabled': [False, True],               # 关(基线) vs 开
    'washout_min_drawdown_pct': [-2.0, -3.0, -5.0], # 开时：A→B最低 ≤ A收盘×(1+pct/100)
}   # 2*1*1*1*1*1*1*1*1*1*2*3 = 12

# 入场确认（阶段1第5轮）：在第4轮最优(放宽+底部q0.6+洗盘-3%)上叠加"B+1须站上B收盘才买"。
# 对照 entry_confirm=False(基线) vs True(B+1确认)。B+1收/B+1开 两种买入时机各测。
# 注：入场确认是执行端逻辑(与buy_mode同层)，不进策略常量。
GRID_ENTRY_CONFIRM = {
    'buy_mode': ['b1_close', 'b1_open'],            # 用户spec=第二天买入
    'trend_ma': [None],
    'price_change_pct': [6.0],
    'volume_mult': [1.2],
    'retest_volume_mult': [1.0],
    'volume_avg_days': [5],
    'lookback_days': [20],
    'bottom_enabled': [True],
    'bottom_quantile': [0.6],
    'bottom_lookback': [60],
    'washout_enabled': [True],
    'washout_min_drawdown_pct': [-3.0],
    'entry_confirm': [False, True],                 # 关(基线) vs B+1站上B收盘才买
}   # 2*1*1*1*1*1*1*1*1*1*1*1*2 = 4

GRID_PROBE = {
    'price_change_pct': [4.0, 5.0, 7.0, 9.0],
    'volume_mult': [1.5, 2.0],
    'retest_volume_mult': [1.0, 1.5],
    'lookback_days': [40],
    'volume_avg_days': [10],
}   # 16

GRID_FULL = {
    'price_change_pct': [3.0, 4.0, 5.0, 6.0, 7.0, 9.0],
    'volume_mult': [1.2, 1.3, 1.5, 1.8, 2.0],
    'retest_volume_mult': [1.0, 1.2, 1.5],
    'lookback_days': [20, 30, 40, 60],
    'volume_avg_days': [5, 10],
}   # 720

# 增强：买入时机 × 趋势过滤 × 超参(聚焦甜点区)
GRID_ENHANCED = {
    'buy_mode': ['b_close', 'b1_open'],
    'trend_ma': [None, 20, 60],
    'price_change_pct': [5.0, 6.0, 7.0],
    'volume_mult': [1.2, 1.5],
    'retest_volume_mult': [1.0, 1.2],
    'lookback_days': [20, 40],
    'volume_avg_days': [5, 10],
}   # 2*3*3*2*2*2*2 = 288

# 全A股缩减网格(控时)
GRID_ASHARE = {
    'buy_mode': ['b_close', 'b1_open'],
    'trend_ma': [None, 20],
    'price_change_pct': [6.0, 7.0],
    'volume_mult': [1.2, 1.5],
    'retest_volume_mult': [1.0, 1.2],
    'lookback_days': [20],
    'volume_avg_days': [5],
}   # 32


def load_history(universe):
    records = get_universe_stocks(universe, as_dataframe=False)
    codes = [r['code'] for r in records]
    print(f"[历史] 股票池 {universe}: {len(codes)} 只", flush=True)
    fetcher = DeepHistoryFetcher(max_concurrent=MAX_CONCURRENT, count=HISTORY_COUNT)
    history_map = asyncio.run(fetcher.fetch_many(codes))
    bench = fetch_benchmark_history_sync(BENCHMARK_SYM, count=HISTORY_COUNT)
    total_days = len(bench) if bench is not None else HISTORY_COUNT
    print(f"[历史] 深历史 {len(history_map)}/{len(codes)} 只; 基准 {BENCHMARK_SYM}: "
          f"{'有' if bench is not None else '无'} ({total_days} 日)", flush=True)
    return history_map, bench, total_days


def _compute_entries(params, history_map, bench):
    """枚举信号 → 趋势过滤 → 算买入日 buy_idx 与买入价。

    返回 entries: [(code, sig, buy_price, buy_idx)]。
    buy_idx = b (b_close) 或 b+1 (b1_open / b1_close)，forward 相对它计算。
    """
    STRATEGY_PARAMS['taiger_strategy'] = params
    strat = TaigerStrategy()
    buy_mode = params.get('buy_mode', 'b_close')
    trend_ma = params.get('trend_ma', None)
    entry_confirm = params.get('entry_confirm', False)  # 入场确认：B+1 须站上 B 收盘才买

    entries = []
    for code, hist in history_map.items():
        try:
            sigs = strat.generate_signals(code, hist, benchmark_closes=bench)
        except Exception:
            sigs = []
        if not sigs:
            continue
        closes = hist.closes
        opens = getattr(hist, 'opens', None)
        n = len(closes)
        for sig in sigs:
            b = sig.signal_index
            if b < 0 or b >= n:
                continue
            # 趋势过滤：B 日收盘须站上 trend_ma 均线
            if trend_ma:
                if b < trend_ma:
                    continue
                ma = float(np.mean(closes[b - trend_ma:b]))
                if not (closes[b] > ma):
                    continue
            # 买入日与买入价
            if buy_mode == 'b1_open':
                buy_idx = b + 1
                if buy_idx >= n:
                    continue
                if opens is not None and buy_idx < len(opens) and opens[buy_idx] > 0:
                    buy = float(opens[buy_idx])
                else:
                    buy = float(closes[buy_idx])
            elif buy_mode == 'b1_close':
                buy_idx = b + 1
                if buy_idx >= n:
                    continue
                buy = float(closes[buy_idx])
            else:  # b_close
                buy_idx = b
                buy = float(closes[b])
            if buy <= 0:
                continue
            # 入场确认（实验F，执行端逻辑，不进策略常量）：
            #   b1_close: B+1 收盘须 > B 收盘（突破次日维持强势，过滤高开低走）
            #   b1_open : B+1 开盘须 > B 收盘（跳空确认）
            #   b_close : 不适用（买入时无 B+1 信息），忽略
            if entry_confirm and buy_mode in ('b1_close', 'b1_open'):
                if buy_mode == 'b1_close':
                    if closes[buy_idx] <= closes[b]:
                        continue
                else:  # b1_open
                    if opens is None or buy_idx >= len(opens) or opens[buy_idx] <= closes[b]:
                        continue
            entries.append((code, sig, buy, buy_idx))
    return entries


def evaluate(params, history_map, bench, total_days):
    """对一组参数：枚举信号 + 趋势过滤 + 买入 + 算 forward=1/2/3 收益 + 统计。

    forward 相对买入日 buy_idx：sell_idx = buy_idx + fwd。
    """
    entries = _compute_entries(params, history_map, bench)
    cost = COST_BPS / 1e4
    buy_mode = params.get('buy_mode', 'b_close')
    trend_ma = params.get('trend_ma', None)

    sig_dates = set(sig.signal_date for _, sig, _, _ in entries)
    res = {
        'params': dict(params),
        'buy_mode': buy_mode,
        'trend_ma': trend_ma,
        'total_signals': len(entries),
        'signal_days': len(sig_dates),
        'total_days': total_days,
        'signals_per_day': round(len(entries) / total_days, 4) if total_days else 0.0,
        'days_per_signal_day': round(total_days / len(sig_dates), 2) if sig_dates else 9999.0,
        'forward': {},
    }

    for fwd in FORWARD_DAYS:
        rets = []
        for code, sig, buy, buy_idx in entries:
            closes = history_map[code].closes
            sell_idx = buy_idx + fwd          # ★ 相对买入日
            if sell_idx >= len(closes):
                continue
            sell = float(closes[sell_idx])
            net = sell / buy - 1.0 - 2 * cost
            rets.append(net)
        if rets:
            arr = np.array(rets, dtype=float)
            std = float(np.std(arr, ddof=1)) if len(arr) > 1 else 0.0
            res['forward'][str(fwd)] = {
                'valid': len(rets),
                'win_rate': round(float(np.mean(arr > 0)), 4),
                'avg_return_pct': round(float(np.mean(arr)) * 100, 2),
                'median_return_pct': round(float(np.median(arr)) * 100, 2),
                'max_return_pct': round(float(np.max(arr)) * 100, 2),
                'min_return_pct': round(float(np.min(arr)) * 100, 2),
                'sharpe': round(float(np.mean(arr) / std), 3) if std > 0 else 0.0,
            }
        else:
            res['forward'][str(fwd)] = {
                'valid': 0, 'win_rate': 0.0, 'avg_return_pct': 0.0,
                'median_return_pct': 0.0, 'max_return_pct': 0.0,
                'min_return_pct': 0.0, 'sharpe': 0.0,
            }
    return res


def collect_best_trades(params, history_map, bench):
    """对最优参数重新枚举信号，逐笔算 f1/f2/f3 买卖价与收益（forward 相对买入日）。"""
    entries = _compute_entries(params, history_map, bench)
    cost = COST_BPS / 1e4
    rows = []
    for code, sig, buy, buy_idx in entries:
        closes = history_map[code].closes
        row = {
            'code': code, 'signal_date': sig.signal_date,
            'buy_price': round(buy, 4), 'score': round(sig.score, 3),
            'vol_ratio': round(sig.values.get('vol_ratio', sig.score), 3),
        }
        for fwd in FORWARD_DAYS:
            sell_idx = buy_idx + fwd
            if sell_idx < len(closes):
                sell = float(closes[sell_idx])
                row[f'sell_f{fwd}'] = round(sell, 4)
                row[f'ret_f{fwd}_pct'] = round((sell / buy - 1.0 - 2 * cost) * 100, 2)
            else:
                row[f'sell_f{fwd}'] = ''
                row[f'ret_f{fwd}_pct'] = ''
        rows.append(row)
    rows.sort(key=lambda r: r['signal_date'])
    return rows


def _fmt_buy(m):
    return {'b_close': 'B收', 'b1_open': 'B1开', 'b1_close': 'B1收'}.get(m, m)


def _fmt_trend(t):
    return '无' if t is None else f'MA{t}'


def _pick_best(results):
    """选最优：信号数>=MIN_SIGNALS 且 f2胜率>=WIN_RATE_FLOOR 中 f2均收最高；
    否则信号数>=MIN_SIGNALS 中 f2均收最高；再否则全体 f2均收最高。"""
    def f2(r):
        return r['forward']['2']

    pool = [r for r in results if r['total_signals'] >= MIN_SIGNALS]
    if not pool:
        pool = list(results)
    candidates = [r for r in pool if f2(r)['win_rate'] >= WIN_RATE_FLOOR and f2(r)['valid'] >= MIN_SIGNALS]
    if candidates:
        return max(candidates, key=lambda r: f2(r)['avg_return_pct'])
    return max(pool, key=lambda r: f2(r)['avg_return_pct']) if pool else None


def save_chart_html(results, best, out_path, grid_name, universe):
    """生成 频率 vs 平均收益率 散点图 (HTML+SVG，无依赖)。

    x = 每 N 个交易日出 1 天信号（越小越频繁）；y = 平均收益率(%)。
    两个系列：f1(隔天卖) / f2(隔两天卖)；点透明度=胜率；黄带=用户允许区(10-20天/信号)。
    """
    valid = [r for r in results
             if r['signal_days'] > 0 and r['forward']['1']['valid'] > 0 and r['forward']['2']['valid'] > 0]
    if not valid:
        with open(out_path, 'w', encoding='utf-8') as f:
            f.write('<!doctype html><meta charset="utf-8"><p>无有效数据点</p>')
        return

    def lbl(r):
        p = r['params']
        f1, f2d = r['forward']['1'], r['forward']['2']
        bot = ""
        if 'bottom_enabled' in p:
            bot = f" bot={'on' if p.get('bottom_enabled') else 'off'}q{p.get('bottom_quantile')}"
        wo = ""
        if 'washout_enabled' in p:
            wo = f" wo={'on'+str(p.get('washout_min_drawdown_pct')) if p.get('washout_enabled') else 'off'}"
        ec = ""
        if 'entry_confirm' in p:
            ec = f" ec={'on' if p.get('entry_confirm') else 'off'}"
        return (f"buy={_fmt_buy(r['buy_mode'])} trend={_fmt_trend(r['trend_ma'])} "
                f"pc{p['price_change_pct']} vm{p['volume_mult']} rvm{p['retest_volume_mult']} "
                f"va{p['volume_avg_days']} lb{p['lookback_days']}{bot}{wo}{ec} | "
                f"sig={r['total_signals']} 每{r['days_per_signal_day']}天 | "
                f"f1 {f1['avg_return_pct']:+.2f}% wr{f1['win_rate']*100:.1f}% | "
                f"f2 {f2d['avg_return_pct']:+.2f}% wr{f2d['win_rate']*100:.1f}%")

    pts_f1 = [(r['days_per_signal_day'], r['forward']['1']['avg_return_pct'],
               r['forward']['1']['win_rate'], lbl(r)) for r in valid]
    pts_f2 = [(r['days_per_signal_day'], r['forward']['2']['avg_return_pct'],
               r['forward']['2']['win_rate'], lbl(r)) for r in valid]

    all_x = [p[0] for p in pts_f1 + pts_f2]
    all_y = [p[1] for p in pts_f1 + pts_f2]
    xmin, xmax = min(all_x), max(all_x)
    ymin, ymax = min(all_y), max(all_y)
    xpad = (xmax - xmin) * 0.05 or 1.0
    ypad = (ymax - ymin) * 0.1 or 0.5
    xmin = max(0, xmin - xpad)
    xmax = xmax + xpad
    ymin = ymin - ypad
    ymax = ymax + ypad

    W, H = 980, 640
    m_l, m_r, m_t, m_b = 72, 30, 56, 64
    pw = W - m_l - m_r
    ph = H - m_t - m_b

    def sx(x):
        return m_l + (x - xmin) / (xmax - xmin) * pw

    def sy(y):
        return m_t + (1 - (y - ymin) / (ymax - ymin)) * ph

    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" '
           f'style="font-family: sans-serif; max-width: 100%;">']
    svg.append(f'<rect width="{W}" height="{H}" fill="#fafafa"/>')
    svg.append(f'<text x="{W/2:.0f}" y="26" text-anchor="middle" font-size="15" font-weight="bold">'
               f'taiger策略: 信号频率 vs 平均收益率 (池={universe}, 网格={grid_name}, {len(valid)}组有效)</text>')

    # 用户允许频率带 10-20 天/信号
    if xmax > 10:
        x1, x2 = sx(max(xmin, 10)), sx(min(xmax, 20))
        if x2 > x1:
            svg.append(f'<rect x="{x1:.1f}" y="{m_t}" width="{x2-x1:.1f}" height="{ph}" '
                       f'fill="#fff3cd" opacity="0.55"/>')
            svg.append(f'<text x="{(x1+x2)/2:.1f}" y="{m_t+13}" text-anchor="middle" '
                       f'font-size="10" fill="#856404">用户允许区(10-20天/信号)</text>')

    # 坐标轴
    svg.append(f'<line x1="{m_l}" y1="{m_t+ph}" x2="{m_l+pw}" y2="{m_t+ph}" stroke="#333"/>')
    svg.append(f'<line x1="{m_l}" y1="{m_t}" x2="{m_l}" y2="{m_t+ph}" stroke="#333"/>')
    if ymin < 0 < ymax:
        y0 = sy(0)
        svg.append(f'<line x1="{m_l}" y1="{y0:.1f}" x2="{m_l+pw}" y2="{y0:.1f}" '
                   f'stroke="#bbb" stroke-dasharray="4 3"/>')
        svg.append(f'<text x="{m_l-6}" y="{y0-3:.1f}" text-anchor="end" font-size="9" fill="#888">0%</text>')

    # x 刻度
    for t in np.linspace(xmin, xmax, 7):
        svg.append(f'<line x1="{sx(t):.1f}" y1="{m_t+ph}" x2="{sx(t):.1f}" y2="{m_t+ph+5}" stroke="#333"/>')
        svg.append(f'<text x="{sx(t):.1f}" y="{m_t+ph+18}" text-anchor="middle" font-size="10">'
                   f'{t:.1f}</text>')
    svg.append(f'<text x="{m_l+pw/2:.0f}" y="{H-14}" text-anchor="middle" font-size="12">'
               f'信号频率: 每 N 个交易日出 1 天信号 (越小越频繁 →)</text>')
    # y 刻度
    for t in np.linspace(ymin, ymax, 7):
        svg.append(f'<line x1="{m_l-5}" y1="{sy(t):.1f}" x2="{m_l}" y2="{sy(t):.1f}" stroke="#333"/>')
        svg.append(f'<text x="{m_l-8}" y="{sy(t)+3:.1f}" text-anchor="end" font-size="10">'
                   f'{t:.2f}%</text>')
    svg.append(f'<text x="20" y="{m_t+ph/2:.0f}" text-anchor="middle" font-size="12" '
               f'transform="rotate(-90 20 {m_t+ph/2:.0f})">平均收益率 (%)</text>')

    # 散点
    def circles(pts, color, name, legend_y):
        svg.append(f'<text x="{m_l+pw-150}" y="{legend_y}" font-size="11" fill="{color}">'
                   f'● {name}</text>')
        for x, y, wr, lb in pts:
            op = 0.20 + 0.70 * wr
            svg.append(f'<circle cx="{sx(x):.1f}" cy="{sy(y):.1f}" r="4.5" fill="{color}" '
                       f'fill-opacity="{op:.2f}" stroke="{color}" stroke-width="0.6">'
                       f'<title>{lb}</title></circle>')
    circles(pts_f1, '#1f77b4', 'f1 隔天卖', m_t + 14)
    circles(pts_f2, '#ff7f0e', 'f2 隔两天卖', m_t + 30)

    # 标注最优
    if best is not None and best['signal_days'] > 0:
        bx, by = best['days_per_signal_day'], best['forward']['2']['avg_return_pct']
        svg.append(f'<circle cx="{sx(bx):.1f}" cy="{sy(by):.1f}" r="9" fill="none" '
                   f'stroke="#d62728" stroke-width="2"><title>最优: {lbl(best)}</title></circle>')
        svg.append(f'<text x="{sx(bx)+12:.1f}" y="{sy(by)-8:.1f}" font-size="10" fill="#d62728" '
                   f'font-weight="bold">最优</text>')

    svg.append('</svg>')
    note = (f'<p style="font-family:sans-serif; font-size:12px; color:#444;">'
            f'每个点=一组超参组合；<b>悬停</b>看完整参数与指标；'
            f'点<b>透明度=胜率</b>(越实胜率越高)；'
            f'<span style="background:#fff3cd;padding:0 4px;">黄带</span>=用户允许的低频区(10-20天/信号)；'
            f'<span style="color:#d62728;">红圈</span>=选定最优参数。'
            f'<br>横轴: 每 N 个交易日出 1 天信号(越小=越频繁)；纵轴: 平均收益率(%, 扣双边{COST_BPS}bps成本)。</p>')
    html = f'<!doctype html><html><head><meta charset="utf-8"><title>taiger 频率-收益</title></head><body>{"".join(svg)}{note}</body></html>'
    with open(out_path, 'w', encoding='utf-8') as f:
        f.write(html)


def save_results(results, history_map, bench, grid_name, elapsed, universe):
    os.makedirs(OUT_DIR, exist_ok=True)

    def f2(r):
        return r['forward']['2']

    ranked_all = sorted(results, key=lambda r: f2(r)['avg_return_pct'], reverse=True)
    best = _pick_best(results)

    # 1) all_runs.jsonl
    with open(os.path.join(OUT_DIR, 'all_runs.jsonl'), 'w', encoding='utf-8') as f:
        for r in results:
            f.write(json.dumps(r, ensure_ascii=False) + '\n')

    # 2) ranking.md (按 f2 排序)
    lines = []
    lines.append(f"# taiger_strategy 超参搜索排名（{grid_name} 网格，{len(results)} 组）\n")
    lines.append(f"- 股票池: {universe}  深历史: {HISTORY_COUNT} 日  成本: 双边 {COST_BPS}bps")
    lines.append(f"- buy_mode: B收=B日收盘 / B1开=B+1日开盘 / B1收=B+1日收盘 (用户spec=第二天买入)")
    lines.append(f"- trend_ma: B日收盘须站上该均线(趋势过滤)")
    lines.append(f"- forward 相对【买入日】计算: sell_idx=buy_idx+fwd (f1=买入次日, f2=后两天, f3=后三天)")
    lines.append(f"- 排序: forward=2 隔两天卖出均收 降序；用户允许低频(10-20天/信号可接受)\n")
    lines.append("| 排名 | buy | trend | pc% | vm | rvm | lb | va | 信号数 | 有信号天 | 每N天1天 | f1均收% | f1胜率 | f2均收% | f2胜率 | f3均收% | f3胜率 | f3夏普 |")
    lines.append("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for i, r in enumerate(ranked_all[:80], 1):
        p = r['params']
        f1, f2d, f3d = r['forward']['1'], r['forward']['2'], r['forward']['3']
        lines.append(
            f"| {i} | {_fmt_buy(r['buy_mode'])} | {_fmt_trend(r['trend_ma'])} | "
            f"{p['price_change_pct']} | {p['volume_mult']} | {p['retest_volume_mult']} | "
            f"{p['lookback_days']} | {p['volume_avg_days']} | "
            f"{r['total_signals']} | {r['signal_days']} | {r['days_per_signal_day']} | "
            f"{f1['avg_return_pct']:+.2f} | {f1['win_rate']*100:.1f}% | "
            f"{f2d['avg_return_pct']:+.2f} | {f2d['win_rate']*100:.1f}% | "
            f"{f3d['avg_return_pct']:+.2f} | {f3d['win_rate']*100:.1f}% | {f3d['sharpe']:.2f} |"
        )
    with open(os.path.join(OUT_DIR, 'ranking.md'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')

    # 3) best_params.json + 4) best_trades.csv
    if best is not None:
        with open(os.path.join(OUT_DIR, 'best_params.json'), 'w', encoding='utf-8') as f:
            json.dump(best, ensure_ascii=False, indent=2, fp=f)
        trades = collect_best_trades(best['params'], history_map, bench)
        if trades:
            fields = ['code', 'signal_date', 'buy_price', 'score', 'vol_ratio']
            for fwd in FORWARD_DAYS:
                fields += [f'sell_f{fwd}', f'ret_f{fwd}_pct']
            with open(os.path.join(OUT_DIR, 'best_trades.csv'), 'w', encoding='utf-8-sig', newline='') as f:
                w = csv.DictWriter(f, fieldnames=fields)
                w.writeheader()
                w.writerows(trades)

    # 5) 频率-收益散点图 (HTML+SVG)
    chart_path = os.path.join(OUT_DIR, 'frequency_vs_return.html')
    save_chart_html(results, best, chart_path, grid_name, universe)

    # 6) summary.md
    sm = []
    sm.append("# taiger_strategy 超参搜索总结（阶段1 重做）\n")
    sm.append(f"- 运行时间: {time.strftime('%Y-%m-%d %H:%M:%S')}")
    sm.append(f"- 网格: {grid_name}  组合数: {len(results)}  用时: {elapsed:.1f}s")
    sm.append(f"- 股票池: {universe}  深历史: {HISTORY_COUNT} 日  成本: 双边 {COST_BPS}bps")
    sm.append(f"- forward 相对【买入日】计算(sell_idx=buy_idx+fwd)；买入时机含 B+1 开盘/收盘(用户spec)\n")
    sm.append(f"## 最优参数（信号数≥{MIN_SIGNALS} 且 f2胜率≥{WIN_RATE_FLOOR*100:.0f}% 优先，否则 f2均收最高）\n")
    if best is not None:
        p = best['params']
        f1, f2d, f3d = best['forward']['1'], best['forward']['2'], best['forward']['3']
        sm.append("```python")
        sm.append(f"buy_mode         = '{best['buy_mode']}'   # B1开=B+1开盘 / B1收=B+1收盘 / B收=B收盘")
        sm.append(f"trend_ma         = {best['trend_ma']}            # None/20/60 趋势过滤")
        sm.append(f"price_change_pct = {p['price_change_pct']}      # 放量大涨日 涨幅>该值(%)")
        sm.append(f"volume_mult      = {p['volume_mult']}       # 量 ≥ 该倍 × 前N日均量")
        sm.append(f"retest_volume_mult = {p['retest_volume_mult']}     # 二次量 ≥ 该倍 × 首次量")
        sm.append(f"volume_avg_days  = {p['volume_avg_days']}      # 前N个交易日均量")
        sm.append(f"lookback_days    = {p['lookback_days']}      # A→B 搜索窗口")
        sm.append("```")
        sm.append(f"- 信号数: {best['total_signals']}  有信号天: {best['signal_days']}  "
                  f"每 {best['days_per_signal_day']} 天出 1 天信号")
        sm.append(f"- 隔天卖(f1): 均收 {f1['avg_return_pct']:+.2f}%  胜率 {f1['win_rate']*100:.1f}%  夏普 {f1['sharpe']:.2f}")
        sm.append(f"- 隔两天卖(f2): 均收 {f2d['avg_return_pct']:+.2f}%  胜率 {f2d['win_rate']*100:.1f}%  夏普 {f2d['sharpe']:.2f}")
        sm.append(f"- 隔三天卖(f3): 均收 {f3d['avg_return_pct']:+.2f}%  胜率 {f3d['win_rate']*100:.1f}%  夏普 {f3d['sharpe']:.2f}")
    sm.append("\n## 频率分布\n")
    freq_buckets = {'<=5天': 0, '6-10天': 0, '11-20天': 0, '21-40天': 0, '>40天': 0}
    for r in results:
        if r['signal_days'] == 0:
            continue
        d = r['days_per_signal_day']
        if d <= 5:
            freq_buckets['<=5天'] += 1
        elif d <= 10:
            freq_buckets['6-10天'] += 1
        elif d <= 20:
            freq_buckets['11-20天'] += 1
        elif d <= 40:
            freq_buckets['21-40天'] += 1
        else:
            freq_buckets['>40天'] += 1
    for k, v in freq_buckets.items():
        sm.append(f"- 每 {k} 出 1 天信号: {v} 组")
    sm.append(f"\n## 图表\n- 频率-收益散点图: `strategy_recall/tiger_strategy/frequency_vs_return.html` (浏览器打开)")
    # 用户目标达成情况
    if results:
        meet = [r for r in results
                if f2(r)['avg_return_pct'] >= 5.0 and f2(r)['win_rate'] >= 0.60
                and r['total_signals'] >= MIN_SIGNALS]
        sm.append(f"\n## 用户目标(f2均收≥+5% 且 胜率≥60% 且 信号≥{MIN_SIGNALS})达成: {len(meet)} 组")
        if meet:
            meet.sort(key=lambda r: f2(r)['avg_return_pct'], reverse=True)
            for r in meet[:5]:
                p = r['params']; f2d = r['forward']['2']
                sm.append(f"  - {_fmt_buy(r['buy_mode'])}/{_fmt_trend(r['trend_ma'])} "
                          f"pc{p['price_change_pct']} vm{p['volume_mult']} rvm{p['retest_volume_mult']} "
                          f"lb{p['lookback_days']} va{p['volume_avg_days']} | "
                          f"sig{r['total_signals']} 每{r['days_per_signal_day']}天 | "
                          f"f2 {f2d['avg_return_pct']:+.2f}% wr{f2d['win_rate']*100:.1f}%")
    with open(os.path.join(OUT_DIR, 'summary.md'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(sm) + '\n')

    return best, ranked_all


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--grid', default='stage1',
                    choices=['probe', 'full', 'enhanced', 'ashare', 'stage1', 'diag', 'bottom', 'relaxed_bottom', 'washout', 'entry_confirm'])
    ap.add_argument('--universe', default='csi300',
                    help='股票池，逗号分隔，如 csi300 / a_share,etf / a_share')
    ap.add_argument('--tag', default=None,
                    help='输出子目录名；设置后产物落到 strategy_recall/tiger_strategy/<tag>/，不覆盖主目录')
    args = ap.parse_args()

    grid = {'probe': GRID_PROBE, 'full': GRID_FULL, 'enhanced': GRID_ENHANCED,
            'ashare': GRID_ASHARE, 'stage1': GRID_STAGE1, 'diag': GRID_DIAG,
            'bottom': GRID_BOTTOM, 'relaxed_bottom': GRID_RELAXED_BOTTOM,
            'washout': GRID_WASHOUT, 'entry_confirm': GRID_ENTRY_CONFIRM}[args.grid]
    global OUT_DIR
    if args.tag:
        OUT_DIR = os.path.join(OUT_DIR, args.tag)
    universe = [u.strip() for u in args.universe.split(',') if u.strip()]
    keys = list(grid.keys())
    combos = list(itertools.product(*[grid[k] for k in keys]))
    print(f"[搜索] 网格={args.grid} 组合数={len(combos)} 股票池={universe}", flush=True)
    print(f"[搜索] forward 相对买入日(sell_idx=buy_idx+fwd); buy_mode含B+1; 按f2排序", flush=True)

    history_map, bench, total_days = load_history(universe)

    results = []
    t0 = time.time()
    for i, combo in enumerate(combos, 1):
        params = dict(zip(keys, combo))
        params['recent_days'] = RECENT_DAYS_FIXED
        try:
            r = evaluate(params, history_map, bench, total_days)
        except Exception as e:
            print(f"  [{i}/{len(combos)}] 异常: {e}", flush=True)
            continue
        results.append(r)
        f2d = r['forward']['2']
        bot = ""
        if 'bottom_enabled' in params:
            bot = f" bot={'on' if params.get('bottom_enabled') else 'off'}q{params.get('bottom_quantile')}bl{params.get('bottom_lookback')}"
        wo = ""
        if 'washout_enabled' in params:
            wo = f" wo={'on'+str(params.get('washout_min_drawdown_pct')) if params.get('washout_enabled') else 'off'}"
        ec = ""
        if 'entry_confirm' in params:
            ec = f" ec={'on' if params.get('entry_confirm') else 'off'}"
        print(f"  [{i}/{len(combos)}] {_fmt_buy(r['buy_mode'])}/{_fmt_trend(r['trend_ma'])} "
              f"sig={r['total_signals']:4d} 每{r['days_per_signal_day']:5.1f}天 | "
              f"f1={r['forward']['1']['avg_return_pct']:+6.2f}% "
              f"f2={f2d['avg_return_pct']:+6.2f}%(wr{f2d['win_rate']*100:4.1f}%) "
              f"f3={r['forward']['3']['avg_return_pct']:+6.2f}% | "
              f"pc={params['price_change_pct']} vm={params['volume_mult']} "
              f"rvm={params['retest_volume_mult']} va={params['volume_avg_days']} lb={params['lookback_days']}{bot}{wo}{ec}",
              flush=True)
    elapsed = time.time() - t0
    print(f"\n[完成] {len(results)} 组, 用时 {elapsed:.1f}s, 均每组 {elapsed/max(len(results),1):.2f}s", flush=True)

    best, ranked_all = save_results(results, history_map, bench, args.grid, elapsed, universe)
    print(f"[落盘] {OUT_DIR}/", flush=True)
    if best is not None:
        p = best['params']
        f2d = best['forward']['2']
        print(f"\n[最优] buy={best['buy_mode']} trend={best['trend_ma']} "
              f"pc={p['price_change_pct']} vm={p['volume_mult']} rvm={p['retest_volume_mult']} "
              f"va={p['volume_avg_days']} lb={p['lookback_days']}", flush=True)
        print(f"        信号{best['total_signals']} 每{best['days_per_signal_day']}天1天 | "
              f"f2均收{f2d['avg_return_pct']:+.2f}% 胜率{f2d['win_rate']*100:.1f}% 夏普{f2d['sharpe']:.2f}",
              flush=True)
        print(f"[图表] {OUT_DIR}/frequency_vs_return.html", flush=True)


if __name__ == '__main__':
    main()
