"""近两周概念指数与当前成分的行情回看。独立于策略股票池、信号和回测。"""
from collections import defaultdict
from datetime import date, timedelta
import json
import math

from config.concepts import market_topic
from src.analysis.factor_report import write_json

from .rotation import concept_returns


def recent_days(calendar):
    if not calendar:
        return []
    start = (date.fromisoformat(calendar[-1]) - timedelta(days=13)).isoformat()
    return [d for d in calendar if d >= start]


def trend(calendar, by_day, changes):
    """日榜优先。缺榜时只在足量同名指数有相邻收盘的日期重算。"""
    days = recent_days(calendar)
    universe = {row['name'] for d in days if d in by_day for row in by_day[d][2]}
    if not universe:
        universe = {name for name in changes if market_topic(name)}
    columns, series = [], defaultdict(dict)
    for day in days:
        if day in by_day:
            _, _, rows, _ = by_day[day]
            values = [(r['name'], r['change_pct']) for r in rows]
            source = 'snapshot'
        else:
            values = [(name, changes[name][day] * 100) for name in sorted(universe)
                      if day in changes.get(name, {}) and math.isfinite(changes[name][day])]
            if len(values) < max(8, .9 * len(universe)):
                values = []
            values.sort(key=lambda x: -x[1])
            source = 'index' if values else 'missing'
        columns.append(dict(date=day, source=source, n=len(values),
                            top=[name for name, _ in values[:8]]))
        for rank, (name, pct) in enumerate(values, 1):
            series[name][day] = [round(pct, 2), rank]
    names = dict.fromkeys(name for col in reversed(columns) for name in col['top'])
    return columns, {name:[series[name].get(day) for day in days] for name in names}


def read(path, default):
    return json.loads(path.read_text()) if path.is_file() else default


def stock_names(root):
    master = read(root.parent.parent / 'stock_master.json', {})
    names = {r['code']:r['name'] for r in master.get('records', [])}
    names.update(read(root / 'bj.json', {}))
    return names


def constituents(root, day, names):
    """小板块用完整行情页，大板块用同时期 F10 补充。成分回看不声称历史时点可见。"""
    stocks = stock_names(root)
    first = (date.fromisoformat(day) - timedelta(days=30)).isoformat()
    boards, tags = {}, defaultdict(dict)
    for folder in sorted((root / 'members').glob('????-??-??'), reverse=True):
        if first <= folder.name <= day:
            for path in folder.glob('*.json'):
                info = read(path, {})
                if info.get('name') in names:
                    boards.setdefault(info['name'], info)
    for path in (root / 'tags').glob('*.json'):
        info = read(path, {})
        if path.stem in stocks and first <= info['as_of'] <= day:
            for index, name in info['tags'].items():
                if name in names and boards.get(name, {}).get('index', index) == index:
                    tags[name][path.stem] = info['as_of']
    groups = {}
    for name in names:
        board = boards.get(name, {})
        direct = board.get('stocks', {})
        total = board.get('total')
        codes = set(direct)
        stamps = [board['as_of']] if direct else []
        if not total or len(codes) < total:
            for code, stamp in tags[name].items():
                if code not in codes:
                    codes.add(code)
                    stamps.append(stamp)
        stocks.update(direct)
        groups[name] = dict(codes=sorted(codes), total=total, code=board.get('code'),
                            start=min(stamps, default=None), end=max(stamps, default=None))
    return groups, stocks


def moves(dates, prices):
    result = []
    for prev, day in zip(dates, dates[1:]):
        a, b = prices.get(prev), prices.get(day)
        result.append(round((b / a - 1) * 100, 2) if a and b and min(a, b) > 0
                      and math.isfinite(a) and math.isfinite(b) else None)
    return result


def publish(output, root, calendar, by_day, changes, histories):
    """仅生成看板的独立分片，按股票去重，空值表示缺少可比行情。"""
    if not calendar:
        write_json(output, dict(days=[], concepts={}, stocks={}))
        return
    extra = concept_returns(calendar, root / 'index')
    columns, series = trend(calendar, by_day, {**extra, **changes})
    groups, names = constituents(root, calendar[-1], series)
    prices = {}
    dates = calendar[-len(columns)-1:]
    if len(dates) == len(columns):
        dates = [None, *dates]
    for code in sorted({c for group in groups.values() for c in group['codes']}):
        h = histories.get(code)
        raw = False
        if h is not None:
            bars = {d:float(p) for d, p, v in zip(h.dates[-20:], h.closes[-20:], h.volumes[-20:]) if v > 0}
        else:
            bars = read(root / 'prices' / f'{code}.json', {})
            unadjusted = read(root / 'raw_prices' / f'{code}.json', {})
            if unadjusted and (max(unadjusted), len(unadjusted)) > (max(bars, default=''), len(bars)):
                bars, raw = unadjusted, True
        prices[code] = [names[code], moves(dates, bars), raw]
    for name, cells in series.items():
        groups[name]['series'] = cells
    write_json(output, dict(days=columns, concepts=groups, stocks=prices))
