"""短线小流通盘脉冲。只读信号日及之前的信息，次三日标签由独立研究脚本构造。"""
import json
from dataclasses import dataclass
from datetime import date
from functools import lru_cache

import numpy as np

from config.stock_universe import is_main_board_code
from src.data.minute_archive import CACHE, archive, raw_daily
from ..base import StrategySignal
from ...factor_spec import pulse_weights
from .config import OffensiveIntradayConfig
from .formula import window_score
from .signal import concat_window, _clock


@dataclass(frozen=True)
class ShortConfig:
    pattern: str = '加速'
    cap: float = 80.
    warm_days: int = 0
    min_warm: float = 1.25
    turn_max: float = 100.
    relative_max: float = 100.
    retain: float = 0.
    turnover_score: bool = False


# 每次只对一个明确的对照增减条件。弱信号、横盘与高换手只作对照。
TESTS = {
    'S0': ('今天仅一次、昨天没有，孤立弱脉冲',dict(pattern='孤立')),
    'S1': ('今天至少两次、昨天至少一次',dict(pattern='连续')),
    'S2': ('连续两天，今天至少两次且强度高于昨天',{}),
    'S3': ('S2 加观察窗前 5 日均量抬高至少 25%',dict(warm_days=5)),
    'S4': ('S2 加观察窗前 15 日均量抬高至少 25%',dict(warm_days=15)),
    'S5': ('S0 的弱脉冲，加前置 5 日均量抬高至少 25%',dict(pattern='孤立',warm_days=5)),
    'S6': ('昨天至少两次，今天无脉冲、横盘缩量',dict(pattern='横盘')),
    'S7': ('S6 加前置 15 日均量抬高至少 25%',dict(pattern='横盘',warm_days=15)),
    'S8': ('S2 缩至 50 亿流通市值',dict(cap=50.)),
    'T1': ('S2 日换手不超过 5%',dict(turn_max=5.)),
    'T2': ('S2 日换手不超过 8%，且不超过过去 20 日均值的两倍',dict(turn_max=8.,relative_max=2.)),
    'T3': ('T2 再要求收盘保留末次拉升一半，低换手优先',dict(turn_max=8.,relative_max=2.,retain=.5,turnover_score=True)),
    'T4': ('S2 日换手超过 8%，高换手对照',dict(pattern='高换手')),
    'T5': ('S1 换手不超过 5%，低换手排序，不硬性要求加速',dict(pattern='连续',turn_max=5.,turnover_score=True)),
    'T6': ('S6 横盘日换手不超过 5%，低换手优先',dict(pattern='横盘',turn_max=5.,turnover_score=True)),
    'T8': ('S2 日换手不超过 8%，与超过 8% 的 T4 互补',dict(turn_max=8.)),
    'T9': ('S2 不砍样本，按换手温和程度加分',dict(turnover_score=True)),
    'T7': ('S2 换手不超过 8%，收盘保留一半，低换手优先',dict(turn_max=8.,retain=.5,turnover_score=True)),
}
CONFIGS = {k:ShortConfig(**p) for k,(_,p) in TESTS.items()}
DAY = OffensiveIntradayConfig(strict_clock=True)


def day_force(bar):
    """强度 0–100。脉冲越多、幅度越大、量比越高且回落越小越强。"""
    c,v,hi,lo = concat_window({'d':bar},['d'])
    if c is None or not all(np.isfinite(x).all() for x in (c,v,hi,lo)):
        return None
    times = list(map(_clock,bar['times']))
    w=window_score(c,v,hi,lo,DAY,[i for i in range(1,len(times)) if times[i]-times[i-1]!=1])
    ids=np.flatnonzero(w['flags'])
    if not len(ids):
        return dict(cnt=0,force=0.,retention=0.,last_clock='',max_zf=0.,pullback=0.)
    j=int(ids[-1])
    total=sum(100*(c[i]/c[i-3]-1) for i in ids)
    force=min(34,12*len(ids))+min(30,6*total)+min(16,3*w['avg_vol'])+max(0,20-6*w['pullback'])
    return dict(cnt=len(ids),force=round(float(force),3),retention=round(float((c[-1]-c[j-3])/(c[j]-c[j-3])),4),
                last_clock=bar['times'][j],max_zf=w['max_zf'],pullback=w['pullback'])


@lru_cache(maxsize=1)
def master_shares(mtime):
    data=json.loads((CACHE/'stock_master.json').read_text())
    return data['updated_at'][:10],{r['code']:r.get('float_shares') for r in data['records']}


def live_float(code,dates,raw,snapshots=()):
    """仅用已公布的流通数量。冻结主表与原始日线均晚于信号时禁用。"""
    choices=list(snapshots)
    master=CACHE/'stock_master.json'
    if master.exists():
        d,shares=master_shares(master.stat().st_mtime_ns)
        if shares.get(code):
            choices.append((d,float(shares[code])))
    for d,r in reversed(raw.items()):
        if r[8]==1 and r[6]>0 and r[4]>0:
            choices.append((d,r[4]*100/r[6]))
            break
    return {d:max(((t,n) for t,n in choices if t<=d and
                   (date.fromisoformat(d)-date.fromisoformat(t)).days<=90),key=lambda x:x[0],default=None) for d in dates}


