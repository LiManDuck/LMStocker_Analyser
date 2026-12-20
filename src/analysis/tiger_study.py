"""Tiger 信号的逐笔路径、完整窗口与跨形态去重口径。"""
from bisect import bisect_right
import calendar
from collections import defaultdict
from datetime import date
from statistics import fmean, median

import numpy as np

from .tiger import JIUYANG, EMEI, VERSIONS, EPS, LABELS, PARAMS

COST_PCT = .1


def add_month(day):
    """进场日到下个自然月同日，目标月无对应日时取月末。"""
    d = date.fromisoformat(day)
    year, month = d.year + d.month // 12, d.month % 12 + 1
    return date(year, month, min(d.day, calendar.monthrange(year, month)[1])).isoformat()


def observe(key, signal, name, h, flags, dates, index, *, version=None, benchmark=None):
    """日历固定 D+1。触达看最高价，买入日只计形态，独立验证后续可卖日。"""
    i = signal.signal_index
    begin = index[signal.signal_date] + 1
    target = signal.values["target"]
    row = dict(key=key, version=version or VERSIONS[key], code=signal.code, name=name,
               day=signal.signal_date, score=signal.score, values=signal.values, target=target,
               start=None, price=None, end=None, last=None, peak=None, peak_day=None,
               hit_day=None, sellable_day=None, mature=False, win=None, sellable_win=None,
               status="待开盘", entry_day=None, entry_exact=None,
               net=None, benchmark=None, excess=None, positive=None, end_close=None)
    if begin >= len(dates):
        return row
    row["entry_day"] = dates[begin]

    def valid(j, d):
        return (j < len(h.dates) and h.dates[j] == d and h.volumes[j] > 0
                and h.highs[j] > 0 and h.opens[j] > 0)

    if not valid(i + 1, dates[begin]) or not flags.normal[i + 1]:
        row["status"] = "停牌或缺口"
        return row
    row["entry_exact"] = bool(flags.exact[i + 1])
    if flags.blocked[i + 1]:
        row["status"] = "开盘近涨停"
        return row
    start = dates[begin]
    expiry = add_month(start)
    row.update(start=start, price=float(h.opens[i + 1]), end=expiry)
    for k in range(begin, bisect_right(dates, expiry)):
        day = dates[k]
        j = i + 1 + k - begin
        if not valid(j, day):
            row["status"] = "区间缺口"
            return row
        high = float(h.highs[j])
        row["last"] = day
        if row["peak"] is None or high > row["peak"]:
            row.update(peak=high, peak_day=day)
        if high >= target - EPS:
            row["hit_day"] = row["hit_day"] or day
            if day != start:
                row["sellable_day"] = row["sellable_day"] or day
    if expiry > dates[-1]:
        row["status"] = "提前触及" if row["hit_day"] else "观察中"
        return row
    # 统一到满一个自然月的最后市场交易日。基准按同日起止开收盘，不另扣费用。
    last = i + 1 + index[row["last"]] - begin
    if h.closes[last] <= 0:
        row["status"] = "区间缺口"
        return row
    price = float(h.closes[last])
    net = round((price / row["price"] - 1) * 100 - COST_PCT, 6)
    row.update(net=net, positive=net > 0, end_close=price)
    if benchmark is not None:
        market = round((benchmark[row["last"]][1] / benchmark[start][0] - 1) * 100, 6)
        row.update(benchmark=market, excess=round(net - market, 6))
    row.update(mature=True, win=bool(row["hit_day"]), sellable_win=bool(row["sellable_day"]),
               status="命中" if row["hit_day"] else "未命中")
    return row


def rank_rows(rows):
    """先在信号日排序，不以可买或成熟与否补位。跨形态不混合分值。"""
    buckets = defaultdict(list)
    for r in rows:
        buckets[r["day"], r["key"]].append(r)
    merged = defaultdict(list)
    for group in buckets.values():
        for rank, r in enumerate(sorted(group, key=lambda x: (-x["score"], x["code"])), 1):
            r.update(rank=rank, primary=False, group_rank=None)
            merged[r["day"]].append(r)
    for day, group in merged.items():
        priority = {r["code"] for r in group if r["key"] == JIUYANG}
        selected = [r for r in group if r["key"] == JIUYANG or r["code"] not in priority]
        if len({r["code"] for r in selected}) != len(selected):
            raise ValueError("同一变体存在同日重复信号 " + day)
        order = sorted(selected, key=lambda x: (x["rank"], x["key"] != JIUYANG, x["code"]))
        for rank, r in enumerate(order, 1):
            r.update(primary=True, group_rank=rank)
    rows.sort(key=lambda r: (r["day"], r["primary"], -(r["group_rank"] or r["rank"])), reverse=True)


