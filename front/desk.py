"""当日真实信号、观察档案及主板主题聚合。"""
import json
from collections import Counter, defaultdict

from config.concepts import classify_boards
from config.stock_universe import is_main_board_code
from front.study import pack
from front.charts import intraday_payload, kline_payload
from front.strategies.base import jsonable, stock_marks
from src.analysis.factor_report import HORIZONS, write_json
from src.analysis.research_signals import PULSE, RAIL, RALLY, REBOUND, MINUTE_KEYS, WEAK, active_versions, describe, events
from src.analysis.strategies.registry import get_strategy
from src.data.history_fetcher import align_benchmark
from src.data.observations import auctions, board_map, database, minute_series


def read(path):
    return json.loads(path.read_text()) if path.exists() else {}


def theme_counts(stocks):
    counts = Counter()
    for s in stocks:
        if s.get("industry"):
            counts[("行业", s["industry"])] += 1
        for t in set(s.get("topics", [])):
            counts[("上位概念", t)] += 1
        for t in set(s.get("concepts", [])):
            counts[("板块", t)] += 1
    return counts


def aggregate(stocks, population=None):
    counts = theme_counts(stocks)
    groups = []
    covered = sum(bool(s.get("industry")) for s in stocks)
    for (kind, name), n in sorted(counts.items(), key=lambda p:(-p[1],p[0])):
        entry = dict(kind=kind, name=name, count=n)
        if population and covered:
            total, members = population
            size = members[kind, name]
            if size >= n:
                entry.update(members=size, lift=round((n/covered)/(size/total), 2))
        groups.append(entry)
    return groups


def rally_seals(rows, histories, previous=None):
    """给展示层标记信号日收盘涨停，保留原始榜单和已滚出日线窗口的历史标记。"""
    from src.analysis.tiger import limit_flags
    by_code = defaultdict(set)
    for row in rows:
        by_code[row['code']].add(row['day'])
    sealed = defaultdict(list)
    previous = previous or {}
    for code, days in sorted(by_code.items()):
        h = histories.get(code)
        positions = {d:i for i,d in enumerate(h.dates)} if h else {}
        flags = limit_flags(code,h) if positions else None
        for day in days:
            i = positions.get(day)
            if i is None or (i == 0 and not flags.exact[i]):
                hit = code in previous.get(day, ())
            else:
                hit = flags.sealed[i]
            if hit:
                sealed[day].append(code)
    return dict(sorted(sealed.items()))


def pulse_orders(stocks,day_ready=True):
    for field,score in [('day_rank','day_score'),('rolling_rank','rolling_score')]:
        if field=='rolling_rank' and not day_ready:
            for s in stocks:
                s[score]=None
        group=sorted((s for s in stocks if s.get(score)!=None),key=lambda s:(-s[score],s['code']))
        for rank,stock in enumerate(group,1):
            stock[field]=rank
    stocks[:]=[s for s in stocks if s.get('day_rank') or s.get('rolling_rank')]
    stocks.sort(key=lambda s:(s.get('day_rank',999999),s.get('rolling_rank',999999),s['code']))


