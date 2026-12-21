"""同花顺概念资金流表按涨幅排序。采集日期、收盘日及指数核验分开保存。"""
from bisect import bisect_right
from datetime import date
import logging
import math

from config.concepts import market_topic

log = logging.getLogger(__name__)


def ranked(rows):
    """剔除无效值和重复分页项。同涨幅保留供应商顺序。"""
    unique = {}
    for row in rows or []:
        name, value = row.get('name'), row.get('change_pct')
        if name and isinstance(value, (int, float)) and math.isfinite(value):
            unique.setdefault(name, row)
    return sorted(unique.values(), key=lambda row: -row['change_pct'])


def check_close(rows, day, changes):
    # 同名指数以相邻交易日收盘价独立复算。允许两张表在末位相差 0.01 个百分点。
    comparable = [(r['change_pct'], changes[r['name']][day]) for r in rows
                  if day in changes.get(r['name'], {})]
    matches = sum(abs(value - round(move * 100, 2)) <= .010001 for value, move in comparable)
    enough = len(comparable) >= max(20, .8 * len(rows))
    return dict(compared=len(comparable), matched=matches, enough=enough,
                verified=enough and matches >= .9 * len(comparable))


def concept_days(snapshots, calendar, changes):
    """按基准交易日历归档。跨日只接受指数核验通过的快照，不修改原文件。"""
    by_day = {}
    for snapshot in snapshots:
        captured = snapshot.get('date') or ''
        try:
            captured = date.fromisoformat(captured).isoformat()
        except (TypeError, ValueError):
            continue
        i = bisect_right(calendar, captured)
        if not i:
            continue
        day = calendar[i - 1]
        periods = snapshot.get('periods') or {}
        rows = ranked(periods.get('即时') or snapshot.get('rows'))
        if not rows:
            continue
        check = check_close(rows, day, changes)
        if not check['verified']:
            # 指数尚未同步时允许展示当日采集表并标注未核验。足量样本冲突则拒用。
            if day != captured or check['enough']:
                log.warning('跳过概念快照 %s，候选交易日 %s 匹配 %s/%s',
                            captured, day, check['matched'], check['compared'])
                continue
        visible = [r for r in rows if market_topic(r['name'])]
        if not visible:
            continue
        check.update(captured=captured, total=len(rows), kept=len(visible),
                     excluded_top8=[r['name'] for r in rows[:8] if not market_topic(r['name'])])
        # 同一收盘日优先使用已核验的交易日原件，再考虑周末补采。
        priority = (check['verified'], day == captured, len(visible), captured)
        if day not in by_day or priority > by_day[day][0]:
            by_day[day] = (priority, check, visible, periods)

    return by_day


def rank_summary(by_day):
    if not by_day:
        return {}, {}, {}
    hot = {day: item[2][:8] for day, item in by_day.items()}
    audit = {day: item[1] for day, item in by_day.items()}
    last = max(by_day)
    _, _, visible, periods = by_day[last]
    latest = {'即时': visible[:20]}
    for key, values in periods.items():
        if key != '即时':
            rows = [r for r in ranked(values) if market_topic(r['name'])]
            if rows:
                latest[key] = rows[:20]
    return hot, dict(date=last, periods=latest), audit


def concept_ranks(snapshots, calendar, changes):
    return rank_summary(concept_days(snapshots, calendar, changes))
