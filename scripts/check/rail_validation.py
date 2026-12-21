"""用独立历史池比较火车轨 v3a 与 P2，按市场日历计算 RPS 和入场。"""
import argparse
from collections import defaultdict
from pathlib import Path

import numpy as np

from scripts.study.run_astra_study import performance,historical_return
from src.analysis.astra import Panel
from src.analysis.factor_report import write_json
from src.analysis.front_rank import rerank
from src.analysis.research_signals import VARIANTS,RAIL,events
from src.analysis.strategies.trailroad_strategy.rps import compute_rps_matrix,make_rps_lookup
from src.data.history_fetcher import StockHistory


def check(out):
    panel = Panel.historical()
    dates = panel.dates[:panel.dates.index('2023-08-25')]
    index = {d:i for i,d in enumerate(dates)}
    mapping = {}
    for j,c in enumerate(panel.codes):
        x = panel.values[:len(dates),j]
        rows = np.flatnonzero(np.isin(x[:,5],[3,4]))
        if not len(rows):
            continue
        o,h,l,cl,v = x[rows,:5].T.astype(float)
        mapping[c] = StockHistory(c,cl,v/100,h,l,o,[dates[i] for i in rows])
    lookup = make_rps_lookup(*compute_rps_matrix(mapping))
    active = next(v for v in VARIANTS[RAIL] if v.tag=='v3a')
    picks = defaultdict(list)
    for j,c in enumerate(panel.codes):
        if c not in mapping:
            continue
        h = mapping[c]
        for s in events(RAIL,active,c,h,lookup=lookup):
            day=s.signal_date
            if day<'2017' or index[day]+6>=len(dates):
                continue
            picks['v3a',day].append((-s.score,j))
            alt=rerank(RAIL,'P2',s,h,None)
            if alt is not None:
                picks['P2',day].append((-alt.score,j))
    result = {}
    for tag in ('v3a','P2'):
        for n in (1,3):
            data=[]
            for d in dates:
                for _,j in sorted(picks[tag,d])[:n]:
                    r=historical_return(panel,index[d],j)
                    if r is not None:
                        data.append((d,r))
            result[tag+'-'+str(n)] = dict(total=performance(data),
                    years={str(y):performance([(d,r) for d,r in data if d.startswith(str(y))])
                           for y in range(2017,2024)})
    write_json(out,result)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('output',type=Path)
    check(p.parse_args().output)
