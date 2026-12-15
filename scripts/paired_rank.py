"""按信号日交集比较榜首与前三，避免把交易日筛选误当作同日排序提升。"""
import argparse
from collections import defaultdict
import csv
import json
from pathlib import Path

import numpy as np

from src.analysis.front_rank import BASE, EXPERIMENTS
from src.analysis.factor_report import PERIODS


def by_day(root,v):
    groups = defaultdict(lambda:defaultdict(list))
    for y in v['years']:
        for r in json.loads((root/(v['tag']+'-'+y+'.json')).read_text()):
            if '5' not in r or r['rank']>3:
                continue
            for p in ('train','validation','test'):
                lo,hi = PERIODS[p]
                if lo<=r['day']<hi and r['5'][0]<hi:
                    for top in (1,3):
                        if r['rank']<=top:
                            groups[p,top][r['day']].append((r['code'],float(r['5'][1])))
    return groups


def compare(base,trial):
    days = sorted(base.keys() & trial.keys())
    if not days:
        return dict(days=0)
    def vector(rows):
        returns = [r[1] for r in rows]
        return 100*np.mean(np.array(returns)>0),np.median(returns)
    old = np.array([vector(base[d]) for d in days])
    new = np.array([vector(trial[d]) for d in days])
    return dict(days=len(days),changed=sum({c for c,_ in base[d]}!={c for c,_ in trial[d]} for d in days),
                base_win=round(old[:,0].mean(),3),trial_win=round(new[:,0].mean(),3),
                delta_win=round((new-old)[:,0].mean(),3),
                median_delta=round(np.median((new-old)[:,1]),3))


def paired(root,out):
    with out.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,lineterminator='\n',fieldnames=['key','base','trial','period','top','days','changed','base_win',
                                      'trial_win','delta_win','median_delta'])
        w.writeheader()
        for key,tag in BASE.items():
            info = json.loads((root/key/'summary.json').read_text())
            versions = {v['tag']:v for v in info['versions']}
            ref = by_day(root/key,versions[tag])
            for trial in EXPERIMENTS:
                alt = by_day(root/key,versions[trial])
                for p in ('train','validation','test'):
                    for n in (1,3):
                        w.writerow(dict(key=key,base=tag,trial=trial,period=p,top=n,
                                        **compare(ref[p,n],alt[p,n])))


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('root',type=Path)
    args=ap.parse_args()
    paired(args.root,args.root/'pairs.csv')