def select(ctx, keys, day, replay_days=0, history_only=False, companion=None):
    """一次遍历完成日更和近期历史回放。仅使用交易日对应的信号。"""
    versions = active_versions(keys)
    dual=companion and PULSE in versions and versions[PULSE].style=='short'
    calendar = [d for d in ctx.bench_dates if d <= day]
    dates = set(calendar[-replay_days:]) if replay_days else set()
    dates.add(day)
    result = {k: defaultdict(list) for k in keys}
    with database() as db:
        themes = classify_boards(board_map(db, day))
        mapped = [themes[code] for code in ctx.universe_codes if code in themes and
                  code in ctx.history_map and ctx.history_map[code].dates[-1] == day]
        population = (len(mapped), theme_counts(mapped)) if mapped else None
        av = auctions(db) if WEAK in keys and versions[WEAK].tag == "auction" else {}
        bench = dict(zip(ctx.bench_dates, ctx.bench_closes)) if ctx.bench_closes is not None else {}
        lookup = getattr(get_strategy(RAIL), "_rps_lookup", None)
        from src.analysis.strategies.index_rebound import market_legs
        market = minute_series(db, 'sh000300', day, max(5, replay_days+3)) if REBOUND in keys else {}
        legs = market_legs(market)
        minute_coverage = Counter()
        rally_coverage = Counter()
        for code in ctx.universe_codes:
            h = ctx.history_map.get(code)
            if not h or not h.dates or not is_main_board_code(code):
                continue
            aligned = align_benchmark(h, bench)
            minutes = minute_series(db, code, day, max(5, replay_days+3)) if set(keys).intersection(MINUTE_KEYS) else {}
            minute_coverage.update(d for d, b in minutes.items() if len(b["times"]) >= 230 and b["times"][-1] == "1500")
            for key, version in versions.items():
                if not replay_days and h.dates[-1] != day:
                    continue
                if key == RALLY:
                    from src.analysis.strategies.volume_rally import series
                    usable=series(code,h,minutes,dates)
                    rally_coverage.update(usable.keys())
                    found=events(key,version,code,h,minutes=usable)
                elif dual and key==PULSE:
                    from src.analysis.strategies.offensive_intraday.short import dual_signals
                    found=dual_signals(code,h,minutes,version.tag,companion,calendar)
                else:
                    found=events(key, version, code, h, aligned, lookup, minutes, av.get(code), legs, calendar=calendar)
                for s in found:
                    if s.signal_date not in dates:
                        continue
                    if version.style=='short' and ',' in s.values['window_dates']:
                        ix = calendar.index(s.signal_date)
                        if s.values['window_dates'].split(',') != calendar[max(0,ix-2):ix+1]:
                            continue
                    v = jsonable(s.values)
                    stock = dict(code=code, name=ctx.code2name.get(code, ""), score=s.score,
                                 price=round(float(h.closes[s.signal_index]), 3),
                                 detail=describe(key, v), values=v, signal_date=s.signal_date)
                    if dual and key==PULSE:
                        stock.update(day_score=v['day_score'],rolling_score=v['rolling_score'])
                    theme = themes.get(code)
                    if theme and theme["as_of"] <= s.signal_date:
                        stock.update(theme)
                    result[key][s.signal_date].append(stock)
        for key in keys:
            version = versions[key]
            for d in sorted(dates):
                thin=missing=False
                stocks = sorted(result[key][d], key=lambda x: (-x["score"], x["code"]))
                if dual and key==PULSE:
                    pos=calendar.index(d)
                    ready=pos>=2 and all(minute_coverage[t]>=.8*len(ctx.universe_codes) for t in calendar[pos-2:pos+1])
                    pulse_orders(stocks,ready)
                for rank, stock in enumerate(stocks, 1):
                    stock["rank"] = rank
                    if d != day or history_only:
                        continue
                    code = stock["code"]
                    h = ctx.history_map[code]
                    stock.update(stock_marks(key, stock["values"], h))
                    if not stock["marks"]:
                        stock["marks"].append({"date": d, "label": "信号"})
                    if rank <= ctx.chart_top:
                        window = max(120, ctx.kline_days) if version.style in ('active','balanced') else ctx.kline_days
                        if version.style == 'tiger':
                            window = max(window, int(stock['values']['interval']) + 62)
                        stock["kline"] = kline_payload(h, window, (10,20,250) if key == RAIL else None)
                        if key in MINUTE_KEYS and key != RALLY:
                            minutes = minute_series(db, code, d, 5)
                            stock["intraday"] = [intraday_payload(minutes[t], t)
                                                 for t in stock["values"]["window_dates"].split(",")]
                            if key == REBOUND:
                                stock["intraday"].append(intraday_payload(market[d], d+" 沪深300"))
                note = version.note
                if version.style == 'balanced':
                    note += '。箱宽按最高价 / 最低价 − 1，日振幅按高低价差 / 昨收，波动率按收盘涨跌幅标准差。活跃度筛选版，未通过训练和验证双段收益提升标准。'
                if version.style=='short':
                    note += '。仅估算流通市值不超过 80 亿，股本取信号日或此前 90 天内的可用记录。只跟踪未来三日触板，最早下一交易日买入'
                if key.startswith("tiger") and version.style != 'tiger':
                    note = note.replace("当日量比", "B/A 量比")
                if key == WEAK:
                    note = note.replace("当日量比", "昨日量比")
                    note += "。日线研究与早盘竞价快照分开记录。"
                if key in MINUTE_KEYS:
                    coverage = rally_coverage if key == RALLY else minute_coverage
                    if key == RALLY:
                        note += f"。{d} 分钟覆盖 {coverage[d]}/{len(ctx.universe_codes)} 只。"
                    else:
                        note += f"。{d} 完整分钟覆盖 {coverage[d]} 只。"
                    missing = key == REBOUND and (d not in market or len(market[d]["times"]) < 230
                                                  or market[d]["times"][-1] != "1500")
                    if missing:
                        note += "沪深300分钟数据不完整，暂停筛选。"
                    # 早期只有个别股票的试采日不构成完整市场截面。
                    width=3 if version.style=='short' and version.config(key).pattern!='日内连续' else 1
                    pos=calendar.index(d)
                    span=calendar[max(0,pos-width+1):pos+1]
                    thin=len(span)<width or any(coverage[t]<.8*len(ctx.universe_codes) for t in span)
                    if (thin or missing) and d != day:
                        del result[key][d]
                        continue
                tag=version.tag
                if dual and key==PULSE:
                    tag+='+'+companion
                    note=note.rstrip('。')+'。近三日榜取三个交易日强度均值，至少一天连续进攻，当天可无进攻。两榜独立排序。'
                    if not ready:
                        note+='三个交易日分钟截面不足，暂停近三日榜。'
                result[key][d] = dict(strategy=key, version=tag, scan_date=d, count=len(stocks),
                                      stocks=stocks, themes=aggregate(stocks, population if d == day else None),
                                      kind="selection", note=note, complete=not (thin or missing),
                                      source="daily" if d == day and not history_only else "replay")
                if key == RALLY:
                    result[key][d].update(coverage=coverage[d],universe=len(ctx.universe_codes))
    return result, themes


