"""双虎可交易性、竞价同日交集与三态的同行对照。"""
import argparse
import csv
import json
import sqlite3
from collections import Counter, defaultdict

import numpy as np

from scripts.study.run_astra_study import performance
from scripts.study.run_factor_study import STUDIES
from src.analysis.astra import Panel, peers
from src.analysis.factor_report import PERIODS, COST, write_json
from src.data.observations import database, auctions


def ranked(db,key,tag):
    previous = None
    for d,c,details in db.execute("""SELECT day,code,details FROM signals WHERE strategy=? AND version=?
                                  ORDER BY day,score DESC,code""",(key,tag)):
        rank = rank+1 if d==previous else 1
        previous = d
        yield d,c,rank,json.loads(details)


def future(x, i, offset=1, horizon=5):
    block = x[i+offset:i+offset+horizon+1]
    if len(block) <= horizon:
        return np.full(x.shape[1],np.nan)
    ok = (block[0,:,0]/x[i+offset-1,:,3]<1.095) & np.isfinite(block[:,:,3]).all(axis=0)
    return np.where(ok,(block[-1,:,3]/block[0,:,0]-1)*100-COST,np.nan)


def check(db, panel, out):
    ds = {d:i for i,d in enumerate(panel.dates)}
    cs = {c:i for i,c in enumerate(panel.codes)}
    pit = Panel.historical()
    pc = {c:i for i,c in enumerate(pit.codes)}
    pd = {d:i for i,d in enumerate(pit.dates)}
    labels = ['无记录','停牌或无量','ST或状态未知','可观察','开盘达到估算上限','上市初段']
    summary = {}
    with (out/'eligibility.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(['策略','信号日','代码','名次','原近板规则','状态核验','5日净收益'])
        for key,tag in [('tiger_capture','v4'),('tiger_strategy','v2')]:
            tally = Counter()
            samples = defaultdict(list)
            for d,c,rank,_ in ranked(db,key,tag):
                i,j = ds[d],cs[c]
                if i+1>=len(ds) or panel.dates[i+1]>pit.dates[-1]:
                    tally['超出快照']+=1
                    continue
                entry = panel.dates[i+1]
                status = '无记录'
                if c in pc and entry in pd and d in pd:
                    flag = int(pit.values[pd[d],pc[c],5])
                    status = ('信号日'+labels[flag] if flag not in (3,4) else
                              labels[int(pit.values[pd[entry],pc[c],5])])
                orig = bool(panel.values[i+1,j,0]/panel.values[i,j,3]<1.095)
                ret = future(panel.values,i)[j]
                tally[status]+=1
                tally['原允许但剔除']+=int(orig and status!='可观察')
                tally['原拒绝但新规则允许']+=int(not orig and status=='可观察')
                if rank<=3 and np.isfinite(ret):
                    samples['原前三'].append((d,ret))
                    if status=='可观察':
                        samples['交集前三'].append((d,ret))
                writer.writerow([key,d,c,rank,int(orig),status,round(ret,3) if np.isfinite(ret) else ''])
            summary[key] = dict(counts=dict(tally),stats={k:performance(a) for k,a in samples.items()})
    result = defaultdict(list)
    cache = {}
    for d,c,r,_ in ranked(db,'conditional_strength','R2a'):
        if r>3: continue
        i,j = ds[d],cs[c]
        if i+6>=len(ds): continue
        if d not in cache:
            ret = future(panel.values,i)
            ref = peers(panel.groups[i]//100,ret,np.isfinite(panel.values[i,:,3]))
            cache[d] = ret,ref
        ret,ref = cache[d]
        if np.isfinite(ret[j]+ref[j]):
            for k,(lo,hi) in PERIODS.items():
                if lo<=d and panel.dates[i+6]<hi:
                    result[k,'净收益'].append((d,ret[j]))
                    result[k,'相对同业'].append((d,ret[j]-ref[j]))
    summary['conditional_strength'] = {p+g:performance(v) for (p,g),v in result.items()}
    with database() as store:
        proxy = auctions(store)
        real = defaultdict(dict)
        for c,d,v in store.execute("SELECT code,day,hands FROM auction_open WHERE source='verified'"):
            real[c][d] = v
    groups = defaultdict(list)
    for d,c,r,v in ranked(db,'weak_to_strong','v3'):
        i,j = ds[d],cs[c]
        def ratio(src):
            s = src.get(c,{})
            prev = [s.get(x) for x in panel.dates[i-5:i]]
            if len(prev)==5 and all(prev[-2:]) and s.get(d):
                return s[d]/np.mean([x for x in prev if x])
        first,true = ratio(proxy),ratio(real)
        if first is None: continue
        for k,passed in [('共同池',True),('昨量',v['vol_ratio']>=1.5),('首笔',first>=1.5),
                         ('真量可比',true is not None),('真量',true is not None and true>=1.5),
                         ('三方可比昨量',true is not None and v['vol_ratio']>=1.5),
                         ('三方可比首笔',true is not None and first>=1.5)]:
            if passed: groups[k].append((d,i,j))
    summary['auction'] = {k:dict(n=len(rows), days=len({d for d,_,_ in rows}),
        **{'T'+str(n):performance([(d,y) for d,i,j in rows if np.isfinite(y:=future(panel.values,i,1,n)[j])])
           for n in (1,3,5)}) for k,rows in groups.items()}
    summary['auction']['verified_codes'] = len(real)
    write_json(out/'checks.json',summary)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--base',default='main-r2-20261215')
    ap.add_argument('--out',type=type(STUDIES),default=STUDIES/'checks-20261216')
    args=ap.parse_args()
    args.out.mkdir(exist_ok=True,parents=True)
    with sqlite3.connect(f"file:{STUDIES}/{args.base}.sqlite3?mode=ro",uri=True) as db:
        check(db,Panel.snapshot(db),args.out)
