"""主板涨停、历史异动与日线趋势。概念成员只供复盘，不参与历史打分。"""
from collections import defaultdict
from datetime import date
import json
from config.concepts import classify_boards, VERSION, GROUPS

import numpy as np

from config.stock_universe import is_main_board_code
from src.analysis.tiger import limit_flags
from src.data.observations import board_map,database
from .study import pack



def three_years(day):
    d=date.fromisoformat(day)
    try:
        return d.replace(year=d.year-3).isoformat()
    except ValueError:
        return d.replace(year=d.year-3,day=28).isoformat()


def monsters(h,positions,start,day):
    """30 个市场交易日收盘涨幅严格大于 130%，停牌、断档不跨窗。"""
    c=np.asarray(h.closes,dtype=float)
    if len(c)<=30:
        return []
    bad=(np.asarray(h.volumes)<=0)|(c<=0)|~np.isfinite(c)
    missing=np.r_[0,np.cumsum(bad)]
    ix=np.flatnonzero((c[30:]>2.3*c[:-30]+1e-8)&(missing[31:]==missing[:-31]))+30
    return [[h.dates[i],round(float(100*(c[i]/c[i-30]-1)),2),h.dates[i-30]] for i in ix
            if start<=h.dates[i]<=day and h.dates[i] in positions
            and positions[h.dates[i]]-positions.get(h.dates[i-30],-999)==30]


def publish(root,ctx,day,keys):
    dates=[d for d in ctx.bench_dates if d<=day]
    pos={d:i for i,d in enumerate(dates)}
    start=three_years(day)
    calendar=[d for d in dates if d>='2026-01-01']
    limits={d:[] for d in calendar}
    history={}
    info={}
    flows={}
    ready=defaultdict(int)
    with database() as db:
        boards=classify_boards(board_map(db,day))
    for code,h in ctx.history_map.items():
        if not is_main_board_code(code):
            continue
        group=boards.get(code,{})
        tags=group.get('concepts',[])
        info[code]=[ctx.code2name.get(code,''),group.get('industry',''),tags,group.get('as_of'),group.get('topics',[])]
        spans=monsters(h,pos,start,day)
        if spans:
            history[code]=spans
        flags=limit_flags(code,h)
        last=-2
        height=0
        for i,d in enumerate(h.dates):
            if h.volumes[i]<=0 or d not in pos:
                continue
            if d in limits:
                ready[d]+=1
            if i<5 or not flags.sealed[i]:
                continue
            height=height+1 if pos[d]==last+1 else 1
            last=pos[d]
            if d in limits:
                limits[d].append([code,height,int(flags.exact[i])])
    for key in keys:
        path=root/key/'tracking.json'
        if not path.exists():
            continue
        tracking=json.loads(path.read_text())
        events={f['day']:[] for f in tracking.get('frames',[]) if f.get('primary',True)}
        for r in tracking['rows']:
            if r.get('primary',True) and r['day'] in events and r['code'] in info:
                events[r['day']].append([r['code'],r['rank'],r.get('latest'),r.get('day_rank'),r.get('rolling_rank'),r.get('as_of')])
        flows[key]=events
    pack(root/'panorama.bin',dict(day=day,calendar=dates,limits=limits,coverage=ready,flows=flows,
         taxonomy=VERSION,groups=GROUPS,stocks=info,history=history,start=start,first=dates[30] if len(dates)>30 else None,
         membership=max((g['as_of'] for g in boards.values()),default=None)))
    return history