def archive(directory, selection, day, replace=False):
    """保留被替换的历史版本，历史快照不重复写入日 K 线。"""
    path = directory / "history" / (day + ".json")
    old = read(path)
    if (old and not old.get("is_historical") and not replace and selection.get("source") == "replay"
            and old.get("scan_date") in (day, None)
            and not (directory.name == RALLY and old.get("source") == "replay"
                     and old.get("version") != selection.get("version"))):
        return
    if old and old.get("source") == "auction_live" and selection.get("source") != "auction_live":
        write_json(directory / "daily" / path.name, selection)
        return
    if old and (old.get("source") == "auction_live" or
                (old.get("version"), old.get("source")) != (selection.get("version"), selection.get("source"))):
        import hashlib
        digest = hashlib.sha256(path.read_bytes()).hexdigest()[:12]
        write_json(directory / "archive" / f"{day}-{digest}.json", old)
    if selection.get("source") == "auction_live":
        write_json(path, selection)
        return
    slim = {k:v for k,v in selection.items() if k not in ("benchmark","stocks")}
    slim["stocks"] = [{k:v for k,v in s.items() if k != "kline"} for s in selection["stocks"]]
    write_json(path, slim)


def update_outcome(row,h,calendar,grid,day,opening):
    d=row['day']
    row['as_of']=day
    row.pop('current_close',None)
    row.pop('latest',None)
    row["available"]=True
    start = h.dates.index(d)

    base = h.opens[start] if opening else h.closes[start]
    if base <= 0 or h.volumes[start]<=0:
        return
    row['signal_close']=round(float(h.closes[start]),3)
    if opening:
        row.update(signal_open=round(float(base),3),session=round(float(h.closes[start]/base-1)*100,2))
    if h.dates[-1]==day and h.volumes[-1]>0:
        row['current_close']=round(float(h.closes[-1]),3)
    for n in HORIZONS:
        row.pop(str(n), None)
    for n in HORIZONS:
        i = grid[d]+n
        if i >= len(calendar) or calendar[i] > day or start+n >= len(h.dates):
            break
        if h.dates[start+n] != calendar[i] or min(h.volumes[start:start+n+1]) <= 0:
            break
        row[str(n)] = round(float(h.closes[start+n]/base-1)*100, 2)
    if h.dates[-1] == day and (day > d or opening) and h.volumes[-1]>0:
        row["latest"] = round(float(h.closes[-1]/base-1)*100, 2)


def month_start(day):
    """最近一个月的同号日期，超出上月天数时取上月末。"""
    from calendar import monthrange
    from datetime import date
    d=date.fromisoformat(day)
    y,m=(d.year,d.month-1) if d.month>1 else (d.year-1,12)
    return date(y,m,min(d.day,monthrange(y,m)[1])).isoformat()


