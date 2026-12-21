"""只研究小流通盘进攻型分时的次三日触板、封板及可执行性。"""
import argparse
import hashlib
import json
import sqlite3
import zlib
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from pathlib import Path

import numpy as np

from scripts.study.run_reference_study import from_snapshot
from scripts.study.run_minute_study import SOURCE, STUDIES
from src.analysis.factor_report import PERIODS, COST, write_json
from src.analysis.price_exit import cents, first_touch
from src.analysis.reliability import wilson, score_grade
from src.analysis.strategies.offensive_intraday.short import TESTS, CONFIGS, features, score, WaveConfig
from src.analysis.strategies.offensive_intraday import wave
from src.data.minute_archive import DAILY_SOURCE, STOCK, archive, raw_daily, historical_minutes
from src.data.history_fetcher import StockHistory

KEY='offensive_intraday'


def observe(days,raw,bars):
    """完整三日才判命中，D+1 开盘封板时保留标签，不模拟成交。"""
    out={'status':'缺口'}
    if len(days)!=3 or any(d not in raw for d in days):
        return out
    path=[raw[d] for d in days]
    if any(r[7]!=0 or r[8]!=1 or not np.isfinite(r[:6]).all() or min(r[:6])<=0 for r in path):
        return out
    ticks=[tuple(map(cents,(*r[:4],r[5]))) for r in path]
    cap=[(p[4]*11+5)//10 for p in ticks]
    if any(p[1]>up+1 or p[2]<(p[4]*9+5)//10-1 for p,up in zip(ticks,cap)):
        return out
    hits=[j+1 for j,p in enumerate(ticks) if p[1]>=cap[j]]
    seals=[j+1 for j,p in enumerate(ticks) if p[3]>=cap[j]]
    base=ticks[0][0]
    out.update(end=days[-1],first_hit=min(hits,default=0),seal=min(seals,default=0),sellable_hit=any(k>1 for k in hits))
    if base>=cap[0]:
        return dict(out,status='开盘涨停')
    if any(abs(ticks[j][4]-ticks[j-1][3])>1 for j in (1,2)):
        return dict(out,status='除权不计收益')
    out.update(start=days[0],price=base/100,status='待退出')
    stop=(base*95-1)//100
    pending=None
    for j,(d,p,up) in enumerate(zip(days,ticks,cap)):
        o,h,l,c,prev=p
        locked=h==l and h<=(prev*9+5)//10
        if pending:
            if locked:
                continue
            reason,trigger,clock=pending
            price=o
        else:
            hit=first_touch(o,h,l,up,stop,bars.get(d))
            if hit:
                reason,price,clock=hit
            elif j==2:
                reason,price,clock='到期',c,'收盘'
            else:
                continue
            trigger=d
            if j==0 or locked:
                pending=(reason,d,clock)
                continue
        out.update(status='已退出',exit=dict(date=d,price=price/100,reason=reason,trigger=trigger,
                   clock=clock,delayed=bool(pending),net=round(100*(price/base-1)-COST,4)))
        break
    return out


def compute(item):
    code,identity=item
    cached=STUDIES/'pulse_inputs'/identity/(code+'.json')
    if cached.exists():
        return json.loads(cached.read_text())
    with archive() as store:
        bars=historical_minutes(store,STOCK,code)
        raw=raw_daily(store,code)
    with sqlite3.connect(f'file:{SOURCE}?mode=ro',uri=True) as db:
        def read(key):
            data,=db.execute('SELECT body FROM prices WHERE code=?',(key,)).fetchone()
            return json.loads(zlib.decompress(data))
        dates,*a=read(code)
        market=read('index')[0]
    pos={d:i for i,d in enumerate(market)}
    o,h,l,c,v=map(np.asarray,a)
    stock=StockHistory(code,c,v,h,l,o,dates)
    events=[]
    def groups():
        yield None,{tag:cfg for tag,cfg in CONFIGS.items() if not isinstance(cfg,WaveConfig)}
        families={}
        for tag,cfg in CONFIGS.items():
            if isinstance(cfg,WaveConfig):
                families.setdefault(cfg.rules,{})[tag]=cfg
        cached_inputs={}
        for rules,variants in families.items():
            key=wave.bounds(rules)
            if key not in cached_inputs:
                cached_inputs[key]={d:wave.candidates(b,rules) for d,b in bars.items()}
            yield {d:wave.evaluate(data,rules) for d,data in cached_inputs[key].items()},variants

    def all_features():
        for prepared,variants in groups():
            for i,values in features(code,stock,bars,raw,calendar=market,prepared=prepared):
                yield i,values,variants

    observations={}
    for i,values,variants in all_features():
        day=dates[i]
        t=pos.get(day)
        if t is None:
            continue
        if market[t-2:t+1]!=dates[i-2:i+1]:
            values['eligible_three']=False
        if not values['eligible_three'] and not values['pairs']:
            continue
        scores={tag:s for tag,cfg in variants.items() if (s:=score(values,cfg)) is not None}
        if scores:
            if day not in observations:
                observations[day]=observe(market[t+1:t+4],raw,bars)
            events.append([day,code,values,scores,observations[day]])
    write_json(cached,events)
    return events


def stats(rows):
    n=len(rows)
    def pct(count,base=n):
        return round(100*count/base,3) if base else None
    hits=sum(r['first_hit']>0 for r in rows)
    seals=sum(r['seal']>0 for r in rows)
    trades=[r['exit'] for r in rows if r.get('exit')]
    ret=[r['net'] for r in trades]
    bought=[r for r in rows if r.get('start')]
    return dict(n=n,days=len({r['day'] for r in rows}),hits=hits,hit=pct(hits),ci=wilson(hits,n),
                seal=pct(seals),failed=pct(hits-seals),timing=[sum(r['first_hit']==j for r in rows) for j in (1,2,3)],
                blocked=sum(r['status']=='开盘涨停' for r in rows),bought=len(bought),
                after=pct(sum(r['sellable_hit'] for r in bought),len(bought)),
                closed=len(ret),win=pct(sum(x>0 for x in ret),len(ret)),
                median=round(float(np.median(ret)),3) if ret else None,
                tail=round(float(np.percentile(ret,10)),3) if ret else None,
                stop=pct(sum(t['reason']=='止损' for t in trades),len(ret)),
                delayed=sum(t['delayed'] for t in trades))


def segment(rows,cuts,start,end):
    part=[r for r in rows if start<=r['day']<end]
    valid=[r for r in part if r.get('end','9999')<end]
    top=[r for r in valid if r['rank']<=3]
    def bands(group):
        return [stats([r for r in group if score_grade(r['score'],cuts)==i]) for i in range(1,6)] if cuts else []
    return dict(signals=len(part),first=stats([r for r in top if r['rank']==1]),three=stats(top),all=stats(valid),
                grades=bands(valid),front_grades=bands(top),
                turnover=[stats([r for r in valid if lo<r['turnover']<=hi]) for lo,hi in ((0,3),(3,5),(5,8),(8,100))])


def run(name,jobs,prepare):
    path=STUDIES/(name+'.sqlite3')
    root=STUDIES/name
    if path.exists():
        raise ValueError('请指定未使用的批次')
    with archive() as store:
        inputs=dict(store.execute('SELECT symbol,digest FROM instruments WHERE source=?',(STOCK,)))
    with sqlite3.connect(f'file:{SOURCE}?mode=ro',uri=True) as source:
        codes=[c for c, in source.execute("SELECT code FROM prices WHERE code!='index'")]
        digest=json.loads(source.execute("SELECT body FROM meta WHERE key='digest'").fetchone()[0])
    codes.sort(key=lambda c:hashlib.sha256(('intraday-v1-'+c).encode()).hexdigest())
    pool=[c for c in codes[:160] if c in inputs]
    if not prepare and len(pool)!=160:
        raise ValueError('固定 160 只尚未下载完成')
    print('样本数',len(pool),flush=True)
    sha=hashlib.sha256((digest+DAILY_SOURCE).encode())
    for f in [Path(__file__),Path('src/analysis/factor_spec.py'),Path('src/analysis/price_exit.py'), *sorted(Path('src/analysis/strategies/offensive_intraday').glob('*.py'))]:
        sha.update(f.read_bytes())
    items=[(c,sha.hexdigest()[:16]+inputs[c][:16]) for c in pool]
    with ProcessPoolExecutor(jobs) as workers:
        rows=[r for group in workers.map(compute,items) for r in group]
    if prepare:
        return
    sha.update(json.dumps({c:inputs[c] for c in pool},sort_keys=True).encode())
    db=from_snapshot(SOURCE,path)
    names=json.loads(db.execute("SELECT body FROM meta WHERE key='stocks'").fetchone()[0])
    write_json(root/'names.json',names)
    versions=[]
    for tag,(note,_) in TESTS.items():
        counts=Counter()
        trades=[]
        from src.analysis.strategies.offensive_intraday.short import explain
        for day,code,values,scores,out in sorted((r for r in rows if tag in r[3]),key=lambda r:(r[0],-r[3][tag],r[1])):
            values=explain(values,CONFIGS[tag])
            counts[day]+=1
            s=scores[tag]
            db.execute('INSERT INTO signals VALUES(?,?,?,?,?,?)',(KEY,tag,day,code,s,json.dumps(values)))
            trades.append(dict(day=day,code=code,score=s,rank=counts[day],turnover=values['turnover'],
                               cap=values['float_cap'],**out))
        train=[r['score'] for r in trades if r['day']<PERIODS['train'][1]]
        cuts=np.quantile(train,[.2,.4,.6,.8]).tolist() if train else []
        periods={label:segment(trades,cuts,*bounds) for label,bounds in PERIODS.items()}
        years=sorted({r['day'][:4] for r in trades},reverse=True)
        for y in years:
            write_json(root/KEY/f'{tag}-{y}.json',[r for r in reversed(trades) if r['day'][:4]==y])
        versions.append(dict(tag=tag,style='short',note=note,config=asdict(CONFIGS[tag]),cooldown=1,
                             cuts=cuts,periods=periods,years=years))
        print(tag,len(trades),[(g['three']['n'],g['three']['hit']) for g in [periods[k] for k in ('train','validation','test')]])
    summary=dict(run=name,strategy=KEY,pulse_short=True,periods=PERIODS,start='2023-08-25',end='2026-08-06',
                 digest=digest,minute_digest=sha.hexdigest(),raw_digest=DAILY_SOURCE,stocks=len(pool),versions=versions,
                 cost=COST,entry_rule='next_open',selected='W1',reason='W1 当日与 W3 近三日分别排名。整段量、波内和波后回吐均要通过。保留 T10、T11 同池对照，样本有限')
    write_json(root/KEY/'summary.json',summary)
    db.execute("INSERT OR REPLACE INTO meta VALUES('pulse_short',?)",(json.dumps(summary),))
    db.commit()
    db.close()


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--run',required=True)
    ap.add_argument('--jobs',type=int,default=4)
    ap.add_argument('--prepare',action='store_true')
    a=ap.parse_args()
    run(a.run,a.jobs,a.prepare)
