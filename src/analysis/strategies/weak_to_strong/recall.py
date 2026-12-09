#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""弱转强策略回测报告生成器。

落盘：v1_回测报告.md（配置+统计+结论+股票清单+逐笔K线图内嵌）、trades.csv、stats.json、.images/。
"""
import os
import csv
import json
from datetime import datetime
from typing import Dict, List, Optional

import numpy as np

from src.visualization.candlestick import plot_candlestick
from .backtest import WeakToStrongBacktester, WtsTrade, WtsStats, DEFAULT_HORIZONS


CHART_TOP = 50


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
        header = ["code", "name", "signal_date", "limit_up_5d", "limit_up_10d",
                  "open_up_pct", "vol_ratio", "y_close", "buy_price",
                  "exit_date", "exit_price", "exit_reason", "holding_days",
                  "ret_pct", "max_gain_pct", "max_dd_pct"]
        header += ["fwd_%d_ret_pct" % T for T in stats.horizons]
        w.writerow(header)
        for t in ranked:
            row = [t.code, t.name, t.signal_date, t.limit_up_5d, t.limit_up_10d,
                   "%.2f" % t.open_up_pct, "%.2f" % t.vol_ratio, "%.4f" % t.y_close,
                   "%.4f" % t.buy_price, t.exit_date, "%.4f" % t.exit_price, t.exit_reason,
                   t.holding_days, "%.4f" % t.ret_pct, "%.4f" % t.max_gain_pct, "%.4f" % t.max_dd_pct]
            for T in stats.horizons:
                v = t.forward.get(T)
                row.append("" if v is None else "%.4f" % v)
            w.writerow(row)
    return path


def write_chart(t, hist, chart_dir, cfg):
    """生成单股K线图：信号日前若干日到卖出日。"""
    closes = np.asarray(hist.closes, dtype=float)
    opens = np.asarray(hist.opens, dtype=float) if getattr(hist, "opens", None) is not None else closes.copy()
    highs = np.asarray(hist.highs, dtype=float)
    lows = np.asarray(hist.lows, dtype=float)
    vols = np.asarray(hist.volumes, dtype=float)
    dates = list(getattr(hist, "dates", None) or [])
    n = len(closes)
    if n == 0:
        return ""
    sig_idx = int(t.signal_index)
    start = max(0, sig_idx - 12)
    end = min(n - 1, t.exit_idx + 3)
    if end < start:
        start, end = 0, n - 1
    sl = slice(start, end + 1)
    markers = []
    if sig_idx >= start:
        markers.append({"index": sig_idx - start, "kind": "signal", "tag": "S", "label": "弱转强信号"})
    if t.exit_idx >= start:
        markers.append({"index": t.exit_idx - start, "kind": "sell", "tag": "s", "label": "卖出", "price": t.exit_price, "ret_pct": t.ret_pct, "sid": "sell"})
    os.makedirs(chart_dir, exist_ok=True)
    base = _safe_name(t.code, t.signal_date)
    png = os.path.join(chart_dir, base + ".png")
    title = "%s %s  弱转强%s  收益%+.2f%%  持%d日" % (t.code, t.name, t.signal_date, t.ret_pct, t.holding_days)
    hp = "高开%+.2f%% 量比%.2fx 近5日涨停%d次/近10日%d次" % (t.open_up_pct, t.vol_ratio, t.limit_up_5d, t.limit_up_10d)
    try:
        plot_candlestick(
            dates[sl], opens[sl], highs[sl], lows[sl], closes[sl], vols[sl],
            title=title, markers=markers, out_path=png, ma_lines=[5, 10],
            figsize=(13, 7), marker_style="below_axis", hyperparams=hp,
        )
        return ".images/" + base + ".png"
    except Exception as e:
        print("   chart fail %s: %s" % (t.code, e))
        return ""


def _f(t, T):
    v = t.forward.get(T)
    return "-" if v is None else "%+.2f%%" % v


def _conclusion(stats, cfg):
    r = stats.realized
    if not r or r.get("valid", 0) == 0:
        return "无信号, 无法评估."
    med = r.get("median_return_pct", 0)
    win = r.get("win_rate", 0)
    if med > 2 and win > 0.5:
        verdict = "弱转强信号在当前设定下收益与胜率均较优, 有效性较好."
    elif win > 0.5:
        verdict = "弱转强信号胜率尚可但收益偏弱(中位 %+.2f%%), 需优化." % med
    else:
        verdict = "弱转强信号在当前设定下胜率与收益均一般, 有效性不足, 需进一步优化."
    return verdict


def write_report(ranked, stats, cfg, out_dir, total_codes, total_days, chart_list, version="v1"):
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "%s_回测报告.md" % version)
    Ld = [
        "# 弱转强策略 %s 回测报告（竞价爆量高开）" % version,
        "",
        "- 生成时间: %s" % datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "- 股票池: %d 只, 深历史: %d 个交易日(约三年)" % (total_codes, total_days),
        "- 总信号数: %d" % stats.total_signals,
        "",
        "## 策略规则",
        "捕捉热门短线票的弱转强（9:25-9:30 竞价阶段用法）：",
        "1. 前期强：近 %d 日涨停 >= %d 次，或近 %d 日涨停 >= %d 次（涨停次数用于排名）。" % (cfg.win1_days, cfg.win1_min, cfg.win2_days, cfg.win2_min),
        "2. 已走弱：昨日收绿线（阴线 close < open）。",
        "3. 转强触发：今日高开 >= %.1f 个点，且量比 >= %.1f。" % (cfg.open_up_pct, cfg.vol_ratio),
        "4. 剔除开盘即涨停（一字/竞价涨停，买不进）。",
        "5. 买入：信号日开盘价；卖出：%s。" % ("固定持有 %d 个交易日" % cfg.max_hold_days if getattr(cfg, "exit_mode", "fixed_hold") == "fixed_hold" else "盘中跌-%.1f%%止损" % cfg.drop_exit_pct),
        "",
        "> 数据近似说明：日K 无 9:25 集合竞价明细，「高开」用 open/昨收精确捕捉；「爆量」用当日量/前%d日均量近似（含轻微前视，实盘应改用竞价量）。" % cfg.vol_avg_days,
        "",
        "## 配置",
        "~~~json",
        json.dumps(cfg.to_dict(), ensure_ascii=False, indent=2),
        "~~~",
        "",
        "## 卖出统计（相对信号日开盘买入价）",
        "| 指标 | 数值 |",
        "|:--|--:|",
    ]
    r = stats.realized
    if r:
        Ld += [
            "| 信号数 | %d |" % r.get("valid", 0),
            "| 已止损 / 持有到期 / 仍持有 | %d / %d / %d |" % (stats.closed, stats.entered - stats.closed - stats.still_holding, stats.still_holding),
            "| 胜率 | %.0f%% |" % (r.get("win_rate", 0) * 100),
            "| 平均收益 | %+.2f%% |" % r.get("avg_return_pct", 0),
            "| 中位收益 | %+.2f%% |" % r.get("median_return_pct", 0),
            "| 最大盈利 / 最大亏损 | %+.2f%% / %+.2f%% |" % (r.get("max_return_pct", 0), r.get("min_return_pct", 0)),
            "| 超+20%% / 超+50%% | %.0f%% / %.0f%% |" % (r.get("gt20_pct", 0) * 100, r.get("gt50_pct", 0) * 100),
            "| 平均持有 / 中位持有(交易日) | %.1f / %.1f |" % (r.get("avg_holding_days", 0), r.get("median_holding_days", 0)),
            "| 夏普 | %.3f |" % r.get("sharpe", 0),
        ]
    Ld += ["", "## 各观察期收盘涨幅（相对信号日开盘买入价）",
          "| 观察期(交易日) | 有效 | 胜率 | 平均 | 中位 | 超+20% | 超+50% |",
          "|:--|--:|--:|--:|--:|--:|--:|"]
    for T in stats.horizons:
        p = stats.per_horizon.get(T, {})
        Ld.append("| %d | %d | %.0f%% | %+.2f%% | %+.2f%% | %.0f%% | %.0f%% |" % (
            T, p.get("valid", 0), p.get("win_rate", 0) * 100, p.get("avg_return_pct", 0),
            p.get("median_return_pct", 0), p.get("gt20_pct", 0) * 100, p.get("gt50_pct", 0) * 100))
    Ld += ["", "## 结论", _conclusion(stats, cfg), "",
          "## 股票清单（按实现收益降序，全部 %d 只；另见 trades.csv）" % len(ranked),
          "| 代码 | 名称 | 信号日 | 近5日涨停 | 近10日涨停 | 高开 | 量比 | 买入价 | 卖出日 | 收益 | 持有 | 3日 |",
          "|:--|:--|:--|--:|--:|--:|--:|--:|:--|--:|--:|--:|"]
    for t in ranked:
        Ld.append("| %s | %s | %s | %d | %d | %+.2f%% | %.2fx | %.2f | %s | %+.2f%% | %d | %s |" % (
            t.code, t.name, t.signal_date, t.limit_up_5d, t.limit_up_10d,
            t.open_up_pct, t.vol_ratio, t.buy_price, t.exit_date, t.ret_pct, t.holding_days, _f(t, 3)))
    Ld += ["", "## 逐笔明细与K线图（按实现收益降序，前 %d 只）" % len(chart_list)]
    for i, (t, img) in enumerate(chart_list):
        reason = {"stop": "已止损", "max_hold": "持有到期", "still_holding": "仍持有"}.get(t.exit_reason, t.exit_reason)
        Ld += [
            "### %d. %s %s — 收益 %+.2f%%　持有 %d 日（%s）" % (i + 1, t.code, t.name, t.ret_pct, t.holding_days, reason),
            "",
            "- 信号日: %s　高开 %+.2f%%　量比 %.2fx　近5日涨停%d次/近10日%d次" % (t.signal_date, t.open_up_pct, t.vol_ratio, t.limit_up_5d, t.limit_up_10d),
            "- 买入: %s 开盘价 %.2f　卖出: %s @ %.2f" % (t.signal_date, t.buy_price, t.exit_date, t.exit_price),
            "",
            "![%s %s](%s)" % (t.code, t.name, img),
            "",
        ]
    Ld += ["", "_注: 涨幅均相对信号日开盘价, 未扣交易成本; 仅供参考, 不构成投资建议._", ""]
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(Ld))
    return path


def generate_report(history_map, code2name, cfg, out_dir, total_days, horizons=None, chart_top=CHART_TOP, version="v1"):
    bt = WeakToStrongBacktester(cfg, horizons=horizons)
    trades, stats = bt.run(history_map, code2name)
    ranked = sorted(trades, key=lambda t: t.ret_pct, reverse=True)
    os.makedirs(out_dir, exist_ok=True)
    chart_dir = os.path.join(out_dir, ".images")
    import shutil
    if os.path.exists(chart_dir):
        shutil.rmtree(chart_dir)
    os.makedirs(chart_dir, exist_ok=True)
    chart_list = []
    for t in ranked[:chart_top]:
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
    write_report(ranked, stats, cfg, out_dir, len(history_map), total_days, chart_list, version)
    write_trades_csv(ranked, stats, out_dir)
    write_stats_json(stats, cfg, out_dir, len(history_map), total_days)
    return ranked, stats
