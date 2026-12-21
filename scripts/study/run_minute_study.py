"""冻结主板分时实验。近期指数全截面和历史 ETF 代理样本独立运行，不混合排名。"""
import argparse
import hashlib
import json
import sqlite3
import zlib
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, replace
from datetime import datetime
from pathlib import Path

import numpy as np

from scripts.study.run_reference_study import from_snapshot
from scripts.study.run_factor_study import STUDIES
from scripts.data.sample_minutes import STOCK, FUND
from src.analysis.research_signals import MINUTE_KEYS, PULSE, REBOUND, VARIANTS, events
from src.analysis.strategies.index_rebound import market_legs
from src.analysis.strategies.offensive_intraday.signal import apply_last_day
from src.analysis.factor_report import report, write_json
from src.analysis.factor_audit import audit
from src.data.observations import CACHE, database, minute_series
from src.data.minute_archive import archive, historical_minutes
from src.data.history_fetcher import StockHistory, align_benchmark

PRICE_RUN = 'main-r2-20261215'
SOURCE = STUDIES/(PRICE_RUN+'.sqlite3')
RECENT = ('2026-12-04','2026-12-15')
HISTORY = ('2023-08-25','2026-08-06')


def variants(history):
    return {key:[v for v in VARIANTS[key] if not history or key == REBOUND or
                 v.tag == 'v3' or v.tag.startswith('v5')] for key in (PULSE,REBOUND)}


def read_minutes(code, history):
    if history:
        with archive() as db:
            return historical_minutes(db, FUND if code=='510300' else STOCK, code, *HISTORY)
    with database() as db:
        return {d:b for d,b in minute_series(db,code,RECENT[1]).items() if d>=RECENT[0]}


def init(history):
    global bench, legs, specs
    specs = variants(history)
    with sqlite3.connect(f'file:{SOURCE}?mode=ro', uri=True) as db:
        raw, = db.execute("SELECT body FROM prices WHERE code='index'").fetchone()
    dates, *a = json.loads(zlib.decompress(raw))
    bench = dict(zip(dates,a[3]))
    index = read_minutes('510300' if history else 'sh000300', history)
    if not index:
        raise ValueError('缺少指数或代理行情')
    cfg = specs[REBOUND][0].config(REBOUND)
    legs = [t for t in market_legs(index) if t[-2]>=cfg.drop and t[-1]>=cfg.acceleration]


def compute(item):
    code, history, prefix = item
    dest = CACHE/'minute_signals'/prefix/(code+'.json')
    if history and dest.exists():
        return json.loads(dest.read_text())
    bars = read_minutes(code,history)
    if not bars:
        return [],0
    with sqlite3.connect(f'file:{SOURCE}?mode=ro',uri=True) as db:
        raw, = db.execute('SELECT body FROM prices WHERE code=?',(code,)).fetchone()
    dates,*a = json.loads(zlib.decompress(raw))
    o,h,l,c,v = map(np.asarray,a)
    stock = StockHistory(code,c,v,h,l,o,dates)
    aligned = align_benchmark(stock,bench)
    rows = []
    for key, group in specs.items():
        for variant in group:
            if key == PULSE and variant.tag in ('v5b','v5c','v5d'):
                cfg = variant.config(key)
                found = [replace(s,score=w,values=dict(s.values,score=w)) for s in strict
                         if (w:=apply_last_day(s.values,cfg)) is not None]
            else:
                found = events(key,variant,code,stock,aligned,minutes=bars,legs=legs)
                if key == PULSE and variant.tag == 'v5a':
                    strict = found
            for s in found:
                if s.signal_date not in bench or v[s.signal_index]<=0:
                    continue
                rows.append((key,variant.tag,s.signal_date,code,float(s.score),
                             json.dumps(s.values,ensure_ascii=False,default=float,allow_nan=False)))
    result = [rows,sum(len(b['times'])>=230 and b['times'][-1]=='1500' for b in bars.values())]
    if history:
        write_json(dest,result)
    return result


def run(name,history,jobs,prepare):
    path = STUDIES/(name+'.sqlite3')
    if not prepare and path.exists():
        raise ValueError('已有冻结批次，请换名')
    files = [Path(__file__),'src/analysis/research_signals.py','src/analysis/strategies/index_rebound.py',
             'cache/sw_raw.csv', *[Path('src/analysis/strategies/offensive_intraday')/f
                                  for f in ('formula.py','config.py','signal.py')]]
    fingerprint = hashlib.sha256()
    for f in files:
        fingerprint.update(Path(f).read_bytes())
    with sqlite3.connect(f'file:{SOURCE}?mode=ro',uri=True) as db:
        codes = [c for c, in db.execute("SELECT code FROM prices WHERE code!='index' ORDER BY code")]
        fingerprint.update(db.execute("SELECT body FROM meta WHERE key='digest'").fetchone()[0].encode())
    inputs = {}
    if history:
        with archive() as db:
            inputs = dict(db.execute("SELECT symbol,digest FROM instruments WHERE source IN (?,?)",(STOCK,FUND)))
        universe = sorted(codes,key=lambda c:hashlib.sha256(('intraday-v1-'+c).encode()).hexdigest())[:160]
        codes = [c for c in universe if c in inputs]
        if not prepare and len(codes)!=160:
            raise ValueError(f'历史样本未齐，已有 {len(codes)}/160，先运行 scripts.data.sample_minutes')
        fingerprint.update(inputs['510300'].encode())
    prefix = fingerprint.hexdigest()[:16]
    items = [(c,history,prefix+'-'+inputs.get(c,'')[:16]) for c in codes]
    print('个股数',len(items), '标识',prefix,flush=True)
    if not prepare:
        db = from_snapshot(SOURCE,path)
    coverage = {}
    with ProcessPoolExecutor(jobs,initializer=init,initargs=(history,)) as pool:
        for i,(rows,n) in enumerate(pool.map(compute,items,chunksize=1)):
            if n:
                coverage[codes[i]] = n
            if not prepare:
                db.executemany('INSERT INTO signals VALUES(?,?,?,?,?,?)',rows)
                fingerprint.update(json.dumps(rows).encode())
            if (i+1)% (10 if history else 250)==0:
                print(i+1,len(coverage),flush=True)
    if prepare:
        return
    specs = {k:[dict(tag=v.tag,note=v.note,config=asdict(v.config(k)),style=v.style,cooldown=v.cooldown,
                     exit_rule='board_stop_5') for v in group] for k,group in variants(history).items()}
    meta = dict(versions=specs,minute=len(coverage),rank_first=True,created=datetime.now().isoformat(),
                minute_days=sum(coverage.values()),minute_dates=HISTORY if history else RECENT,
                minute_source='历史抽样 · 510300 ETF 代理' if history else '近期截面 · 沪深300指数',
                minute_digest=fingerprint.hexdigest())
    db.executemany('INSERT OR REPLACE INTO meta VALUES(?,?)',[(k,json.dumps(v,ensure_ascii=False)) for k,v in meta.items()])
    db.commit()
    db.close()
    root = STUDIES/name
    write_json(root/'minute_manifest.json',dict(files=inputs,coverage=coverage,source=meta['minute_source']))
    report(path,root)
    audit(path,root,root)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', required=True)
    parser.add_argument('--history',action='store_true')
    parser.add_argument('--prepare',action='store_true',help='预计算历史样本，允许增量下载后追加')
    parser.add_argument('--jobs',type=int,default=4)
    args = parser.parse_args()
    run(args.run,args.history,args.jobs,args.prepare)
