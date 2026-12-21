"""生成 Astra 研究及早期跨源复核；不写生产配置。"""
import argparse
import hashlib
import json
from collections import defaultdict
from datetime import datetime

import numpy as np

from scripts.study.run_reference_study import from_snapshot
from scripts.study.run_factor_study import STUDIES
from src.analysis.astra import Panel, PARAMETERS, SOURCES, SW_FILE, features, picks, details
from src.analysis.factor_report import PERIODS, COST, write_json, report
from src.analysis.factor_audit import audit
from src.analysis.reliability import wilson


def performance(values):
    a = np.array([v for _,v in values])
    if not len(a):
        return dict(n=0, days=0)
    wins = int((a>0).sum())
    return dict(n=len(a), days=len(set(d for d,_ in values)), win=round(100*wins/len(a),2),
                ci=wilson(wins,len(a)), median=round(float(np.median(a)),3),
                tail=round(float(np.percentile(a,10)),3), mean=round(float(a.mean()),3))


def historical_return(panel,i,j):
    # 下一日开盘必须正常交易且未开在涨停，缺口、停牌、ST、无量不递补。
    block = panel.values[i+1:i+7,j,:]
    if len(block)!=6 or block[0,5]!=3 or not np.isin(block[:,5],[3,4]).all():
        return None
    return float((block[-1,3]/block[0,0]-1)*100-COST)


def run(base,name,early=False):
    root = STUDIES/name
    path = root.with_suffix('.sqlite3')
    if early:
        panel = Panel.historical()
        cross = defaultdict(list)
        missing = defaultdict(int)
    else:
        db = from_snapshot(STUDIES/(base+'.sqlite3'), path)
        panel = Panel.snapshot(db)
    index = defaultdict(list)
    for i,f in features(panel):
        d = panel.dates[i]
        if early and d < '2017':
            continue
        if early and d >= PERIODS['early'][1]:
            break
        if i+6 < len(panel.dates):
            for period,(lo,hi) in PERIODS.items():
                if period=='all' or not lo<=d or panel.dates[i+6]>=hi:
                    continue
                for k,flag in enumerate([True,*f['index']]):
                    if flag:
                        ret = 100*(panel.market[i+6,3]/panel.market[i+1,0]-1)
                        index[period,'A'+str(k)].append((d,ret))
        records = []
        for key,tag,rank,j,score in picks(f):
            if early:
                if rank>3 or panel.dates[i+6]>=PERIODS['early'][1]:
                    continue
                ret = historical_return(panel,i,j)
                if ret is None:
                    missing[key,tag]+=1
                    continue
                cross[key,tag,'three'].append((d,ret))
                if rank==1:
                    cross[key,tag,'first'].append((d,ret))
            else:
                vals = details(f,j,panel.groups[i,j])
                records.append((key,tag,d,panel.codes[j],score,json.dumps(vals,ensure_ascii=False,allow_nan=False)))
        if not early:
            db.executemany('INSERT INTO signals VALUES (?,?,?,?,?,?)', records)
    write_json(root/('early_index.json' if early else 'index_timing.json'),
               {p+'-'+k:performance(v) for (p,k),v in index.items()})
    if early:
        write_json(root/'cross.json',{key+'-'+tag:{
            **{group:performance(cross[key,tag,group]) for group in ['first','three']},
            'missing':missing[key,tag]} for key in SOURCES for tag in ('A1','A2','A3','A4')})
        return
    specs = {k:[dict(tag='A'+str(n),note=note,style='astra',cooldown=0,
                     config={'每日留存':10,'最小窗口':60,'回归窗口':18,'标准化':120, **PARAMETERS[k]['A'+str(n)]})
                for n,note in enumerate(v[1:],1)] for k,v in SOURCES.items()}
    db.executemany("INSERT OR REPLACE INTO meta VALUES (?,?)",[
        (k,json.dumps(v)) for k,v in dict(versions=specs,rank_first=True,
            created=datetime.now().isoformat(),industry_sha=hashlib.sha256(SW_FILE.read_bytes()).hexdigest()).items()])
    db.commit()
    db.close()
    report(path,root)
    audit(path,root,root)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--base',default='main-r2-20261215')
    ap.add_argument('--run',required=True)
    ap.add_argument('--early',action='store_true')
    args = ap.parse_args()
    run(args.base,args.run,args.early)
