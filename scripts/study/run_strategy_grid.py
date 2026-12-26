"""主策略单参数实验。日线独立冻结，分钟与弱转强复用相同价格，逐个参数重新筛选。"""
import argparse
from dataclasses import replace, asdict
from pathlib import Path
import json
import sqlite3
import zlib
import numpy as np

from scripts.study.run_factor_study import snapshot, STUDIES
from scripts.study.run_reference_study import from_snapshot
from src.analysis.research_signals import (VARIANTS, PROB, BOTTOM, REGIME, RAIL, WEAK, REBOUND, SURGE, RALLY, events)
from src.analysis.factor_report import report
from src.data.history_fetcher import StockHistory
from src.data.observations import auctions, database, minute_series

GRID = {
    RALLY: ('V1',[('volume_ratio','放量倍数',[2.5,3.])]),
    SURGE: ('M1',[('peak_multiple','最大量倍数',[1.5,2.,3.]),('min_angle','分钟角度',[75.,82.,85.]),('low_max_pct','底部距离',[15.,40.])]),
    PROB: ('R2a', [('threshold','三态调和下限',[46.,52.,55.]), ('floor','单项下限',[30.,45.])]),
    BOTTOM: ('v3a', [('vol_mult','首板量倍数',[2.,2.5,4.]),('bottom_pos_max','底部位置上限',[.4,.8])]),
    RAIL: ('v3a', [('max_drawdown_20d','回撤上限',[.1,.2,.25]),('rps_sum_min','双 RPS 下限',[180.,190.])]),
    REGIME: ('R2b',[('signal_threshold','多状态强度下限',[5.,10.,15.]),('dedup_days','信号去重天数',[10,30])]),
    WEAK: ('R2a',[('open_up_pct','高开下限 %',[.5,1.5,2.]),('win2_min','十日涨停次数下限',[1,3])]),
    REBOUND: ('B2',[('rise','止跌后涨幅下限 %',[.6,1.2,1.5]),('max_loss','同步下跌上限 %',[.15,.5])])
}


def variations(key, grid=GRID):
    tag, fields=grid[key]
    base=next(v for v in VARIANTS[key] if v.tag==tag)
    group=[base]
    for name,label,values in fields:
        for x in values:
            assert getattr(base.config(key),name)!=x
            group.append(replace(base,tag='D'+str(len(group)),note=f'{tag} 仅改{label}为 {x}',
                                 params={**base.params,name:x}))
    if key==WEAK:
        a=next(v for v in VARIANTS[key] if v.tag=='auction')
        group.extend([a]+[replace(a,tag=f'Q{i}',note=f'首笔量代理倍数 ≥ {x}',params={**a.params,'vol_ratio':x})
                          for i,x in enumerate([1.,2.,2.5],1)])
        for i,x in enumerate([.5,1.5,2.],4):
            group.append(replace(a,tag=f'Q{i}',note=f'首笔量代理，仅改高开下限为 {x}%',
                                 params={**a.params,'open_up_pct':x}))
    return group


def rally_gain_grid():
    versions={v.tag:v for v in VARIANTS[RALLY]}
    base=versions['V2']
    return [base, *[replace(base,tag=f'G{i}',note=f'V2 仅改急拉涨幅为严格大于 {x:g}%',
                            params={**base.params,'gain_pct':x}) for i,x in enumerate((4.,5.),1)], versions['V1']]


def conditional_grid():
    grid = {PROB: ('C1', [
        ('activity_weight', '活跃评分权重', [.35]),
        ('box60_min', '60 日箱宽下限 %', [0., 25., 40.]),
        ('box120_min', '120 日箱宽下限 %', [0., 50.]),
        ('median_range_min', '20 日振幅中位数下限 %', [0., 2.5, 4.]),
        ('rally_days_min', '20 日强涨日数下限', [0, 1, 3]),
    ])}
    base = next(v for v in VARIANTS[PROB] if v.tag == 'R2a')
    return [base] + [replace(v, tag=f'C{i}') for i, v in enumerate(variations(PROB, grid), 1)]


def balanced_grid():
    grid = {PROB: ('V1', [
        ('sigma20_max', '20 日波动率上限 %', [3., 4., 5., None]),
        ('box60_min', '60 日箱宽下限 %', [20., 30.]),
        ('box120_min', '120 日箱宽下限 %', [30., 40.]),
        ('median_range_min', '20 日振幅中位数下限 %', [2., 3.]),
        ('rally_days_min', '20 日强涨日数下限', [0, 2]),
    ])}
    control = [v for v in VARIANTS[PROB] if v.tag in ('R2a','C1')]
    return control + [replace(v, tag=f'V{i}', note=v.note.replace('为 None', '为关闭'))
                      for i, v in enumerate(variations(PROB, grid), 1)]


