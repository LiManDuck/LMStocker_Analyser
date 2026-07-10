#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""量化火车轨策略回测复盘生成器。

对一组 RailroadConfig + ReturnConfig 在深历史上枚举所有信号，逐信号生成 K线图 PNG
(标注信号日/买入/卖出) + 单股 MD，并汇总 total_analysis.md + stats.json + trades.csv。

不同超参组合 → 不同输出文件夹（recall_answer/<config_tag>/）。
"""

import os
import json
import csv
from datetime import datetime
from typing import Dict, List, Optional, Tuple, Any
import numpy as np

from src.visualization.candlestick import plot_candlestick
from .config import RailroadConfig, ReturnConfig
from .backtest import RailroadBacktester, Trade, BacktestStats
from .rps import compute_rps_matrix, make_rps_lookup

TABLE_TOP = 100


def config_tag(cfg: RailroadConfig, ret: ReturnConfig) -> str:
    """编码关键参数为文件夹名 tag。"""
    parts = [
        f"rps{cfg.rps_sum_min:g}",
        f"dd{cfg.max_drawdown_20d:g}",
        f"h{cfg.close_to_250d_high_min:g}",
        f"dedup{cfg.signal_dedup_bars}",
        f"to{'on' if cfg.enable_turnover_filter else 'off'}",
    ]
    if cfg.min_avg_turnover > 0:
        parts.append(f"min_to{cfg.min_avg_turnover / 1e8:g}yi")
    parts.append(f"buy-{ret.buy_mode}")
    parts.append(f"sell-{ret.sell_mode}")
    return "railroad_" + "_".join(parts)


def _chart_window(sig_idx: int, buy_idx: int, n: int,
                  k_before: int = 60, fwd_max: int = 10, tail_buffer: int = 5) -> Tuple[int, int]:
    """图窗口: 信号前k_before天 → 买入后fwd_max+tail_buffer天。"""
    start = max(0, sig_idx - k_before)
    end = min(n - 1, buy_idx + fwd_max + tail_buffer)
    if end < start:
        start, end = max(0, end), max(end, start)
    return start, end


def _build_markers(t: Trade, offset: int) -> List[Dict[str, Any]]:
    """构造K线markers(信号日 + 买入 + 各持有期卖出)。"""
    markers: List[Dict[str, Any]] = [
        {'index': t.signal_index - offset, 'kind': 'signal',
         'label': f'火车轨信号 RPS={t.rps120:.0f}+{t.rps250:.0f}',
         'price': t.close, 'tag': 'S'},
        {'index': t.buy_idx - offset, 'kind': 'buy', 'label': '买入',
         'price': t.buy_price, 'tag': 'b'},
    ]
    for fwd in sorted(t.forward.keys()):
        info = t.forward[fwd]
        sell_idx = t.buy_idx + fwd
        markers.append({
            'index': sell_idx - offset, 'kind': 'sell',
            'label': f'f{fwd}卖出', 'price': info['sell_price'],
            'tag': 's', 'ret_pct': info['ret_pct'], 'sid': f'f{fwd}',
        })
    return markers


def _hyperparam_str(cfg: RailroadConfig, ret: ReturnConfig, max_chars: int = 112) -> str:
    parts = [
        f"rps_sum_min={cfg.rps_sum_min:g}",
        f"rps_mode={cfg.rps_mode}",
        f"max_drawdown_20d={cfg.max_drawdown_20d}",
        f"close_to_250d_high_min={cfg.close_to_250d_high_min}",
        f"signal_dedup_bars={cfg.signal_dedup_bars}",
        f"turnover_filter={cfg.enable_turnover_filter}",
        f"min_avg_turnover={'off' if cfg.min_avg_turnover<=0 else f'{cfg.min_avg_turnover/1e8:g}亿'}",
        f"buy={ret.buy_mode}",
        f"sell={ret.sell_mode}",
        f"forward={list(ret.forward_days)}",
        f"cost={ret.cost_bps:g}bps",
    ]
    lines: List[str] = []
    cur = ""
    for p in parts:
        add = p if not cur else "  |  " + p
        if len(cur) + len(add) <= max_chars:
            cur += add
        else:
            lines.append(cur)
            cur = p
    if cur:
        lines.append(cur)
    return "\n".join(lines)


def _safe_name(code: str, date: str) -> str:
    return f"{str(code).replace('/', '_')}_{str(date).replace('/', '-')}"


def write_one_stock(t: Trade, hist, chart_dir: str,
                    cfg: RailroadConfig, ret: ReturnConfig) -> Tuple[str, str]:
    """单股K线PNG + 复盘MD。"""
    closes = np.asarray(hist.closes, dtype=float)
    opens = np.asarray(hist.opens, dtype=float) if getattr(hist, 'opens', None) is not None else closes.copy()
    highs = np.asarray(hist.highs, dtype=float)
    lows = np.asarray(hist.lows, dtype=float)
    vols = np.asarray(hist.volumes, dtype=float)
    dates = list(getattr(hist, 'dates', None) or [])
    n = len(closes)
    if n == 0 or t.signal_index < 0:
        return '', ''

    fwd_max = max(ret.forward_days) if ret.forward_days else 10
    start, end = _chart_window(t.signal_index, t.buy_idx, n, k_before=60, fwd_max=fwd_max)
    sl = slice(start, end + 1)
    markers = _build_markers(t, offset=start)

    base = _safe_name(t.code, t.signal_date)
    png_path = os.path.join(chart_dir, base + '.png')
    plot_candlestick(
        dates[sl], opens[sl], highs[sl], lows[sl], closes[sl], vols[sl],
        title=f"{t.code} {t.name}　信号={t.signal_date}　RPS={t.rps120:.0f}+{t.rps250:.0f}　收={t.close:.2f}",
        markers=markers, out_path=png_path, ma_lines=[10, 20, 250], figsize=(13, 7),
        marker_style='below_axis',
        hyperparams=_hyperparam_str(cfg, ret),
    )

    md_path = os.path.join(chart_dir, base + '.md')
    L = [
        f"# {t.code} {t.name} — 量化火车轨 信号复盘",
        "",
        f"- 信号日: **{t.signal_date}** 　买入日: **{t.buy_date}** ({ret.buy_mode})",
        f"- RPS120: {t.rps120:.1f} 　RPS250: {t.rps250:.1f} 　RPS和: {t.rps120 + t.rps250:.1f}",
        f"- 收盘价: {t.close:.2f} 　买入价: {t.buy_price:.2f}",
        f"- 距250日高点: {t.close_to_250d_high:.1f}% 　20日最大回撤: {t.max_drawdown_20d:.1f}%",
        "",
        f"![K线]({os.path.basename(png_path)})",
        "",
        f"## 各持有期收益（扣双边 {ret.cost_bps*2:.0f}bps 成本）",
        "| 持有期 | 卖出日 | 卖出价 | 净收益率 |",
        "|:--|:--|--:|--:|",
    ]
    for fwd in ret.forward_days:
        info = t.forward.get(fwd)
        if info:
            L.append(f"| f{fwd}(持{fwd}日) | {info['sell_date']} | {info['sell_price']:.2f} | {info['ret_pct']:+.2f}% |")
        else:
            L.append(f"| f{fwd}(持{fwd}日) | 越界 | - | - |")
    L += ["", "## 信号配置",
          "```json",
          json.dumps({'railroad': cfg.to_dict(), 'return': ret.to_dict()},
                     ensure_ascii=False, indent=2),
          "```", ""]
    with open(md_path, 'w', encoding='utf-8') as f:
        f.write("\n".join(L))
    return png_path, md_path


def _f2_ret(t: Trade) -> float:
    return t.forward.get(2, {}).get('ret_pct', float('-inf'))


def write_total_analysis(ranked: List[Trade], stats: BacktestStats,
                         cfg: RailroadConfig, ret: ReturnConfig,
                         out_dir: str, total_days: int, total_codes: int,
                         signal_days: int, total_signals: int = 0,
                         chart_count: int = 0) -> str:
    path = os.path.join(out_dir, 'total_analysis.md')
    freq = f"每 {total_days / signal_days:.2f} 天 1 信号" if signal_days else "无信号"
    total_signals = total_signals or len(ranked)
    L = [
        "# 量化火车轨策略 回测汇总 (total_analysis)",
        "",
        f"- 生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"- 股票池: {total_codes} 只 　深历史: {total_days} 日 　成本: 双边 {ret.cost_bps*2:.0f}bps",
        f"- 总信号数: {stats.total_signals} 　有信号交易日: {signal_days} 　频率: {freq}",
        f"- K线图: {chart_count} 张 　完整逐笔: `trades.csv` ({total_signals} 笔)",
        "",
        "## 策略条件（陶博士 SXHCG 公式拆解）",
        "| 条件组 | 含义 | 配置值 |",
        "|:--|:--|:--|",
        f"| SXHCG1 | RPS120+RPS250 和 | > {cfg.rps_sum_min} |",
        f"| SXHCG2 | 均线多头排列 | MA20↑, 30日>MA250 25天+, 30日>MA200 25天+, 10日>MA20 9天+ |",
        f"| SXHCG3 | 回撤 | 20日回撤≤{cfg.max_drawdown_20d*100:.0f}%, 距250高≥{cfg.close_to_250d_high_min*100:.0f}% |",
        f"| SXHCG4 | 趋势 | MA10/20上升, MA10≥MA20 |",
        f"| SXHCG5 | 换手率(v3.0) | {'启用(' + str(cfg.max_turnover_rate) + '%)' if cfg.enable_turnover_filter else '关闭(2.0)'} |",
        f"| 去重 | BARSSINCEN | {cfg.signal_dedup_bars} 日内不重复 |",
        "",
        "## 配置",
        "```json",
        json.dumps({'railroad': cfg.to_dict(), 'return': ret.to_dict()},
                   ensure_ascii=False, indent=2),
        "```",
        "",
        "## 全局统计（按持有期）",
        "| 持有期 | 有效 | 胜率 | 均收 | 中位 | 最大盈 | 最大亏 | 夏普 |",
        "|:--|--:|--:|--:|--:|--:|--:|--:|",
    ]
    for fwd in stats.forward_days:
        p = stats.per_forward.get(fwd, {})
        L.append(
            f"| f{fwd}(持{fwd}日) | {p.get('valid', 0)} | "
            f"{p.get('win_rate', 0)*100:.1f}% | {p.get('avg_return_pct', 0):+.2f}% | "
            f"{p.get('median_return_pct', 0):+.2f}% | {p.get('max_return_pct', 0):+.2f}% | "
            f"{p.get('min_return_pct', 0):+.2f}% | {p.get('sharpe', 0):.3f} |"
        )
    L += ["", f"## 逐笔交易 Top {len(ranked)}（按 f2 收益降序；完整 {total_signals} 笔见 `trades.csv`）", "",
          "| 代码 | 名称 | 信号日 | 买入日 | RPS120 | RPS250 | RPS和 | 距250高% | f1 | f2 | f3 | f5 | f10 |",
          "|:--|:--|:--|:--|--:|--:|--:|--:|--:|--:|--:|--:|--:|"]

    def _g(t: Trade, f: int) -> str:
        i = t.forward.get(f)
        return f"{i['ret_pct']:+.2f}%" if i else "-"

    for t in ranked:
        L.append(f"| {t.code} | {t.name} | {t.signal_date} | {t.buy_date} | "
                 f"{t.rps120:.0f} | {t.rps250:.0f} | {t.rps120 + t.rps250:.0f} | "
                 f"{t.close_to_250d_high:.1f}% | {_g(t, 1)} | {_g(t, 2)} | {_g(t, 3)} | {_g(t, 5)} | {_g(t, 10)} |")
    L += ["",
          "_注: 收益已扣双边交易成本；f1/f2/f3/f5/f10 = 买入后持 1/2/3/5/10 个交易日卖出。_",
          f"_逐股 K线复盘见 `charts/` 子目录（{chart_count} 个信号 × PNG + MD，按 f2 降序）。_", ""]
    with open(path, 'w', encoding='utf-8') as f:
        f.write("\n".join(L))
    return path


def write_stats_json(stats: BacktestStats, cfg: RailroadConfig, ret: ReturnConfig,
                     out_dir: str, total_codes: int) -> str:
    path = os.path.join(out_dir, 'stats.json')
    obj = {
        'generated_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'universe_count': total_codes,
        'railroad_config': cfg.to_dict(),
        'return_config': ret.to_dict(),
        'total_signals': stats.total_signals,
        'signal_days': stats.signal_days,
        'total_days': stats.total_days,
        'per_forward': stats.per_forward,
    }
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
    return path


def write_trades_csv(ranked: List[Trade], ret: ReturnConfig, out_dir: str) -> str:
    path = os.path.join(out_dir, 'trades.csv')
    with open(path, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f)
        w.writerow(['code', 'name', 'signal_date', 'buy_date', 'buy_price',
                    'rps120', 'rps250', 'rps_sum', 'close', 'close_to_250d_high',
                    'max_drawdown_20d', 'score']
                   + [f'f{fwd}_ret_pct' for fwd in ret.forward_days]
                   + [f'f{fwd}_sell_date' for fwd in ret.forward_days])
        for t in ranked:
            row = [t.code, t.name, t.signal_date, t.buy_date,
                   f"{t.buy_price:.4f}",
                   f"{t.rps120:.1f}", f"{t.rps250:.1f}", f"{t.rps120 + t.rps250:.1f}",
                   f"{t.close:.4f}", f"{t.close_to_250d_high:.1f}",
                   f"{t.max_drawdown_20d:.1f}", f"{t.score:.2f}"]
            for fwd in ret.forward_days:
                i = t.forward.get(fwd)
                row.append(f"{i['ret_pct']:.4f}" if i else '')
            for fwd in ret.forward_days:
                i = t.forward.get(fwd)
                row.append(i['sell_date'] if i else '')
            w.writerow(row)
    return path


def generate_recall(history_map: Dict[str, Any], code2name: Dict[str, str],
                    cfg: RailroadConfig, ret: ReturnConfig, out_dir: str,
                    total_days: int = 320, top_n: Optional[int] = None,
                    benchmark_closes: Optional[np.ndarray] = None,
                    logger=None) -> Tuple[List[Trade], BacktestStats, int]:
    """运行回测并生成完整复盘。

    横截面 RPS：基于 history_map 预算全市场 RPS 矩阵（rps.py），
    生成 rps_lookup 注入 RailroadBacktester。RPS 是截面指标，必须全市场预算。
    """
    os.makedirs(out_dir, exist_ok=True)
    chart_dir = os.path.join(out_dir, 'charts')
    os.makedirs(chart_dir, exist_ok=True)

    # 预算横截面 RPS 矩阵（全市场同一日历区间可比）
    periods = (cfg.rps_120_days, cfg.rps_250_days)
    if logger:
        logger.info(f"预算横截面RPS矩阵: {len(history_map)} 股 × periods={periods} ...")
    all_dates, date_to_idx, code_to_ci, rps_matrices = compute_rps_matrix(history_map, periods)
    rps_lookup = make_rps_lookup(all_dates, date_to_idx, code_to_ci, rps_matrices, periods)
    if logger:
        logger.info(f"RPS矩阵就绪: {len(code_to_ci)} 股 × {len(all_dates)} 全局交易日")

    bt = RailroadBacktester(cfg, ret, rps_lookup=rps_lookup)
    trades, stats = bt.run(history_map, code2name, total_days)
    ranked = sorted(trades, key=_f2_ret, reverse=True)
    total_signals = len(ranked)
    chart_trades = ranked[:top_n] if top_n else ranked

    written = 0
    for t in chart_trades:
        hist = history_map.get(t.code)
        if hist is None:
            continue
        try:
            png, md = write_one_stock(t, hist, chart_dir, cfg, ret)
            if png:
                written += 1
        except Exception as e:
            if logger:
                logger.debug(f"画图失败 {t.code}@{t.signal_date}: {e}")

    write_total_analysis(ranked[:TABLE_TOP], stats, cfg, ret, out_dir,
                         total_days, len(history_map), stats.signal_days,
                         total_signals=total_signals, chart_count=written)
    write_stats_json(stats, cfg, ret, out_dir, len(history_map))
    write_trades_csv(ranked, ret, out_dir)
    if logger:
        logger.info(f"复盘落盘 {out_dir}: 信号{total_signals}笔, 图{written}张, "
                    f"total_analysis.md, stats.json, trades.csv")
    return ranked, stats, written
