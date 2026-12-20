"""Tiger 信号的逐笔路径、完整窗口与跨形态去重口径。"""
from bisect import bisect_right
import calendar
from collections import defaultdict
from datetime import date

from .tiger import JIUYANG, VERSIONS, EPS


def add_month(day):
    """进场日到下个自然月同日，目标月无对应日时取月末。"""
    d = date.fromisoformat(day)
    year, month = d.year + d.month // 12, d.month % 12 + 1
    return date(year, month, min(d.day, calendar.monthrange(year, month)[1])).isoformat()


def observe(key, signal, name, h, flags, dates, index):
    """日历固定 D+1。触达看最高价，买入日只计形态，独立验证后续可卖日。"""
    i = signal.signal_index
    begin = index[signal.signal_date] + 1
    target = signal.values["target"]
    row = dict(key=key, version=VERSIONS[key], code=signal.code, name=name,
               day=signal.signal_date, score=signal.score, values=signal.values, target=target,
               start=None, price=None, end=None, last=None, peak=None, peak_day=None,
               hit_day=None, sellable_day=None, mature=False, win=None, sellable_win=None,
               status="待开盘", entry_day=None, entry_exact=None)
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
    return dict(signals=len(rows), days=len({r["day"] for r in rows}),
                bought=sum(bool(r["start"]) for r in rows),
                stocks=len({r["code"] for r in rows}), valid_days=len({r["day"] for r in complete}),
                n=n, wins=wins, win=round(wins * 100 / n, 4) if n else None,
                sellable=sellable, sellable_win=round(sellable * 100 / n, 4) if n else None,
                early=sum(r["status"] == "提前触及" for r in rows),
                pending=sum(r["status"] in ("待开盘", "观察中", "提前触及") for r in rows),
                blocked=sum(r["status"] in ("开盘近涨停", "停牌或缺口") for r in rows),
                gaps=sum(r["status"] == "区间缺口" for r in rows))


def totals(rows):
    return dict(all=summarize([r for r in rows if r["primary"]]),
                **{key: summarize([r for r in rows if r["key"] == key]) for key in VERSIONS})