def metadata(db,**meta):
    db.executemany('INSERT OR REPLACE INTO meta VALUES (?,?)',
                   [(k,json.dumps(v,ensure_ascii=False)) for k,v in meta.items()])
    db.commit()


def extra_sets(mode,path,base):
    from src.data.minute_archive import archive,historical_minutes,STOCK,FUND
    from src.analysis.strategies.index_rebound import market_legs
    from config.stock_universe import is_main_board_code
    db=from_snapshot(STUDIES/(base+'.sqlite3'),path)
    opening=mode=='auction'
    historical=mode=='archive'
    keys=[WEAK] if opening else [SURGE,REBOUND]
    groups={k:variations(k) for k in keys}
    versions={k:[dict(tag=v.tag,note=v.note,style=v.style,cooldown=v.cooldown,
                      config=asdict(v.config(k))) for v in vs] for k,vs in groups.items()}
    body,=db.execute("SELECT body FROM prices WHERE code='index'").fetchone()
    cal=json.loads(zlib.decompress(body))[0]
    end=cal[-1]
    if historical:
        end=min(end,'2026-08-06')
    def read(code):
        if historical:
            return historical_minutes(obs,FUND if code=='510300' else STOCK,code,'2023-08-25',end)
        return {d:b for d,b in minute_series(obs,code,end).items() if d>='2026-12-04'}
    coverage={}
    with (archive() if historical else database()) as obs:
        av=auctions(obs) if opening else {}
        if historical:
            sample={c for c, in obs.execute('SELECT symbol FROM instruments WHERE source=?',(STOCK,))}
        index={} if opening else read('510300' if historical else 'sh000300')
        if not opening and not index:
            raise ValueError('缺少同期基准分钟线')
        legs=[t for t in market_legs(index) if t[-2]>=.15 and t[-1]>=.025]
        for i,(c,raw) in enumerate(db.execute('SELECT code,body FROM prices')):
            if not is_main_board_code(c) or historical and c not in sample:
                continue
            bars=None if opening else read(c)
            if bars:
                coverage[c]=sum(len(b['times'])>=230 and b['times'][-1]=='1500' for b in bars.values())
            days,*a=json.loads(zlib.decompress(raw))
            o,hi,lo,cl,vol=map(np.asarray,a)
            h=StockHistory(c,cl,vol,hi,lo,o,days)
            for key,vs in groups.items():
                for v in vs:
                    signals=events(key,v,c,h,minutes=bars,auction=av.get(c,{}),legs=legs)
                    db.executemany('INSERT INTO signals VALUES (?,?,?,?,?,?)',
                        [(key,v.tag,s.signal_date,c,float(s.score),json.dumps(s.values,ensure_ascii=False,
                           default=float,allow_nan=False)) for s in signals if s.signal_date in cal and vol[s.signal_index]>0])
            if not i%100: print(mode,i,len(coverage),flush=True)
    details=dict(auction_same_open=True) if opening else dict(
        minute_source='历史抽样 · 510300 ETF 代理' if historical else '近期 · 沪深300指数',
        minute_dates=[min(index),max(index)],minute=sum(v>0 for v in coverage.values()),minute_days=sum(coverage.values()))
    metadata(db,versions=versions,rank_first=True,**details)
    db.close()


def launch(mode,run,base):
    path=STUDIES/(run+'.sqlite3')
    if path.exists():
        raise FileExistsError('批次已存在，请另取名称')
    if mode in ('rally','rally_gain'):
        path.parent.mkdir(parents=True,exist_ok=True)
        group=rally_gain_grid() if mode=='rally_gain' else variations(RALLY)
        snapshot(path,[RALLY],grid={RALLY:group},signal_days=20)
    elif mode in ('conditional','balanced'):
        snapshot(path, [PROB], grid={PROB: balanced_grid() if mode=='balanced' else conditional_grid()})
        with sqlite3.connect(path) as db:
            metadata(db, rank_first=True)
    elif mode=='daily':
        keys=[PROB,BOTTOM,REGIME,RAIL]
        snapshot(path,keys,grid={k:variations(k) for k in keys})
        with sqlite3.connect(path) as db:
            metadata(db,rank_first=True)
    else:
        extra_sets(mode,path,base)
    report(path,STUDIES/run)


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('mode',choices=['daily','conditional','balanced','auction','minutes','archive','rally','rally_gain'])
    ap.add_argument('--run',required=True)
    ap.add_argument('--base',default='daily-grid-20261221')
    args=ap.parse_args()
    launch(args.mode,args.run,args.base)
