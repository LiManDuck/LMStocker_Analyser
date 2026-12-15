"""当日真实信号、观察档案及主板主题聚合。"""
import json
from collections import Counter, defaultdict


from config.stock_universe import is_main_board_code
from front.charts import intraday_payload, kline_payload
from front.strategies.base import jsonable, stock_marks
from src.analysis.factor_report import HORIZONS, write_json
from src.analysis.research_signals import (CAP, TIGER, RAIL, PROB, BOTTOM, PULSE, REGIME, WEAK,
                                          VARIANTS, events)
from src.analysis.strategies.registry import get_strategy
from src.data.history_fetcher import align_benchmark
from src.data.observations import ROOT, auctions, board_map, database, minute_series


def read(path):
    return json.loads(path.read_text()) if path.exists() else {}


def describe(key, v):
    if key == PROB:
        return " · ".join(f"{label} {v[k]:.1f}%（{v[k+'_n']} 日）"
                          for k, label in (("resist","抗跌"),("attack","横盘进攻"),("follow","跟涨")))
    if key in (TIGER, CAP):
        return f"A 日 {v['a_date']} · B/A 量 {v['vol_ratio']:.2f} 倍 · B 涨幅 {v['b_change']:.2f}%"
    if key == RAIL:
        return f"RPS {v['rps120']} / {v['rps250']} · 20 日回撤 {v['max_drawdown_20d']}% · MA20 {v['ma20']:.2f}"
    if key == BOTTOM:
        return f"首板 {v['board_date']} · 爆量 {v['vol_ratio']} 倍 · 维持 {v['sustain_ratio']} 倍 · 整理 {v['days_after']} 日"
    if key == REGIME:
        return f"均超额 {v['avg_excess_pct']:+.2f}% · {v['detail']}"
    if key == WEAK:
        label = "首笔量" if v["volume_mode"] == "auction" else "昨量"
        return f"高开 {v['open_up_pct']:.2f}% · {label} {v['vol_ratio']} 倍 · 10 日 {v['limit_up_10d']} 板"
    if key == PULSE:
        return f"{v['cnt']} 次脉冲 · 最大拉升 {v['max_zf']}% · 回落 {v['pullback']}% · 窗口 {v['zf_3d']:+.2f}%"
    return ""


def aggregate(stocks):
    counts = Counter()
    for s in stocks:
        if s.get("industry"):
            counts[("行业", s["industry"])] += 1
        for t in set(s.get("concepts", [])):
            counts[("板块", t)] += 1
    return [dict(kind=k, name=t, count=n) for (k,t),n in sorted(counts.items(), key=lambda p:(-p[1],p[0]))]


def select(ctx, keys, day, replay_days=0):
    """一次遍历完成日更和近期历史回放。仅使用交易日对应的信号。"""
    active = read(ROOT / "config" / "research.json")
    configured = active.get("versions", {})
    versions = {k: next(v for v in VARIANTS[k] if v.tag == configured.get(k, VARIANTS[k][0].tag))
                for k in keys}
    calendar = [d for d in ctx.bench_dates if d <= day]
    dates = set(calendar[-replay_days:]) if replay_days else set()
    dates.add(day)
    result = {k: defaultdict(list) for k in keys}
    with database() as db:
        themes = board_map(db, day)
        av = auctions(db) if WEAK in keys and versions[WEAK].tag == "auction" else {}
        bench = dict(zip(ctx.bench_dates, ctx.bench_closes)) if ctx.bench_closes is not None else {}
        lookup = getattr(get_strategy(RAIL), "_rps_lookup", None)
        minute_coverage = Counter()
        for code in ctx.universe_codes:
            h = ctx.history_map.get(code)
            if not h or not h.dates or not is_main_board_code(code):
                continue
            aligned = align_benchmark(h, bench)
            minutes = minute_series(db, code, day, max(5, replay_days+3)) if PULSE in keys else {}
            minute_coverage.update(d for d, b in minutes.items() if len(b["times"]) >= 230 and b["times"][-1] == "1500")
            for key, version in versions.items():
                if not replay_days and h.dates[-1] != day:
                    continue
                for s in events(key, version, code, h, aligned, lookup, minutes, av.get(code)):
                    if s.signal_date not in dates:
                        continue
                    v = jsonable(s.values)
                    stock = dict(code=code, name=ctx.code2name.get(code, ""), score=s.score,
                                 price=round(float(h.closes[s.signal_index]), 3),
                                 detail=describe(key, v), values=v, signal_date=s.signal_date)
                    theme = themes.get(code)
                    if theme and theme["as_of"] <= s.signal_date:
                        stock.update(theme)
                    result[key][s.signal_date].append(stock)
        for key in keys:
            version = versions[key]
            for d in sorted(dates):
                stocks = sorted(result[key][d], key=lambda x: (-x["score"], x["code"]))
                for rank, stock in enumerate(stocks, 1):
                    stock["rank"] = rank
                    if d != day:
                        continue
                    code = stock["code"]
                    h = ctx.history_map[code]
                    stock.update(stock_marks(key, stock["values"], h))
                    if not stock["marks"]:
                        stock["marks"].append({"date": d, "label": "信号"})
                    if rank <= ctx.chart_top:
                        stock["kline"] = kline_payload(h, ctx.kline_days, (10,20,250) if key == RAIL else None)
                        if key == PULSE:
                            minutes = minute_series(db, code, d, 5)
                            stock["intraday"] = [intraday_payload(minutes[t], t)
                                                 for t in stock["values"]["window_dates"].split(",")]
                note = version.note
                if key == WEAK:
                    note += "。日线研究与早盘竞价快照分开记录。"
                if key == PULSE:
                    note += f"。{d} 完整分钟覆盖 {minute_coverage[d]} 只。"
                    if not minute_coverage[d] and d != day:
                        del result[key][d]
                        continue
                result[key][d] = dict(strategy=key, version=version.tag, scan_date=d, count=len(stocks),
                                      stocks=stocks, themes=aggregate(stocks), kind="selection", note=note,
                                      source="daily" if d == day else "replay")
    return result, themes


