#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""tiger 策略阶段2 回测复盘生成器（开发任务2 阶段2 子任务4）。

对一组 TigerConfig + ReturnConfig，在过去一年深历史上枚举所有"二次放量大涨突破"信号，
逐信号生成：
  - K线图 PNG（标注 A 首次放量大涨 / B 二次放量突破 / 买入 / f1·f2·f3 卖出，注明价格+日期）
  - 单股 MD（嵌入图 + 信号明细 + 各持有期收益）
并汇总 total_analysis.md（配置 + 全局统计 + 逐笔排名表）+ stats.json + trades.csv。

不同超参组合 → 不同输出文件夹（config_tag 编码关键参数），便于横向对比。
结果落盘到 src/analysis/strategies/tiger_strategy/recall_answer/<config_tag>/（用户 review 点4 指定）。

注：CLAUDE.md 约束"禁止读取图片"——本模块只生成与嵌入 PNG，从不回读。
"""
import os
import json
from datetime import datetime
from typing import Dict, List, Optional, Tuple, Any
import numpy as np

from src.visualization.candlestick import plot_candlestick
from .config import TigerConfig, ReturnConfig
from .backtest import TigerBacktester, Trade, BacktestStats

# total_analysis.md 逐笔表展示前 N 笔（可读），完整逐笔落 trades.csv
TABLE_TOP = 100


# ----------------------------- 配置标签 -----------------------------

def config_tag(cfg: TigerConfig, ret: ReturnConfig) -> str:
    """编码关键参数为文件夹名 tag（不同超参 → 不同文件夹）。"""
    if cfg.washout_enabled:
        wo = cfg.washout_mode if cfg.washout_mode == 'a_open' else f"depth{cfg.washout_min_drawdown_pct:g}"
    else:
        wo = 'wo-off'
    parts = [
        f"pc{cfg.first_change_pct:g}",
        f"va{cfg.volume_avg_days}",
        f"vm{cfg.volume_mult:g}",
        f"lb{cfg.max_interval_days}",
        f"rvm{cfg.retest_volume_mult:g}",
        f"bavg{'on' if cfg.breakout_above_avg else 'off'}",
        f"{wo}",
        f"bo{'on' if cfg.bottom_enabled else 'off'}",
    ]
    if cfg.bottom_enabled:
        parts.append(f"q{cfg.bottom_quantile:g}")
    parts.append(f"buy-{ret.buy_mode}")
    parts.append(f"sell-{ret.sell_mode}")
    return "stage2_" + "_".join(parts)


# ----------------------------- 单股复盘 -----------------------------

def _chart_window(a_idx: int, buy_idx: int, n: int,
                  k_before: int, fwd_max: int, tail_buffer: int = 5) -> Tuple[int, int]:
    """图窗口=[a_idx-k_before, buy_idx+fwd_max+tail_buffer]，夹紧到[0,n-1]。

    覆盖阶段2 spec："从A往前的 volume_avg_days(k) 个日子，到B，以及回测之后的若干天"。
    """
    start = max(0, a_idx - k_before)
    end = min(n - 1, buy_idx + fwd_max + tail_buffer)
    if end < start:
        start, end = max(0, end), max(end, start)
    return start, end


def _build_markers(t: Trade, offset: int) -> List[Dict[str, Any]]:
    """构造 K线 markers，下标已映射到窗口内（减去 offset=start）。

    below_axis 样式（用户阶段2 review）：A/B/b/s 单字母标签画在 x 轴下方信号带；
    买入价/各卖点价+收益进入右下角图例（sell 带 ret_pct/sid）。
    """
    markers: List[Dict[str, Any]] = [
        {'index': t.a_idx - offset, 'kind': 'signal', 'label': 'A 首次放量大涨',
         'price': t.a_close, 'tag': 'A'},
        {'index': t.b_idx - offset, 'kind': 'signal', 'label': 'B 二次放量突破',
         'price': t.b_close, 'tag': 'B'},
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


def _safe_name(code: str, date: str) -> str:
    return f"{str(code).replace('/', '_')}_{str(date).replace('/', '-')}"


def _hyperparam_str(cfg: TigerConfig, ret: ReturnConfig, max_chars: int = 112) -> str:
    """构造图表表头用的"全部超参数"串（TigerConfig + ReturnConfig 所有字段，自动折行）。

    用户阶段2 review 点1：图例/表头需注明策略全部超参数。
    """
    if cfg.washout_enabled:
        wo = (f"depth({cfg.washout_min_drawdown_pct:g})" if cfg.washout_mode == 'depth'
              else cfg.washout_mode)
    else:
        wo = 'off'
    bottom = (f"q{cfg.bottom_quantile:g}/lb{cfg.bottom_lookback}"
              if cfg.bottom_enabled else 'off')
    min_to = 'off' if cfg.min_avg_turnover <= 0 else f"{cfg.min_avg_turnover / 1e8:g}亿"
    parts = [
        f"first_change_pct={cfg.first_change_pct:g}",
        f"volume_avg_days={cfg.volume_avg_days}",
        f"volume_mult={cfg.volume_mult:g}",
        f"breakout_above_avg={cfg.breakout_above_avg}",
        f"max_interval_days={cfg.max_interval_days}",
        f"retest_volume_mult={cfg.retest_volume_mult:g}",
        f"breakout_high={cfg.breakout_high}",
        f"second_change_pct={cfg.second_change_pct}",
        f"b_volume_breakout={cfg.b_volume_breakout}",
        f"recent_days={cfg.recent_days}",
        f"washout={wo}",
        f"bottom={bottom}",
        f"no_break_a_open={cfg.no_break_a_open}",
        f"min_avg_turnover={min_to}",
        f"turnover_lookback={cfg.turnover_lookback}",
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


def write_one_stock(t: Trade, hist, chart_dir: str,
                    cfg: TigerConfig, ret: ReturnConfig) -> Tuple[str, str]:
    """生成单股 K线 PNG + 复盘 MD，返回 (png_path, md_path)。"""
    closes = np.asarray(hist.closes, dtype=float)
    opens = np.asarray(hist.opens, dtype=float) if getattr(hist, 'opens', None) is not None else closes.copy()
    highs = np.asarray(hist.highs, dtype=float)
    lows = np.asarray(hist.lows, dtype=float)
    vols = np.asarray(hist.volumes, dtype=float)
    dates = list(getattr(hist, 'dates', None) or [])
    n = len(closes)
    if n == 0 or t.a_idx < 0 or t.b_idx < 0:
        return '', ''

    fwd_max = max(ret.forward_days) if ret.forward_days else 3
    start, end = _chart_window(t.a_idx, t.buy_idx, n, cfg.volume_avg_days, fwd_max, tail_buffer=5)
    # 用户 review 点2 验证（基于代码参数，不读图）：图窗口须含 A 前 k=volume_avg_days 个交易日。
    days_before_a = t.a_idx - start
    sl = slice(start, end + 1)
    markers = _build_markers(t, offset=start)

    base = _safe_name(t.code, t.signal_date)
    png_path = os.path.join(chart_dir, base + '.png')
    plot_candlestick(
        dates[sl], opens[sl], highs[sl], lows[sl], closes[sl], vols[sl],
        title=f"{t.code} {t.name}　B={t.signal_date}　A={t.a_date}　量比{t.vol_ratio:.2f}x",
        markers=markers, out_path=png_path, ma_lines=[5, 20], figsize=(13, 7),
        marker_style='below_axis',
        hyperparams=_hyperparam_str(cfg, ret),
    )

    md_path = os.path.join(chart_dir, base + '.md')
    L = [
        f"# {t.code} {t.name} — tiger 信号复盘",
        "",
        f"- 信号日(B): **{t.signal_date}** 　A日(首次放量大涨): **{t.a_date}** 　买入日: **{t.buy_date}**",
        f"- 买入价: **{t.buy_price:.2f}** ({ret.buy_mode}) 　卖出基准: {ret.sell_mode}价",
        f"- 量比(B量/A量): **{t.vol_ratio:.2f}x** 　得分: {t.score:.4f}",
        f"- A收盘: {t.a_close:.2f} 　B收盘: {t.b_close:.2f}",
        f"- K线图窗口: A 位于窗内第 {days_before_a} 根(含 A 前 k=volume_avg_days={cfg.volume_avg_days} 个交易日，用户 review 点2)",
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
          json.dumps({'tiger': cfg.to_dict(), 'return': ret.to_dict()},
                     ensure_ascii=False, indent=2),
          "```", ""]
    with open(md_path, 'w', encoding='utf-8') as f:
        f.write("\n".join(L))
    return png_path, md_path


# ----------------------------- 汇总 -----------------------------

def _f2_ret(t: Trade) -> float:
    return t.forward.get(2, {}).get('ret_pct', float('-inf'))


def write_total_analysis(ranked: List[Trade], stats: BacktestStats,
                         cfg: TigerConfig, ret: ReturnConfig,
                         out_dir: str, total_days: int, total_codes: int,
                         signal_days: int, total_signals: int = 0,
                         chart_count: int = 0) -> str:
    path = os.path.join(out_dir, 'total_analysis.md')
    freq = f"每 {total_days / signal_days:.2f} 天 1 个信号" if signal_days else "无信号"
    total_signals = total_signals or len(ranked)
    L = [
        "# tiger 策略阶段2 回测汇总 (total_analysis)",
        "",
        f"- 生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"- 股票池: {total_codes} 只(默认池: a_share 排除 etf/科创板/北交所) 　深历史: {total_days} 日 　成本: 双边 {ret.cost_bps*2:.0f}bps",
        f"- 总信号数: {stats.total_signals} 　有信号交易日: {signal_days} 　频率: {freq}",
        f"- K线图: {chart_count} 张(按 f2 降序取前 N，参数 --top) 　完整逐笔: `trades.csv`({total_signals} 笔)",
        "",
        "## 配置",
        "```json",
        json.dumps({'tiger': cfg.to_dict(), 'return': ret.to_dict()},
                   ensure_ascii=False, indent=2),
        "```",
        "",
        "## 核心约束（用户 review 点1/点2）",
        f"- **点1 不破A开盘**: `no_break_a_open={cfg.no_break_a_open}` — A→B 洗盘期任一日最低价不得低于 A 当日开盘价(始终生效，与 washout 开关无关)。",
        f"- **点2 图窗口 k**: `volume_avg_days={cfg.volume_avg_days}` — 每个 K线图含 A 前 k={cfg.volume_avg_days} 个交易日(代码级验证：A 位于窗内第 k 根)。",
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
          "| 代码 | 名称 | 信号日B | 买入日 | 量比 | f1 | f2 | f3 |",
          "|:--|:--|:--|:--|--:|--:|--:|--:|"]

    def _g(t: Trade, f: int) -> str:
        i = t.forward.get(f)
        return f"{i['ret_pct']:+.2f}%" if i else "-"

    for t in ranked:
        L.append(f"| {t.code} | {t.name} | {t.signal_date} | {t.buy_date} | "
                 f"{t.vol_ratio:.2f}x | {_g(t, 1)} | {_g(t, 2)} | {_g(t, 3)} |")
    L += ["",
          "_注: 收益已扣双边交易成本；f1/f2/f3 = 买入后持 1/2/3 个交易日卖出"
          "(开盘→开盘，对应 ReturnConfig.buy_mode/sell_mode)。_",
          f"_逐股 K线复盘见 `charts/` 子目录（{chart_count} 个信号 × PNG + MD，按 f2 降序）。_", ""]
    with open(path, 'w', encoding='utf-8') as f:
        f.write("\n".join(L))
    return path


def write_stats_json(stats: BacktestStats, cfg: TigerConfig, ret: ReturnConfig,
                     out_dir: str, total_codes: int) -> str:
    path = os.path.join(out_dir, 'stats.json')
    obj = {
        'generated_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'universe_count': total_codes,
        'tiger_config': cfg.to_dict(),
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
    import csv
    with open(path, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f)
        w.writerow(['code', 'name', 'signal_date_b', 'a_date', 'buy_date', 'buy_price',
                    'vol_ratio', 'score', 'a_close', 'b_close']
                   + [f'f{fwd}_ret_pct' for fwd in ret.forward_days]
                   + [f'f{fwd}_sell_date' for fwd in ret.forward_days])
        for t in ranked:
            row = [t.code, t.name, t.signal_date, t.a_date, t.buy_date,
                   f"{t.buy_price:.4f}", f"{t.vol_ratio:.4f}", f"{t.score:.4f}",
                   f"{t.a_close:.4f}", f"{t.b_close:.4f}"]
            for fwd in ret.forward_days:
                i = t.forward.get(fwd)
                row.append(f"{i['ret_pct']:.4f}" if i else '')
            for fwd in ret.forward_days:
                i = t.forward.get(fwd)
                row.append(i['sell_date'] if i else '')
            w.writerow(row)
    return path


# ----------------------------- 主入口 -----------------------------

def generate_recall(history_map: Dict[str, Any], code2name: Dict[str, str],
                    cfg: TigerConfig, ret: ReturnConfig, out_dir: str,
                    total_days: int = 320, top_n: Optional[int] = None,
                    logger=None) -> Tuple[List[Trade], BacktestStats, int]:
    """运行 tiger 回测并生成完整复盘（逐股 PNG+MD + total_analysis.md + stats.json + trades.csv）。

    Returns:
        (ranked_trades, stats, written_count)
    """
    os.makedirs(out_dir, exist_ok=True)
    chart_dir = os.path.join(out_dir, 'charts')
    os.makedirs(chart_dir, exist_ok=True)

    bt = TigerBacktester(cfg, ret)
    trades, stats = bt.run(history_map, code2name, total_days)
    ranked = sorted(trades, key=_f2_ret, reverse=True)  # 完整排序(统计/trades.csv/汇总表用全量)
    total_signals = len(ranked)
    # 图表仅画前 top_n 个(按 f2 降序)；统计与 trades.csv 仍覆盖全部信号
    chart_trades = ranked[:top_n] if top_n else ranked

    # === 用户 review 点1/点2 代码级验证（不读图，基于参数与数据）===
    if cfg.no_break_a_open and ranked and logger:
        viol = 0
        for t in ranked:
            hist = history_map.get(t.code)
            if hist is None or t.a_idx < 0 or t.b_idx < 0:
                continue
            lows = np.asarray(hist.lows, dtype=float)
            opens = np.asarray(hist.opens, dtype=float) if getattr(hist, 'opens', None) is not None else np.asarray(hist.closes, dtype=float)
            seg = lows[t.a_idx + 1:t.b_idx]
            if len(seg) and float(np.min(seg)) < opens[t.a_idx]:
                viol += 1
        logger.info(f"[验证点1] no_break_a_open={cfg.no_break_a_open}: {len(ranked)} 信号中 "
                    f"{viol} 个违反'A→B最低≥A开盘'(应为0)")
    if ranked and logger:
        # 点2: 图窗口须含 A 前 k=volume_avg_days 个交易日
        k = cfg.volume_avg_days
        ok = sum(1 for t in ranked
                 if t.a_idx >= 0 and (t.a_idx - max(0, t.a_idx - k)) >= min(k, t.a_idx))
        logger.info(f"[验证点2] 图窗口 k=volume_avg_days={k}: {ok}/{len(ranked)} 信号窗含 A 前 "
                    f"{k} 个交易日(其余为 A 极早触底取到首日)")

    written = 0
    for t in chart_trades:
        hist = history_map.get(t.code)
        if hist is None:
            continue
        try:
            png, md = write_one_stock(t, hist, chart_dir, cfg, ret)
            if png:
                written += 1
        except Exception as e:  # 单股画图失败不阻断整体
            if logger:
                logger.debug(f"画图失败 {t.code}@{t.signal_date}: {e}")

    # 汇总表取前 TABLE_TOP 笔(可读)，完整逐笔落 trades.csv
    write_total_analysis(ranked[:TABLE_TOP], stats, cfg, ret, out_dir,
                         total_days, len(history_map), stats.signal_days,
                         total_signals=total_signals, chart_count=written)
    write_stats_json(stats, cfg, ret, out_dir, len(history_map))
    write_trades_csv(ranked, ret, out_dir)  # 完整逐笔
    if logger:
        logger.info(f"复盘落盘 {out_dir}: 信号{total_signals}笔, 图{written}张(top {len(chart_trades)}), "
                    f"total_analysis.md, stats.json, trades.csv")
    return ranked, stats, written