def features(code,h,bars,raw,snapshots=()):
    if not is_main_board_code(code) or len(bars)<3:
        return
    days=h.dates
    positions={d:i for i,d in enumerate(days)}
    force={d:day_force(b) for d,b in bars.items() if d in positions}
    last=max(raw,default='')
    estimates=live_float(code,[d for d in force if d>last],raw,snapshots) if max(force,default='')>last else {}
    for d,z in force.items():
        i=positions[d]
        if i<22 or z is None:
            continue
        window=days[i-2:i+1]
        a,y,_=[force.get(t) for t in window]
        if a is None or y is None or (not z['cnt'] and y['cnt']<2):
            continue
        if d<=last:
            r=raw.get(d)
            if r is None or r[7]!=0 or r[8]!=1 or not (r[6]>0 and r[4]>0 and r[3]>0):
                continue
            shares=r[4]*100/r[6]
            cap,turn,asof=r[3]*shares/1e8,r[6],d
        else:
            if not estimates.get(d):
                continue
            asof,shares=estimates[d]
            cap,turn=h.closes[i]*shares/1e8,h.volumes[i]*10000/shares
        if not (0<cap<=80 and 0<turn<=100):
            continue
        # 已经封板的窗口不算潜伏。历史按原价，近期用收盘涨幅近似。
        if any((raw[t][8]!=1 or raw[t][7]!=0 or raw[t][3]>=raw[t][5]*1.095)
               if t in raw else h.closes[positions[t]]>=h.closes[positions[t]-1]*1.095 for t in window):
            continue
        vols=h.volumes
        back=days[i-20:i]
        avg=np.array([raw[t][6] if t in raw else vols[positions[t]]*10000/shares for t in back])
        if not np.all(np.isfinite(avg)) or min(avg)<=0:
            continue
        def warm(n):
            end=i-2
            if end<n+20:
                return 0.
            base=np.mean(vols[end-n-20:end-n])
            return float(np.mean(vols[end-n:end])/base) if base>0 else 0.
        gain=(h.closes[i]/h.closes[i-1]-1)*100
        amplitude=(h.highs[i]-h.lows[i])/h.closes[i-1]*100
        flat=abs(gain)<=1.5 and amplitude<=4 and vols[i]<=vols[i-1]*.85
        yield i,dict(window_dates=','.join(window),cnt=a['cnt']+y['cnt']+z['cnt'],prev_cnt=y['cnt'],
                     last_cnt=z['cnt'],prior_cnt=a['cnt'],prev_force=y['force'],last_force=z['force'],
                     last_clock=z['last_clock'],retention=z['retention'],pullback=z['pullback'],
                     max_zf=z['max_zf'],flat=bool(flat),float_cap=round(float(cap),4),float_asof=asof,
                     turnover=round(float(turn),5),relative=round(float(turn/avg.mean()),4),
                     warm5=round(warm(5),4),warm15=round(warm(15),4))


def score(v,cfg):
    y,t=v['prev_cnt'],v['last_cnt']
    if cfg.pattern=='孤立':
        if t!=1 or y:
            return None
    elif cfg.pattern=='横盘':
        if t or y<2 or not v['flat']:
            return None
    else:
        if y<1 or t<2 or (cfg.pattern!='连续' and v['last_force']<=v['prev_force']):
            return None
        if cfg.pattern=='高换手' and v['turnover']<=8:
            return None
    if (v['float_cap']>cfg.cap or v['turnover']>cfg.turn_max or v['relative']>cfg.relative_max
            or (cfg.retain and v['retention']<cfg.retain)
            or (cfg.warm_days and v['warm'+str(cfg.warm_days)]<cfg.min_warm)):
        return None
    a,b=v['last_force'],v['prev_force']
    momentum=min(1,max(0,(a-b)/30))
    weights=pulse_weights(cfg.pattern,cfg.turnover_score)
    points=weights['前日']*b
    if cfg.pattern!='横盘':
        points+=weights['当日']*a
        points+=weights['加速']*momentum
    points+=weights['前置量']*min(1,v['warm5']/1.5)
    if weights['低换手'] is not None:
        points=weights['基础比例']*points+weights['低换手']*max(0,1-v['turnover']/8)
    return round(points,3)


def signals(code,h,bars,tag):
    if not bars:
        return []
    with archive() as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='daily_float'").fetchone():
            raise ValueError('请先运行 python -m scripts.float_history')
        from src.data.float_snapshot import shares_before
        snapshots=shares_before(db,code,max(bars))
        raw=raw_daily(db,code)
    return [StrategySignal(code,h.dates[i],i,s,v) for i,v in features(code,h,bars,raw,snapshots)
            if (s:=score(v,CONFIGS[tag])) is not None]