def archive(directory, selection, day, replace=False):
    """保留被替换的历史版本，历史快照不重复写入日 K 线。"""
    path = directory / "history" / (day + ".json")
    old = read(path)
    if (old and not old.get("is_historical") and not replace and selection.get("source") == "replay"
            and old.get("scan_date") in (day, None)):
        return
    if old and old.get("source") == "auction_live" and selection.get("source") != "auction_live":
        write_json(directory / "daily" / path.name, selection)
        return
    if old and (old.get("version"),old.get("source")) != (selection.get("version"),selection.get("source")):
        import hashlib
        digest = hashlib.sha256(path.read_bytes()).hexdigest()[:12]
        write_json(directory / "archive" / f"{day}-{digest}.json", old)
    slim = {k:v for k,v in selection.items() if k not in ("benchmark","stocks")}
    slim["stocks"] = [{k:v for k,v in s.items() if k != "kline"} for s in selection["stocks"]]
    write_json(path, slim)


def follow(directory, ctx, calendar, display, day):
    """从快照日的复权收盘开始观察，缺失交易日不前移或补零。"""
    files = sorted((directory/"history").glob("????-??-??.json"), reverse=True)
    matrix, tracked, kept, quotes = {}, [], [], set()
    grid = {d:i for i,d in enumerate(calendar)}
    for path in files:
        d = path.stem
        if d > day:
            continue
        payload = read(path)
        if payload.get("is_historical") or (payload.get("scan_date") and payload["scan_date"] != d):
            continue
        kept.append(d)
        for stock in payload.get("stocks", []):
            code = stock["code"]
            if not is_main_board_code(code) or stock.get("is_historical"):
                continue
            if len(kept) <= display:
                rec = matrix.setdefault(code, dict(code=code, name=stock.get("name",""), hits={}))
                rec["hits"][d] = 1
            h = ctx.history_map.get(code)
            if not h or d not in grid or d not in h.dates:
                continue
            quotes.add(code)
            start = h.dates.index(d)
            base = h.closes[start]
            if base <= 0:
                continue
            row = dict(day=d, code=code, name=stock.get("name",""), score=stock.get("score"),
                       rank=stock.get("rank"), version=payload.get("version", "旧版"),
                       source=payload.get("source", "replay" if payload.get("recomputed") else "legacy"))
            for n in HORIZONS:
                i = grid[d]+n
                if i < len(calendar) and calendar[i] in h.dates:
                    row[str(n)] = round(float(h.closes[h.dates.index(calendar[i])]/base-1)*100, 2)
            if h.dates[-1] == day and day > d:
                row["latest"] = round(float(h.closes[-1]/base-1)*100, 2)
            tracked.append(row)
    write_json(directory/"tracking.json", dict(day=day, rows=tracked))
    codes = sorted(matrix.values(), key=lambda x: (-len(x["hits"]), x["code"]))
    write_json(directory/"changes.json", dict(dates=kept[:display], codes=codes))
    return kept, quotes


def write_quotes(out, codes, ctx):
    for code in sorted(codes):
        h = ctx.history_map.get(code)
        if h:
            from front.study import pack
            pack(out/"quotes"/(code+".bin"), kline_payload(h, days=800, ma_periods=(10,20,250)))
    if ctx.bench_closes is not None:
        write_json(out/"quotes"/"index.json", dict(name="沪深300", dates=ctx.bench_dates, close=list(ctx.bench_closes)))

