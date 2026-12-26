"""只导出信号窗口的分钟量价与事件，不复制整库 OHLCV。按代码末两位分片。"""
import argparse
from collections import defaultdict
from dataclasses import replace
import gzip
import json
from pathlib import Path
import sqlite3

import numpy as np

from front.study import pack
from src.analysis.research_signals import PULSE, REBOUND, SURGE, RALLY
from src.analysis.strategies.offensive_intraday import wave
from src.analysis.strategies.offensive_intraday.config import OffensiveIntradayConfig
from src.analysis.strategies.offensive_intraday.formula import rolling_mean, window_score
from src.analysis.strategies.offensive_intraday.signal import _clock
from src.data.minute_archive import STOCK,FUND,archive,historical_minutes
from src.data.observations import CACHE,database,minute_series


def pulse_path(bar):
    times=bar['times']
    close=np.asarray(bar['close'],float)
    volume=np.asarray(bar['volume'],float)
    base=OffensiveIntradayConfig()
    profiles={'v3':base,'strict':replace(base,strict_clock=True),
              'v4a':replace(base,pulse_min_pct=1.2),'v4b':replace(base,pulse_vol_mult=3.)}
    gaps=[i for i in range(1,len(times)) if _clock(times[i])-_clock(times[i-1])!=1]
    lunch=[i for i in gaps if times[i-1]<'1200'<=times[i]]
    marks={}
    for name,cfg in profiles.items():
        borders=gaps if cfg.strict_clock else lunch
        result=window_score(close,volume,bar['high'],bar['low'],cfg,borders)
        events=[]
        for i in np.flatnonzero(result['flags']).tolist():
            start=max([0,*[b for b in borders if b<=i]])
            avg=rolling_mean(volume[start:i+1],20)[-1]
            events.append([times[i],round(100*(float(close[i]/close[i-3])-1),2),
                           round(float(volume[i]/avg),2) if avg>0 else 0])
        marks[name]=events
    review=wave.evaluate(wave.candidates(bar))
    return dict(times=times,pct=np.round((close/close[0]-1)*100,3).tolist(),marks=marks,
                close=close.tolist(),volume=volume.tolist(),waves=review['waves'] if review else None)


def rebound_path(bar,index,values):
    """以跌段起点归零，前后各保留约八分钟，严格按共同的时间戳。"""
    start=values['fall_start']
    end=values['finish']
    clock=index['times']
    stock=dict(zip(bar['times'],bar['close']))
    ref=dict(zip(clock,index['close']))
    if start not in ref or start not in stock or end not in ref:
        return None
    times=clock[max(0,clock.index(start)-8):clock.index(end)+9]
    def prices(series):
        return [round(float(series[t]/series[start]-1)*100,3) if t in series else None for t in times]
    return dict(times=times,pct=prices(stock),index=prices(ref))


def export(directory,requested,history):
    source='sample' if history else 'recent'
    root=directory/'minute_paths'/source
    buckets=defaultdict(dict)
    with (archive() if history else database()) as db:
        index=historical_minutes(db,FUND,'510300') if history else minute_series(db,'sh000300')
        for c,events in sorted(requested.items()):
            dest=buckets[c[-2:]]
            days=historical_minutes(db,STOCK,c) if history else minute_series(db,c)
            for key,day,v in events:
                if key == RALLY:
                    from src.analysis.strategies.volume_rally import extra_day, session
                    bar=extra_day(c,day) if v.get('minute_source')=='extra' else days.get(day)
                    data=session(bar)
                    if data is not None:
                        close,vol,avg=data
                        dest[c+'@'+day+'@rally']=dict(times=bar['times'],close=close.tolist(),
                            volume=vol.tolist(),yellow=np.where(avg>0,avg,None).tolist())
                elif key in (PULSE,SURGE):
                    for t in v['window_dates'].split(','):
                        token=c+'@'+t
                        if t in days and token not in dest:
                            dest[token]=pulse_path(days[t])
                elif day in days and day in index:
                    token=c+'@'+day+'@'+v['trough']+'@'+v['attack']
                    dest[token]=rebound_path(days[day],index[day],v)
    for suffix,entries in buckets.items():
        path=root/(suffix+'.bin')
        if path.exists():
            entries={**json.loads(gzip.decompress(path.read_bytes())),**entries}
        pack(path,entries)
    return sum(map(len,buckets.values()))


def live(directory,selections,include_archives=False):
    requested=defaultdict(list)
    for key in (PULSE,REBOUND,SURGE,RALLY):
        if key not in selections:
            continue
        if key==PULSE:
            requested['002561'].append((key,'2026-12-14',dict(window_dates='2026-12-14')))
        snapshots=list(selections[key].items())
        if include_archives:
            for path in (directory/key/'history').glob('????-??-??.json'):
                snapshots.append((path.stem,json.loads(path.read_text())))
        for day,sel in snapshots:
            for s in sel.get('stocks',[]):
                values=s.get('values') or {}
                required=['window_dates'] if key in (PULSE,SURGE,RALLY) else ['fall_start','trough','attack','finish']
                if all(values.get(f) for f in required):
                    requested[s['code']].append((key,day,values))
    if requested:
        export(directory,requested,False)


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--out',type=Path,default=Path('../LMStocker_front'))
    ap.add_argument('--runs',nargs='+',required=True)
    ap.add_argument('--history',action='store_true',help='历史分钟库，默认读取近期 bars')
    args=ap.parse_args()
    groups=defaultdict(list)
    for run in args.runs:
        with sqlite3.connect(f'file:{CACHE}/studies/{run}.sqlite3?mode=ro',uri=True) as db:
            for k,c,d,v in db.execute('SELECT strategy,code,day,details FROM signals'):
                if k in (PULSE,REBOUND,SURGE,RALLY):
                    groups[c].append((k,d,json.loads(v)))
    print('图表事件',export(args.out/'data',groups,args.history))