def summarize(rows):
    complete = [r for r in rows if r["mature"]]
    wins = sum(r["win"] for r in complete)
    sellable = sum(r["sellable_win"] for r in complete)
    n = len(complete)
    net = [r["net"] for r in complete if r.get("net") is not None]
    extra = [r["excess"] for r in complete if r.get("excess") is not None]
    return dict(tail=round(float(np.quantile(net, .1)), 5) if net else None, returns=len(net),
                mean=round(fmean(net), 5) if net else None, median=round(median(net), 5) if net else None,
                positive_rate=round(100 * sum(x > 0 for x in net) / len(net), 4) if net else None,
                excess=round(fmean(extra), 5) if extra else None,
                signals=len(rows), days=len({r["day"] for r in rows}),
                bought=sum(bool(r["start"]) for r in rows),
                stocks=len({r["code"] for r in rows}), valid_days=len({r["day"] for r in complete}),
                n=n, wins=wins, win=round(wins * 100 / n, 4) if n else None,
                sellable=sellable, sellable_win=round(sellable * 100 / n, 4) if n else None,
                early=sum(r["status"] == "提前触及" for r in rows),
                pending=sum(r["status"] in ("待开盘", "观察中", "提前触及") for r in rows),
                blocked=sum(r["status"] in ("开盘近涨停", "停牌或缺口") for r in rows),
                gaps=sum(r["status"] == "区间缺口" for r in rows))


def grouped(rows, rank="rank"):
    return dict(summarize(rows), first=summarize([r for r in rows if r[rank] == 1]),
                top3=summarize([r for r in rows if r[rank] <= 3]))


def totals(rows):
    return dict(all=grouped([r for r in rows if r["primary"]], "group_rank"),
                **{key: grouped([r for r in rows if r["key"] == key]) for key in VERSIONS})


def sweep_grid(key):
    common = {
        "anchor.lookback": [20, 40, 60, 90, 120],
        "anchor.first_only": [None, True],
        "anchor.low_max_pct": [None, 5, 10, 15, 20, 25, 30, 40],
        "anchor.mean_volume_gt": [None, 1, 1.5, 2, 2.5, 3, 4, 5],
        "anchor.record_gt": [None, .5, .8, 1, 1.2, 1.5, 2],
        "box.min_days": [None, 3, 5, 7, 9, 10, 15, 20, 30, 40, 60],
        "box.max_days": [10, 15, 20, 30, 45, 60, 90, 100, 120, None],
        "box.low_slack_pct": [None, 0, 1, 2, 3, 4, 5, 8],
        "strength.minimum": [None, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100],
    }
    if key == EMEI:
        common.update({
            "anchor.close_rule": [5, 7, 8, 9, 9.5, "涨停"],
            "box.amplitude_min_pct": [None, 1, 2, 2.5, 3, 3.5, 4, 5, 6],
            "box.shadow_min_pct": [None, .3, .5, .8, 1, 1.2, 1.5, 2],
            "box.upper_min_pct": [None, 10, 20, 25, 30, 40, 50, 60, 75],
            "box.lower_min_pct": [None, 10, 20, 25, 30, 40, 50, 60, 75],
            "trigger.breakout_pct": [5, 7, 8, 10, 12, 15, 20],
            "strength.days_weight": [0, 10, 20, 30, 40],
            "strength.amplitude_weight": [0, 10, 20, 30, 40],
            "strength.shadow_weight": [0, 10, 20, 30, 40, 50],
        })
    else:
        common.update({
            "box.high_slack_pct": [None, 0, 1, 2, 3, 4, 5, 8, 10],
            "box.intraday_lt_pct": [None, 3, 4, 5, 6, 7, 8, 9, 10],
            "trigger.b_volume_min": [None, .5, .8, 1, 1.2, 1.5, 2, 2.5, 3],
            "strength.days_weight": [0, 20, 40, 60, 70, 80],
            "strength.b_volume_weight": [0, 5, 10, 20, 30],
        })
    return common


def sweep_plans(key):
    """每个点仅复写一个字段。基准点复用完整的默认扫描结果。"""
    base = PARAMS[VERSIONS[key]]
    for factor, grid in sweep_grid(key).items():
        group, field = factor.split(".")
        default = base[group][field]
        if grid.count(default) != 1:
            raise ValueError("扫参网格缺少唯一基准 " + factor)
        for value in grid:
            if value != default:
                params = {**base, group: {**base[group], field: value}}
                yield factor, value, params


def sweep_results(key, defaults, runs, years):
    base = PARAMS[VERSIONS[key]]
    series = []
    for factor, grid in sweep_grid(key).items():
        group, field = factor.split(".")
        default = base[group][field]
        points = []
        for value in grid:
            if value == default:
                selected = [r for r in defaults if r["key"] == key]
            else:
                selected = runs[factor, value]
                rank_rows(selected)
            label = "关闭" if value is None else "开启" if value is True else str(value)
            if field == "close_rule" and isinstance(value, (int, float)):
                label = f"收涨 > {value}%"
            points.append(dict(value=value, label=label, is_base=value == default, **grouped(selected),
                               years={year: grouped([r for r in selected if r["day"].startswith(year)])
                                      for year in years}))
        series.append(dict(factor=factor, label=LABELS[field], base=default, points=points))
    return series
