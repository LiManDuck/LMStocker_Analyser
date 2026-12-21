"""只重算冻结信号的新排序，合并前序各版本，避免以复查期调参。"""
import argparse
from dataclasses import asdict
from datetime import datetime
import json
import zlib

import numpy as np

from scripts.study.run_factor_study import STUDIES
from scripts.study.run_reference_study import from_snapshot
from src.analysis.front_rank import BASE, EXPERIMENTS, rerank
from src.analysis.research_signals import VARIANTS, StrategySignal
from src.analysis.factor_report import report
from src.analysis.factor_audit import audit
from src.data.history_fetcher import StockHistory, align_benchmark


def recalculate(path):
    db = from_snapshot(STUDIES/'main-r2-20261215.sqlite3',path)
    db.execute('ATTACH DATABASE ? AS tiger',(str(STUDIES/'tiger-r3-20261215.sqlite3'),))
    def meta(source,key):
        return json.loads(db.execute(f"SELECT body FROM {source}.meta WHERE key=?",(key,)).fetchone()[0])
    if meta('base','digest')!=meta('tiger','digest'):
        raise ValueError('虎捕研究行情不一致')
    db.execute("INSERT INTO signals SELECT * FROM base.signals WHERE strategy!='tiger_capture'")
    db.execute("INSERT INTO signals SELECT * FROM tiger.signals WHERE strategy='tiger_capture'")
    specs = {**meta('base','versions'), **meta('tiger','versions')}
    db.execute('CREATE INDEX signals_by_stock ON signals(code,strategy,version)')
    index = json.loads(zlib.decompress(db.execute("SELECT body FROM prices WHERE code='index'").fetchone()[0]))
    bench = dict(zip(index[0],index[4]))
    for k in BASE:
        specs[k].extend(dict(tag=v.tag,note=v.note,style=v.style,cooldown=v.cooldown,
                             config={**asdict(v.config(k)),'parent':BASE[k]})
                        for v in VARIANTS[k] if v.tag in EXPERIMENTS)
    for code,raw in db.execute("SELECT code,body FROM prices WHERE code!='index'"):
        dates,*a = json.loads(zlib.decompress(raw))
        op,hi,lo,cl,vol = map(np.asarray,a)
        h = StockHistory(code,cl,vol,hi,lo,op,dates)
        aligned = align_benchmark(h,bench)
        calendar = {d:i for i,d in enumerate(dates)}
        inserts = []
        for key,tag,day,score,details in db.execute(
                "SELECT strategy,version,day,score,details FROM signals WHERE code=?",(code,)):
            if tag!=BASE[key]:
                continue
            signal = StrategySignal(code,day,calendar[day],score,json.loads(details))
            for trial in EXPERIMENTS:
                s = rerank(key,trial,signal,h,aligned)
                if s is not None:
                    inserts.append((key,trial,day,code,s.score,json.dumps(s.values,ensure_ascii=False,allow_nan=False)))
        db.executemany('INSERT INTO signals VALUES (?,?,?,?,?,?)',inserts)
    db.execute('DROP INDEX signals_by_stock')
    db.executemany('INSERT OR REPLACE INTO meta VALUES(?,?)',[
        (k,json.dumps(v)) for k,v in dict(created=datetime.now().isoformat(),rank_first=True,
        baselines=BASE,trials=list(EXPERIMENTS),versions=specs).items()])
    db.commit()
    db.close()


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--run',required=True)
    args = ap.parse_args()
    path = STUDIES/(args.run+'.sqlite3')
    recalculate(path)
    report(path,STUDIES/args.run)
    audit(path,STUDIES/args.run,STUDIES/args.run)
