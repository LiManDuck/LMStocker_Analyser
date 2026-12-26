"""对自然交易日历上的信号做前向走势研究。生成分段摘要、案例与完整明细。"""
import json
import sqlite3
import zlib
from collections import defaultdict
from pathlib import Path

import numpy as np

from .reliability import reliability, rank_choice

HORIZONS = (1, 3, 5, 10, 20)
PERIODS = {"early": ("", "2023-08-25"), "train": ("2023-08-25", "2025-07-01"), "validation": ("2025-07-01", "2026-01-01"),
           "test": ("2026-01-01", "9999"), "all": ("", "9999")}
COST = .10  # 双边合计，百分点


def load_prices(db):
    result = {}
    for code, raw in db.execute("SELECT * FROM prices"):
        dates, *arrays = json.loads(zlib.decompress(raw))
        result[code] = ({d: i for i, d in enumerate(dates)}, *map(np.array, arrays))
    return result


def trajectory(prices, calendar, code, day, *, same_open=False):
    """按共同交易日历定位，缺口不顺延。仅当批次明确登记竞价同日观察时才从信号日开盘起算。"""
    index, mo, _, _, mc, _ = prices["index"]
    ix, op, hi, lo, close, volume = prices[code]
    entry = index[day] + (0 if same_open else 1)
    if entry >= len(calendar):
        return {"status": "待开盘"}
    start = calendar[entry]
    i = ix.get(start)
    if i is None or i == 0 or volume[i] <= 0 or op[i] <= 0:
        return {"status": "停牌或缺口"}
    base = op[i]
    if base / close[i-1] >= 1.095:
        return {"status": "开盘近涨停"}
    out = {"start": start, "price": float(base), "status": "观察中"}
    if same_open:
        # 日内浮盈只供观察，T+1 才能卖。
        out['session'] = round(float(100*(close[i]/base-1)), 4)
    for n in HORIZONS:
        end = entry + n
        if end >= len(calendar):
            break
        last = calendar[end]
        j = ix.get(last)
        if j is None or j - i != n or np.min(volume[i:j+1]) <= 0:
            out["status"] = "停牌或缺口"
            break
        ret = (close[j] / base - 1) * 100 - COST
        out[str(n)] = [last, round(float(ret), 4), round(float(ret - (mc[end]/mo[entry]-1)*100), 4),
                       round(float(hi[i:j+1].max()/base-1)*100, 4), round(float(lo[i:j+1].min()/base-1)*100, 4)]
        out["status"] = "完整" if n == HORIZONS[-1] else "观察中"
    return out


def summarize(rows, end, n=5):
    # 不把下一段已知的结果泄露到上一段；按信号日等权再算一份，避免集中爆发日支配均值。
    key = str(n)
    valid = [r for r in rows if key in r and r[key][0] < end]
    if not valid:
        return {"n": 0, "days": 0}
    data = np.array([r[key][1:] for r in valid])
    daily = defaultdict(list)
    for r in valid:
        daily[r["day"]].append(r[key][2])
    means = [np.mean(v) for v in daily.values()]
    ret, ex, peak, trough = data.T
    stats = dict(mean=ret.mean(), median=np.median(ret), excess=ex.mean(),
                 daily_excess=np.mean(means), win=100*np.mean(ret > 0),
                 peak=peak.mean(), trough=trough.mean(), tail=np.percentile(ret, 10),
                 hit=100*np.mean(peak >= 5), fail=100*np.mean(trough <= -5))
    return {"n": len(valid), "days": len(daily), **{k: round(float(v), 3) for k,v in stats.items()}}


def segment(rows, end, lo, hi):
    top = [r for r in rows if r["rank"] <= 3]
    groups = [[r for r in rows if r["score"] <= lo],
              [r for r in rows if lo < r["score"] < hi],
              [r for r in rows if r["score"] >= hi and r["score"] > lo]]
    return {"signals": len(rows), "blocked": sum(r["status"] == "开盘近涨停" for r in rows),
            "horizons": {str(n): summarize(rows, end, n) for n in HORIZONS},
            "top": {str(n): summarize(top, end, n) for n in HORIZONS},
            "bands": [summarize(group, end) for group in groups]}


