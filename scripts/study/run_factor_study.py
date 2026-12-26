"""主板全量信号研究。单次快照保存在本地 SQLite，摘要可独立重建。"""
import argparse
import hashlib
import json
import sqlite3
import time
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

import numpy as np

from config.stock_universe import get_strategy_stocks
from src.analysis.research_signals import MINUTE_KEYS, RALLY, REBOUND, RAIL, VARIANTS, active_versions, events
from src.analysis.strategies.trailroad_strategy.rps import compute_rps_matrix, make_rps_lookup
from src.data.history_fetcher import align_benchmark, local_history
from src.data.observations import CACHE, auctions, database, minute_series

STUDIES = CACHE / "studies"


def open_snapshot(path):
    db = sqlite3.connect(path)
    db.executescript("""
        CREATE TABLE meta (key TEXT PRIMARY KEY, body TEXT);
        CREATE TABLE signals (
            strategy TEXT, version TEXT, day TEXT, code TEXT, score REAL, details TEXT,
            PRIMARY KEY(strategy,version,day,code)) WITHOUT ROWID;
        CREATE TABLE prices (code TEXT PRIMARY KEY, body BLOB);
    """)
    return db


def snapshot(path, keys, extended=False, compare_active=False, *, grid=None, signal_days=None):
    from scripts.data.sync_study_history import prepend
    import zlib
    started = time.monotonic()
    variants = grid or {k: VARIANTS[k] for k in keys}
    if compare_active:
        active = active_versions(keys)
        if any(v.style=='tiger' for v in active.values()):
            raise ValueError('Tiger 60 日研究请使用 python -m scripts.study.run_tiger_study，旧版固定期研究请去掉 --compare-active')
        if any(v.style=='short' for v in active.values()):
            raise ValueError('小票三日触板请单独运行 python -m scripts.study.run_pulse_study，固定持有比较请显式指定日线策略')
        variants = {k: [v for v in group if v in (group[0], active[k])]
                    for k, group in variants.items()}
    stocks = {r["code"]: r["name"] for r in get_strategy_stocks(as_dataframe=False)}
    benchmark = local_history("sh000300")
    if not benchmark:
        raise RuntimeError("缺少沪深 300 日线")
    if extended:
        benchmark = prepend("sh000300", benchmark)
        if benchmark.dates[0] >= "2023-01-01":
            raise ValueError("早期基准未对齐")
    by_date = dict(zip(benchmark.dates, benchmark.closes))
    if signal_days and list(keys)!=[RALLY]:
        raise ValueError('截取信号日期仅用于放量急拉的独立批次')
    dates=benchmark.dates[-signal_days:] if signal_days else benchmark.dates
    if RALLY in keys:
        from collections import Counter
        from src.analysis.strategies.volume_rally import series
        coverage=Counter()
        specs_cut=[50,60,70,80]
    histories = {}
    fingerprint = hashlib.sha256()
    db = open_snapshot(path)

    def freeze(code, h):
        raw = json.dumps([h.dates, *(v.tolist() for v in (h.opens, h.highs, h.lows, h.closes, h.volumes))],
                         separators=(",", ":"), allow_nan=False).encode()
        fingerprint.update(code.encode() + raw)
        db.execute("INSERT INTO prices VALUES(?,?)", (code, zlib.compress(raw, 1)))

    freeze("index", benchmark)
    for c in sorted(stocks):
        h = local_history(("sh" if c.startswith("6") else "sz") + c)
        if not h or min(h.closes) <= 0:
            continue
        if extended:
            h = prepend(("sh" if c.startswith("6") else "sz") + c, h)
        h.code = c
        histories[c] = h
        freeze(c, h)
    if not histories:
        raise ValueError("没有本地主板行情")
    print("日线", len(histories), "基准", benchmark.dates[0], benchmark.dates[-1], flush=True)
    lookup = make_rps_lookup(*compute_rps_matrix(histories)) if RAIL in keys else None
    specs = {k: [{"tag": v.tag, "note": v.note, "style": v.style,
                  "cooldown": v.cooldown, "config": asdict(v.config(k))} for v in variants[k]] for k in keys}
    minute_count = auction_count = 0
    with database() as store:
        from src.analysis.strategies.index_rebound import index_context
        legs = index_context(store) if REBOUND in keys else None
        av = auctions(store)
        for j, (code, h) in enumerate(histories.items()):
            aligned = align_benchmark(h, by_date)
            minutes = minute_series(store, code, h.dates[-1]) if set(keys).intersection(MINUTE_KEYS) else {}
            minute_count += bool(minutes)
            auction_count += code in av
            for key in keys:
                usable=minutes
                if key==RALLY:
                    usable=series(code,h,minutes,dates)
                    coverage.update(usable.keys())
                for variant in variants[key]:
                    found = events(key, variant, code, h, aligned, lookup, usable, av.get(code), legs)
                    rows = [(key, variant.tag, s.signal_date, code, float(s.score),
                             json.dumps(s.values, ensure_ascii=False, allow_nan=False, default=float))
                            for s in found if s.signal_date in by_date]
                    db.executemany("INSERT INTO signals VALUES(?,?,?,?,?,?)", rows)
            if j % 250 == 0:
                db.commit()
                print(j, "只", int(time.monotonic()-started), "秒", flush=True)
    if RALLY in keys:
        for version in specs[RALLY]:
            version.update(fixed_cuts=specs_cut)
        for d in dates:
            if coverage[d]<.8*len(stocks):
                db.execute('DELETE FROM signals WHERE strategy=? AND day=?',(RALLY,d))
    meta = dict(extended=sum(len(h.dates)>800 for h in histories.values()), stocks=stocks, versions=specs, daily=len(histories), minute=minute_count,
                auction=auction_count, digest=fingerprint.hexdigest(), created=datetime.now().isoformat())
    if signal_days:
        meta.update(signal_start=dates[0],coverage=dict(coverage),universe=len(stocks),
                    minute_source='当日累计均价，分钟原始缓存优先，缺失时取独立补充日。收盘确认。')
    db.executemany("INSERT INTO meta VALUES(?,?)", [(k, json.dumps(v, ensure_ascii=False)) for k,v in meta.items()])
    db.commit()
    print("信号数", db.execute("SELECT count(*) FROM signals").fetchone()[0], path, flush=True)
    db.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--run", default=datetime.now().strftime("%Y%m%d-%H%M%S"))
    ap.add_argument("--strategies", nargs="+", choices=list(VARIANTS), default=list(VARIANTS))
    ap.add_argument("--extended", action="store_true")
    ap.add_argument("--compare-active", action="store_true", help="仅比较各策略基线和当前版本")
    ap.add_argument("--report-only", action="store_true")
    ap.add_argument("--output", type=Path)
    args = ap.parse_args()
    STUDIES.mkdir(exist_ok=True, parents=True)
    path = STUDIES / (args.run + ".sqlite3")
    if not args.report_only:
        if path.exists():
            raise FileExistsError("请使用新的 --run，或使用 --report-only 读取现有快照")
        snapshot(path, args.strategies, args.extended, args.compare_active)
    if not path.exists():
        raise FileNotFoundError(path)
    from src.analysis.factor_report import report
    from src.analysis.factor_audit import audit
    output = args.output or STUDIES / args.run
    report(path, output)
    audit(path, output, output)