def follow(directory, ctx, calendar, display, day, *, recent_only=False):
    """竞价以开盘为基准，其他按复权收盘。缺失交易日不前移或补零。"""
    from .replay import frames
    matrix, tracked, kept, quotes, manifest = {}, [], [], set(), []
    grid = {d:i for i,d in enumerate(calendar)}
    cutoff=month_start(day) if recent_only else None
    previous_data=read(directory/'tracking.json')
    prior = {(r["day"], r["code"], r.get("version"), r.get("source")): r
             for r in previous_data.get("rows", [])}
    for d,kind,payload in frames(directory,day):
        primary = not kept or kept[-1]!=d
        if primary:
            kept.append(d)
        manifest.append(dict(day=d,kind=kind,primary=primary,version=payload.get('version') or '旧版',
                             count=len(payload.get('stocks',[])),source=payload.get('source') or 'legacy'))
        if payload.get('coverage') is not None:
            manifest[-1].update(coverage=payload['coverage'],universe=payload['universe'])
        for rank,stock in enumerate(payload.get("stocks", []),1):
            code = stock["code"]
            if not is_main_board_code(code) or stock.get("is_historical"):
                continue
            if primary and len(kept) <= display:
                rec = matrix.setdefault(code, dict(code=code, name=stock.get("name",""), hits={}))
                rec["hits"][d] = 1
            row = dict(day=d, code=code, name=stock.get("name",""), score=stock.get("score"),
                       rank=stock.get("rank") or rank, kind=kind, primary=primary, version=payload.get("version") or "旧版",
                       source=payload.get("source", "replay" if payload.get("recomputed") else "legacy"))
            if payload.get('strategy') == RALLY:
                row['detail']=stock.get('detail','')
            for field in ('rolling_rank','day_rank','rolling_score','day_score'):
                if stock.get(field) is not None:
                    row[field]=stock[field]
            if stock.get("values",{}).get("board_10") is not None:
                for field in ('board_5','board_10','last_board','board_exact'):
                    row[field]=stock["values"][field]
            previous = prior.get((d, code, row["version"], row["source"]), {})
            if cutoff and d<cutoff and previous:
                saved={**previous,'primary':primary,'kind':kind}
                if saved.get('latest') is not None and previous_data.get('day'):
                    saved.setdefault('as_of',previous_data['day'])
                tracked.append(saved)
                continue
            # 已到期的观测独立于滚动行情缓存保存。最新涨跌只允许用当天收盘计算。
            row.update({str(n): previous[str(n)] for n in HORIZONS if str(n) in previous})
            tracked.append(row)
            h = ctx.history_map.get(code)
            if not h or d not in grid or d not in h.dates:
                continue
            quotes.add(code)
            update_outcome(row,h,calendar,grid,day,directory.name==WEAK)
    write_json(directory/"tracking.json", dict(day=day, rows=tracked,frames=manifest))
    codes = sorted(matrix.values(), key=lambda x: (-len(x["hits"]), x["code"]))
    write_json(directory/"changes.json", dict(dates=kept[:display], codes=codes))
    return kept, quotes


def track_auction(directory, selection, display=30):
    """收盘前保留上一次观察价格，只合并今天的原始竞价快照。"""
    day=selection['scan_date']
    previous=read(directory/'tracking.json')
    manifest=[dict(day=day,kind='history',primary=True,version=selection['version'],
                   source='auction_live',count=len(selection['stocks']))]
    manifest.extend(f for f in previous.get('frames',[]) if f['day']<day)
    rows=[dict(day=day,kind='history',primary=True,version=selection['version'],source='auction_live',
               rank=s.get('rank') or rank,code=s['code'],name=s['name'],score=s.get('score'))
          for rank,s in enumerate(selection['stocks'],1) if is_main_board_code(s['code'])]
    rows.extend(r for r in previous.get('rows',[]) if r['day']<day)
    dates=[f['day'] for f in manifest if f['primary']]
    matrix={}
    for row in rows:
        if not row.get('primary',True) or row['day'] not in dates[:display]:
            continue
        code=row['code']
        matrix.setdefault(code,dict(code=code,name=row['name'],hits={}))['hits'][row['day']]=1
    codes=sorted(matrix.values(),key=lambda x:(-len(x['hits']),x['code']))
    write_json(directory/'changes.json',dict(dates=dates[:display],codes=codes))
    write_json(directory/'tracking.json',dict(day=previous.get('day','上个收盘日'),frames=manifest,rows=rows))
    return dates


def write_quotes(out, codes, ctx):
    for code in sorted(codes):
        h = ctx.history_map.get(code)
        if h:
            pack(out/"quotes"/(code+".bin"), kline_payload(h, days=800, ma_periods=(10,20,250)))
    if ctx.bench_closes is not None:
        write_json(out/"quotes"/"index.json", dict(name="沪深300", dates=ctx.bench_dates, close=list(ctx.bench_closes)))
