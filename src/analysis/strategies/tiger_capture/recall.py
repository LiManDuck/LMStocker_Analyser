#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""tiger_capture v3 回测报告生成器（盘中跌-8%卖出 + 一字板过滤 + 横盘前提 + 内嵌K线图）。

对回测结果落盘：
  - v3_回测报告.md（配置 + 统计 + 结论 + 逐笔明细，K线图内嵌显示）
  - trades.csv / stats.json
  - .images/（逐股K线图，与报告同名目录，供 md 内嵌引用）
"""
import os
import csv
import json
from datetime import datetime
from typing import Dict, List, Optional

import numpy as np

from src.visualization.candlestick import plot_candlestick
from .backtest import TigerCaptureBacktester, CaptureTrade, CaptureStats


CHART_TOP = 30


def _safe_name(code, date):
    return "%s_%s" % (str(code).replace("/", "_"), str(date).replace("/", "-"))


def write_stats_json(stats, cfg, out_dir, total_codes, total_days):
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "stats.json")
    obj = {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "universe_count": total_codes,
        "total_days": total_days,
        "config": cfg.to_dict(),
        "horizons": stats.horizons,
        "total_signals": stats.total_signals,
        "entered": stats.entered,
        "closed": stats.closed,
        "still_holding": stats.still_holding,
        "excluded_yiziban": stats.excluded_yiziban,
        "realized": stats.realized,
        "per_horizon": stats.per_horizon,
    }
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
    return path


def write_trades_csv(ranked, stats, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "trades.csv")
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        header = ["code", "name", "signal_date_b", "a_date", "interval",
                  "break_pct", "mid_high_pct", "vol_ratio", "b_change_pct",
                  "buy_date", "buy_price", "exit_date", "exit_price",
                  "exit_reason", "holding_days", "ret_pct", "max_gain_pct", "max_dd_pct"]
        header += ["fwd_%d_ret_pct" % T for T in stats.horizons]
        w.writerow(header)
        for t in ranked:
            row = [t.code, t.name, t.signal_date, t.a_date, t.interval,
                   "%.2f" % t.break_pct, "%.2f" % t.mid_high_pct, "%.2f" % t.vol_ratio,
                   "%.2f" % t.b_change, t.buy_date, "%.4f" % t.buy_price,
                   t.exit_date, "%.4f" % t.exit_price, t.exit_reason,
                   t.holding_days, "%.4f" % t.ret_pct, "%.4f" % t.max_gain_pct, "%.4f" % t.max_dd_pct]
            for T in stats.horizons:
                v = t.forward.get(T)
                row.append("" if v is None else "%.4f" % v)
            w.writerow(row)
    return path


def write_chart(t, hist, chart_dir, cfg):
    """生成单股K线图：从第一次涨停(A)前若干日到卖出日。返回 png 相对路径。"""
    closes = np.asarray(hist.closes, dtype=float)
    opens = np.asarray(hist.opens, dtype=float) if getattr(hist, "opens", None) is not None else closes.copy()
    highs = np.asarray(hist.highs, dtype=float)
    lows = np.asarray(hist.lows, dtype=float)
    vols = np.asarray(hist.volumes, dtype=float)
    dates = list(getattr(hist, "dates", None) or [])
    n = len(closes)
    if n == 0:
        return ""
    a_idx = int(t.a_index)
    b_idx = int(t.b_index)
    start = max(0, a_idx - 20)
    end = min(n - 1, t.exit_idx + 5)
    if end < start:
        start, end = 0, n - 1
    sl = slice(start, end + 1)
    markers = []
    if a_idx >= start:
        markers.append({"index": a_idx - start, "kind": "signal", "tag": "A", "label": "A 第一次涨停"})
    if b_idx >= start:
        markers.append({"index": b_idx - start, "kind": "signal", "tag": "B", "label": "B 第二次涨停"})
    if t.buy_idx >= start:
        markers.append({"index": t.buy_idx - start, "kind": "buy", "tag": "b", "label": "买入", "price": t.buy_price})
    if t.exit_idx >= start:
        markers.append({"index": t.exit_idx - start, "kind": "sell", "tag": "s", "label": "卖出",
                        "price": t.exit_price, "ret_pct": t.ret_pct, "sid": "sell"})
    os.makedirs(chart_dir, exist_ok=True)
    base = _safe_name(t.code, t.signal_date)
    png = os.path.join(chart_dir, base + ".png")
    title = "%s %s  卖出%s  收益%+.2f%%  持%d日" % (t.code, t.name, t.exit_date, t.ret_pct, t.holding_days)
    hp = ("A=%s B=%s 间隔%d日 破位%.2f%% 中间高点%.2f%% 量比%.2fx 止损%.1f%%" % (
        t.a_date, t.signal_date, t.interval, t.break_pct, t.mid_high_pct, t.vol_ratio, cfg.drop_exit_pct))
    try:
        plot_candlestick(
            dates[sl], opens[sl], highs[sl], lows[sl], closes[sl], vols[sl],
            title=title, markers=markers, out_path=png, ma_lines=[5, 20],
            figsize=(13, 7), marker_style="below_axis", hyperparams=hp,
        )
        return ".images/" + base + ".png"
    except Exception as e:
        print("   chart fail %s: %s" % (t.code, e))
        return ""



def _conclusion_v3(stats, cfg):
    r = stats.realized
    if not r or r.get("valid", 0) == 0:
        return "无信号, 无法评估."
    parts = [
        "双重卖出(盘中-%.1f%% / 绿线-%.1f%%): %d 个信号(剔除一字板%d)中, 已触发卖出 %d, 仍持有 %d." % (
            cfg.drop_exit_pct, cfg.drop_green_exit_pct, stats.entered, stats.excluded_yiziban,
            stats.closed, stats.still_holding),
        "胜率 %.0f%%, 平均收益 %+.2f%%, 中位收益 %+.2f%%, 平均持有 %.1f 个交易日." % (
            r["win_rate"] * 100, r["avg_return_pct"], r["median_return_pct"], r["avg_holding_days"]),
        "超+20%%占 %.0f%%, 超+50%%占 %.0f%%, 翻倍占 %.0f%%." % (
            r["gt20_pct"] * 100, r["gt50_pct"] * 100, r["gt100_pct"] * 100),
    ]
    med = r.get("median_return_pct", 0)
    if med > 20:
        verdict = "该形态(v3)在盘中跌-8%卖出规则下整体收益较高, 基本符合强势票特征."
    elif med > 5:
        verdict = "该形态(v3)在盘中跌-8%卖出规则下整体为正但分化较大, 需精选."
    else:
        verdict = "该形态(v3)在盘中跌-8%卖出规则下整体收益一般."
    return verdict + " " + " ".join(parts)


def _f(t, T):
    v = t.forward.get(T)
    return "-" if v is None else "%+.2f%%" % v


def write_report_v3(ranked, stats, cfg, out_dir, total_codes, total_days, chart_list, version="v4"):
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "%s_回测报告.md" % version)
    L = [
        "# tiger_capture 底部两次涨停 %s 回测报告（洗盘2%% + 双卖出 + 破首板次数过滤）" % version,
        "",
        "- 生成时间: %s" % datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "- 股票池: %d 只, 深历史: %d 个交易日(约三年)" % (total_codes, total_days),
        "- 总信号数: %d（剔除一字板 %d）" % (stats.total_signals, stats.excluded_yiziban),
        "",
        "## 策略规则（v3 修订）",
        "1. A、B 各为一次涨停(主板约10%, 创业板/科创板约20%)；两次涨停间隔 10~90 个交易日。",
        "2. A->B 洗盘期最低价不破 A 开盘价超过 %.1f 个点。" % cfg.break_tolerance_pct,
        "3. 防二波: A->B 中间最高价不高于 A 最高价超过 %.1f 个点。" % cfg.mid_high_tolerance_pct,
        "4. 量要求: B 成交量 >= A 成交量 x %.1f。" % cfg.retest_volume_mult,
        "5. 横盘前提: A 之前 %d 个交易日波动不超过 %.1f%%。" % (cfg.sideways_lookback, cfg.sideways_range_pct),
        "6. 异常过滤: 剔除 B+1 一字板（买不进）。",
        "7. 买入: B+1 开盘（T+1，当天不能卖）；卖出(双条件叠加): ①当天盘中跌破昨收 x (1 - %.1f%%) 即按该价卖出；②日线收盘较昨收跌超 %.1f%%（绿线）即收盘走人（买入当天触发则次日开盘卖）。" % (cfg.drop_exit_pct, cfg.drop_green_exit_pct),
        "",
        "## 配置",
        "~~~json",
        json.dumps(cfg.to_dict(), ensure_ascii=False, indent=2),
        "~~~",
        "",
        "## 卖出统计（盘中-8% / 绿线-5% 双条件，相对 B+1 开盘买入价）",
        "| 指标 | 数值 |",
        "|:--|--:|",
    ]
    r = stats.realized
    if r:
        L += [
            "| 信号数(过滤后) | %d |" % r.get("valid", 0),
            "| 剔除一字板 | %d |" % stats.excluded_yiziban,
            "| 已触发卖出 / 仍持有 | %d / %d |" % (stats.closed, stats.still_holding),
            "| 胜率 | %.0f%% |" % (r.get("win_rate", 0) * 100),
            "| 平均收益 | %+.2f%% |" % r.get("avg_return_pct", 0),
            "| 中位收益 | %+.2f%% |" % r.get("median_return_pct", 0),
            "| 最大盈利 / 最大亏损 | %+.2f%% / %+.2f%% |" % (r.get("max_return_pct", 0), r.get("min_return_pct", 0)),
            "| 超+20%% / 超+50%% / 翻倍 | %.0f%% / %.0f%% / %.0f%% |" % (
                r.get("gt20_pct", 0) * 100, r.get("gt50_pct", 0) * 100, r.get("gt100_pct", 0) * 100),
            "| 平均持有 / 中位持有(交易日) | %.1f / %.1f |" % (r.get("avg_holding_days", 0), r.get("median_holding_days", 0)),
            "| 夏普 | %.3f |" % r.get("sharpe", 0),
        ]
    L += ["", "## 各观察期收盘涨幅（相对 B+1 开盘买入价）",
          "| 观察期(交易日) | 有效 | 胜率 | 平均 | 中位 | 超+50% | 翻倍 |",
          "|:--|--:|--:|--:|--:|--:|--:|"]
    for T in stats.horizons:
        p = stats.per_horizon.get(T, {})
        L.append("| %d | %d | %.0f%% | %+.2f%% | %+.2f%% | %.0f%% | %.0f%% |" % (
            T, p.get("valid", 0), p.get("win_rate", 0) * 100, p.get("avg_return_pct", 0),
            p.get("median_return_pct", 0), p.get("gt50_pct", 0) * 100, p.get("gt100_pct", 0) * 100))
    L += ["", "## 结论", _conclusion_v3(stats, cfg), "",
          "## 股票清单（按实现收益降序，全部 %d 只；另见 trades.csv）" % len(ranked),
          "| 代码 | 名称 | B日 | A日 | 间隔 | 破位 | 中间高点 | 量比 | 买入价 | 卖出日 | 收益 | 持有 | 250日 |",
          "|:--|:--|:--|:--|--:|--:|--:|--:|--:|:--|--:|--:|--:|"]
    for t in ranked:
        L.append("| %s | %s | %s | %s | %d | %.2f%% | %.2f%% | %.2fx | %.2f | %s | %+.2f%% | %d | %s |" % (
            t.code, t.name, t.signal_date, t.a_date, t.interval, t.break_pct, t.mid_high_pct,
            t.vol_ratio, t.buy_price, t.exit_date, t.ret_pct, t.holding_days, _f(t, 250)))
    # 逐笔明细 + 内嵌K线图
    L += ["", "## 逐笔明细与K线图（按实现收益降序，全部 %d 只）" % len(chart_list)]
    for i, (t, img) in enumerate(chart_list):
        reason = ("已卖出(盘中-8%)" if t.exit_reason == "stop"
                  else "已卖出(绿线-5%)" if t.exit_reason == "green" else "仍持有")
        L += [
            "### %d. %s %s — 收益 %+.2f%%　持有 %d 日（%s）" % (i + 1, t.code, t.name, t.ret_pct, t.holding_days, reason),
            "",
            "- B日(第二次涨停): %s　A日(第一次涨停): %s　间隔 %d 日" % (t.signal_date, t.a_date, t.interval),
            "- 破位 %.2f%%　中间高点 %.2f%%　量比 %.2fx" % (t.break_pct, t.mid_high_pct, t.vol_ratio),
            "- 买入: %s @ %.2f　卖出: %s @ %.2f" % (t.buy_date, t.buy_price, t.exit_date, t.exit_price),
            "",
            "![%s %s](%s)" % (t.code, t.name, img),
            "",
        ]
    L += ["", "_注: 涨幅均相对 B+1 开盘买入价, 未扣交易成本; 仅供参考, 不构成投资建议._", ""]
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(L))
    return path


def generate_report_v3(history_map, code2name, cfg, out_dir, total_days, horizons=None, chart_top=None, version="v4"):
    bt = TigerCaptureBacktester(cfg, horizons=horizons)
    trades, stats = bt.run(history_map, code2name)
    ranked = sorted(trades, key=lambda t: t.ret_pct, reverse=True)
    os.makedirs(out_dir, exist_ok=True)
    # 先画图到 .images/ 目录
    chart_dir = os.path.join(out_dir, ".images")
    import shutil
    if os.path.exists(chart_dir):
        shutil.rmtree(chart_dir)
    os.makedirs(chart_dir, exist_ok=True)
    chart_list = []
    for t in (ranked if chart_top is None else ranked[:chart_top]):
        hist = history_map.get(t.code)
        if hist is None:
            continue
        try:
            img = write_chart(t, hist, chart_dir, cfg)
            if img:
                chart_list.append((t, img))
        except Exception as e:
            print("   chart fail %s: %s" % (t.code, e))
    print("charts written: %d" % len(chart_list))
    write_report_v3(ranked, stats, cfg, out_dir, len(history_map), total_days, chart_list, version=version)
    write_trades_csv(ranked, stats, out_dir)
    write_stats_json(stats, cfg, out_dir, len(history_map), total_days)
    return ranked, stats