def version_report(db, key, cfg, prices, calendar, memo, minute_reader=None, *, same_open=False):
    rows = []
    date, rank = None, 0
    for day, code, score in db.execute("""SELECT day,code,score FROM signals WHERE strategy=? AND version=?
                                          ORDER BY day DESC,score DESC,code""", (key, cfg["tag"])):
        rank = rank + 1 if date == day else 1
        date = day
        pair = (code, day)
        if pair not in memo:
            memo[pair] = trajectory(prices, calendar, code, day, same_open=same_open)
        trade = memo[pair]
        if cfg.get('exit_rule') and 'start' in trade and 'exit' not in trade:
            from .price_exit import exit_path
            entry = prices["index"][0][trade['start']]
            trade['exit'] = exit_path(calendar, prices[code], entry, cost=COST,
                                      minute=(lambda d:minute_reader(code,d)) if minute_reader else None)
        rows.append(dict(day=day, code=code, score=score, rank=rank, **memo[pair]))
    train = [r["score"] for r in rows if PERIODS["train"][0] <= r["day"] < PERIODS["train"][1]]
    lo, hi = np.quantile(train, [.3, .7]).tolist() if train else (0., 0.)
    cuts = np.quantile(train, [.2,.4,.6,.8]).tolist() if train else []
    if cfg.get('fixed_cuts'):
        cuts=cfg['fixed_cuts']
    periods = {}
    for label, (start, end) in PERIODS.items():
        part = [r for r in rows if start <= r["day"] < end]
        periods[label] = segment(part, end, lo, hi)
        periods[label]["reliability"] = reliability(part, end, cuts, [d for d in calendar if start <= d < end])
        if cfg.get('exit_rule'):
            from .price_exit import exit_comparison
            periods[label]["exit"] = exit_comparison(part,end,cuts)
        if not train:
            periods[label]["bands"] = []
    return {**cfg, "cuts": cuts, "bounds": [lo, hi] if train else [], "periods": periods}, rows


def choose(versions):
    """仅以前两段决定。分时和竞价不参与短历史选参。"""
    base, *others = versions
    def metric(v, part):
        return v["periods"][part]["top"]["5"]
    def objective(v, part):
        s = metric(v, part)
        return s["daily_excess"] + .25*s["trough"]
    def enough(v):
        return all(metric(v, p)["days"] >= 30 for p in ("train", "validation"))
    if not enough(base):
        return base, "基线训练或验证不足 30 个信号日，保留基线"
    parts = ("train", "validation")
    qualified = [v for v in others if enough(v) and all(
        objective(v, p) > objective(base, p) and
        metric(v, p)["trough"] >= metric(base, p)["trough"] for p in parts)]
    if not qualified:
        return base, "没有同时改善两段风险调整结果的方案，保留基线"
    positive = [v for v in qualified if all(metric(v, p)["daily_excess"] > 0 for p in parts)]
    winner = max(positive or qualified, key=lambda v: min(objective(v, p)-objective(base, p) for p in parts))
    reason = "两段均改善下探和风险调整表现"
    return winner, reason + ("，前三名日均超额均为正" if positive else "，仅作风险优化，超额未稳定转正")


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":")))
    tmp.replace(path)


def report(path: Path, output: Path):
    db = sqlite3.connect(path)
    meta = {k: json.loads(v) for k,v in db.execute("SELECT * FROM meta")}
    prices = load_prices(db)
    calendar = list(prices["index"][0])
    meta["entry_rule"] = "next_open"
    minute_reader = None
    if "minute_source" in meta:
        def minute_reader(code,d):
            if "510300" in meta["minute_source"]:
                from src.data.minute_archive import archive, historical_minutes, STOCK
                with archive() as source:
                    return historical_minutes(source,STOCK,code,d,d).get(d)
            from src.data.observations import database,minute_series
            with database() as source:
                return minute_series(source,code,d,1).get(d)
    stocks = meta.pop("stocks")
    specs = meta.pop("versions")
    for key, variants in specs.items():
        print(key, flush=True)
        same_open = key == 'weak_to_strong' and meta.get('auction_same_open', False)
        meta['entry_rule'] = 'same_open' if same_open else 'next_open'
        memo, versions = {}, []
        for variant in variants:
            entry, rows = version_report(db, key, variant, prices, calendar, memo, minute_reader, same_open=same_open)
            versions.append(entry)
            table = defaultdict(list)
            for r in rows:
                table[r["day"][:4]].append(r)
            entry["years"] = sorted(table, reverse=True)
            for year, subset in table.items():
                write_json(output/key/f"{entry['tag']}-{year}.json", subset)
            print(" ", entry["tag"], len(rows), flush=True)
        if meta.get("rank_first"):
            parent = meta.get("baselines",{}).get(key)
            contenders = [v for v in versions if not parent or v["tag"]==parent or v["tag"] in meta["trials"]]
            selected, reason = rank_choice(contenders, parent)
        else:
            selected, reason = choose(versions)
        write_json(output/key/"summary.json", dict(meta, run=path.stem, strategy=key,
                   start=meta.get("signal_start",calendar[0]), end=calendar[-1], periods=PERIODS, cost=COST,
                   versions=versions, selected=selected["tag"], reason=reason))
    write_json(output/"names.json", stocks)
    db.close()
