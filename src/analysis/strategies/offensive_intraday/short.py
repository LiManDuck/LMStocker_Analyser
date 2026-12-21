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
from . import wave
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
    pair_minutes: int = 30
    pair_gain: float = 2.5
    force_floor: float = 60.
    min_attacks: int = 2
    seal_days: int = 0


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
# 连续性对照按同一交易时段内两个独立三分钟脉冲的较弱涨幅衡量。
for tag, note, options in (
    ('T10','当日连续进攻，两次三分钟脉冲各至少 2.5%，间隔不超过 30 分钟，日强度 ≥60',{}),
    ('T10a','放松双脉冲涨幅至 1.5%',dict(pair_gain=1.5)),
    ('T10b','双脉冲涨幅提高至 3%',dict(pair_gain=3.)),
    ('T10c','两次进攻间隔不超过 15 分钟',dict(pair_minutes=15)),
    ('T10d','两次进攻间隔不超过 60 分钟',dict(pair_minutes=60)),
    ('T10e','不设日强度下限',dict(force_floor=0.)),
    ('T10f','日强度至少 75',dict(force_floor=75.)),
    ('T10g','当日最少三次独立脉冲',dict(min_attacks=3)),
    ('T10h','限制换手不高于 8%',dict(turn_max=8.)),
):
    TESTS[tag] = (note, dict(pattern='日内连续', turnover_score=True, **options))

for tag,n in [('T11',2),('T11a',3),('T11b',4)]:
    TESTS[tag]=(f'近三日按日强度均值排，至少一天满足双脉冲，全窗至少 {n} 次，允许当日横盘',
                dict(pattern='三日累计',min_attacks=n))

for base,suffixes in [('T10','ij'),('T11','cd')]:
    for days,suffix in zip((5,10),suffixes):
        TESTS[base+suffix]=(f'{base} 加信号日前 {days} 个市场交易日内至少一次收盘涨停',
                            dict(TESTS[base][1],seal_days=days))

CONFIGS = {k:ShortConfig(**p) for k,(_,p) in TESTS.items()}
DAY = OffensiveIntradayConfig(strict_clock=True)


@dataclass(frozen=True)
class WaveConfig(ShortConfig):
    pattern: str = '日内连续'
    rules: wave.WaveRules = wave.WaveRules()
    force_floor: float = 50.
    turnover_score: bool = True
    day_weight: float = .9
    turn_scale: float = 12.


for root,pattern in [('W1','日内连续'),('W3','三日累计')]:
    for suffix,note,changes in [
        ('','三分钟整段放量，上涨分钟量占比、波内回撤与随后五分钟回吐共同确认',{}),
        ('a','整段放量降至 1.25 倍',dict(volume_min=1.25)),
        ('b','整段放量升至 2.5 倍',dict(volume_min=2.5)),
        ('c','确认期回吐上限收紧到 45%',dict(after_max=.45)),
        ('d','确认期回吐上限放宽到 85%',dict(after_max=.85)),
        ('e','不限制波内回撤',dict(inner_max=None)),
        ('f','不限制上涨分钟量占比',dict(up_share_min=0.)),
        ('g','仅要求 3 分钟间隔',dict(spacing=3)),
        ('h','只取消峰后回吐硬过滤',dict(after_max=None)),
        ('i','不设整段放量下限',dict(volume_min=0.)),
        ('j','波内回撤上限 35%',dict(inner_max=.35)),
        ('k','整段涨幅升至 3%',dict(gain_min=3.)),
        ('l','整段涨幅降至 2%',dict(gain_min=2.)),
        ('m','不限制拉升末端回吐',dict(end_max=None)),
    ]:
        cfg=WaveConfig(pattern=pattern,pair_gain=0.,rules=wave.WaveRules(**changes))
        CONFIGS[root+suffix]=cfg
        TESTS[root+suffix]=(pattern+' · '+note,{})
    for suffix,n in [('p',5),('q',10)]:
        CONFIGS[root+suffix]=WaveConfig(pattern=pattern,pair_gain=0.,seal_days=n)
        TESTS[root+suffix]=(pattern+f' · 信号前 {n} 日内有收盘涨停',{})


def day_force(bar):
    """强度 0–100。脉冲越多、幅度越大、量比越高且回落越小越强。"""
    c,v,hi,lo = concat_window({'d':bar},['d'])
    if c is None or not all(np.isfinite(x).all() for x in (c,v,hi,lo)):
        return None
    times = list(map(_clock,bar['times']))
    w=window_score(c,v,hi,lo,DAY,[i for i in range(1,len(times)) if times[i]-times[i-1]!=1])
    ids=np.flatnonzero(w['flags'])
    if not len(ids):
        return dict(cnt=0,force=0.,retention=0.,last_clock='',max_zf=0.,pullback=0.,pairs=[])
    j=int(ids[-1])
    amplitudes = [100*float(c[i]/c[i-3]-1) for i in ids]
    total=sum(100*(c[i]/c[i-3]-1) for i in ids)
    pairs=[]
    for k,end in enumerate(ids):
        for j0,start in enumerate(ids[:k]):
            # 不跨午休、缺分钟或不连续的竞价时段。
            if times[end]-times[start]==end-start:
                pairs.append([int(end-start),min(amplitudes[j0],amplitudes[k]),bar['times'][start],bar['times'][end]])
    force=min(34,12*len(ids))+min(30,6*total)+min(16,3*w['avg_vol'])+max(0,20-6*w['pullback'])
    return dict(cnt=len(ids),force=round(float(force),3),retention=round(float((c[-1]-c[j-3])/(c[j]-c[j-3])),4),
                last_clock=bar['times'][j],pairs=pairs,max_zf=w['max_zf'],pullback=w['pullback'])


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


def prior_boards(h,i,raw,calendar,market_pos,positions):
    """只数信号之前的交易日，市场日历缺日不向前补。原价档案缺失才用复权昨收估算。"""
    end=market_pos.get(h.dates[i],0)
    dates=calendar[max(0,end-10):end]
    hits=[]
    for j,t in enumerate(reversed(dates),1):
        k=positions.get(t)
        if not k or h.volumes[k]<=0:
            continue
        if t in raw:
            r=raw[t]
            if r[8]!=1 or r[7]!=0 or min(r[3:6])<=0:
                continue
            prev,c,high=r[5],r[3],r[1]
        else:
            if h.dates[k-1]!=(calendar[end-j-1] if end>j else None):
                continue
            prev,c,high=h.closes[k-1],h.closes[k],h.highs[k]
        if not np.isfinite((prev,c,high)).all() or min(prev,c,high)<=0:
            continue
        cap=(int(prev*100+.5000001)*11+5)//10
        if int(c*100+.5000001)==cap==int(high*100+.5000001):
            hits.append((j,t))
    return dict(board_5=sum(j<=5 for j,_ in hits),board_10=len(hits),
                last_board=hits[0][1] if hits else None,board_age=hits[0][0] if hits else None,
                board_exact=bool(hits and hits[0][1] in raw))


def features(code,h,bars,raw,snapshots=(),calendar=None,*,prepared=None):
    if not is_main_board_code(code) or not bars:
        return
    days=h.dates
    positions={d:i for i,d in enumerate(days)}
    if calendar is None:
        calendar=days
    market_pos={d:i for i,d in enumerate(calendar)}
    force={d:f for d,f in prepared.items() if d in positions} if prepared is not None else {d:day_force(b) for d,b in bars.items() if d in positions}
    last=max(raw,default='')
    estimates=live_float(code,[d for d in force if d>last],raw,snapshots) if max(force,default='')>last else {}
    for d,z in force.items():
        i=positions[d]
        if i<22 or z is None:
            continue
        window=days[i-2:i+1]
        a,y,_=[force.get(t) for t in window]
        if not z['cnt'] and (not y or y['cnt']<2) and (not a or a['cnt']<2):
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
        def blocked(t):
            return (raw[t][8]!=1 or raw[t][7]!=0 or raw[t][3]>=raw[t][5]*1.095
                    if t in raw else h.closes[positions[t]]>=h.closes[positions[t]-1]*1.095)
        if blocked(d):
            continue
        eligible_three = a is not None and y is not None and not any(map(blocked,window[:-1]))
        a=a or dict(cnt=0,force=0.)
        y=y or dict(cnt=0,force=0.)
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
        pairs3=[[b['force'],gap,gain] for b in (a,y,z) for gap,gain,*_ in b.get('pairs',[])]
        if prepared is not None and not any(t.get('pairs') for t in (a,y,z)):
            continue
        wave_days={t:force[t]['waves'] for t in window if force.get(t)} if prepared is not None else None
        board=prior_boards(h,i,raw,calendar,market_pos,positions)
        yield i,dict(**board,**({'wave_days':wave_days} if wave_days is not None else {}),complete_three=a.get('force') is not None and all(force.get(t) is not None for t in window),prior_force=a['force'],pairs3=pairs3,eligible_three=eligible_three,pairs=z['pairs'],window_dates=','.join(window),cnt=a['cnt']+y['cnt']+z['cnt'],prev_cnt=y['cnt'],
                     last_cnt=z['cnt'],prior_cnt=a['cnt'],prev_force=y['force'],last_force=z['force'],
                     last_clock=z['last_clock'],retention=z['retention'],pullback=z['pullback'],
                     max_zf=z['max_zf'],flat=bool(flat),float_cap=round(float(cap),4),float_asof=asof,
                     turnover=round(float(turn),5),relative=round(float(turn/avg.mean()),4),
                     warm5=round(warm(5),4),warm15=round(warm(15),4))


def score(v,cfg):
    if cfg.seal_days and not v.get('board_'+str(cfg.seal_days)):
        return None
    y,t=v['prev_cnt'],v['last_cnt']
    if cfg.pattern=='日内连续':
        if t<cfg.min_attacks or v['last_force']<cfg.force_floor or v['float_cap']>cfg.cap or v['turnover']>cfg.turn_max:
            return None
        best=max((gain for gap,gain,*_ in v['pairs'] if gap<=cfg.pair_minutes),default=0.)
        if best<=0 or best+1e-9<cfg.pair_gain:
            return None
        if isinstance(cfg,WaveConfig):
            return round(cfg.day_weight*v['last_force']+(1-cfg.day_weight)*100*max(0,1-v['turnover']/cfg.turn_scale),3)
        weights=pulse_weights(cfg.pattern,True)
        return round(weights['当日']*v['last_force'] + weights['双脉冲']*min(1,best/4)
                     +weights['频率']*min(t/4,1) + weights['留存']*np.clip(v['retention'],0,1)
                     +weights['低换手']*max(0,1-v['turnover']/12),3)
    if not v.get('eligible_three',True):
        return None
    if cfg.pattern=='三日累计':
        if (v['cnt']<cfg.min_attacks or v['float_cap']>cfg.cap or v['turnover']>cfg.turn_max or
            not any(force>=cfg.force_floor and gap<=cfg.pair_minutes and gain+1e-9>=cfg.pair_gain
                    for force,gap,gain in v['pairs3'])):
            return None
        return round((v['prior_force']+v['prev_force']+v['last_force'])/3,3)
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


def explain(values,cfg):
    v=dict(values)
    pairs=v.pop('pairs',[])
    v.pop('eligible_three',None)
    v.pop('pairs3',None)
    if cfg.pattern=='日内连续':
        gap,gain,start,end=max((p for p in pairs if p[0]<=cfg.pair_minutes),key=lambda p:p[1])
        v.update(pair_gap=gap,pair_strength=round(gain,4),pair_start=start,pair_end=end,
                 window_dates=v['window_dates'].split(',')[-1],cnt=v['last_cnt'])
    if 'wave_days' in v:
        v['wave_days']={d:v['wave_days'][d] for d in v['window_dates'].split(',')}
    return v


def inputs(code,h,bars,calendar=None,tag=None):
    if not bars:
        return []
    with archive() as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='daily_float'").fetchone():
            raise ValueError('请先运行 python -m scripts.data.float_history')
        from src.data.float_snapshot import shares_before
        snapshots=shares_before(db,code,max(bars))
        raw=raw_daily(db,code)
    cfg=CONFIGS.get(tag)
    prepared=None
    if isinstance(cfg,WaveConfig):
        prepared={d:wave.evaluate(wave.candidates(b,cfg.rules),cfg.rules) for d,b in bars.items()}
    return features(code,h,bars,raw,snapshots,calendar,prepared=prepared)


def dual_signals(code,h,bars,tag,companion,calendar):
    pos={d:i for i,d in enumerate(calendar)}
    for i,v in inputs(code,h,bars,calendar,tag):
        day=h.dates[i]
        if day not in pos:
            continue
        j=pos[day]
        valid=j>=2 and calendar[j-2:j+1]==h.dates[i-2:i+1]
        today=score(v,CONFIGS[tag])
        rolling=score(v,CONFIGS[companion]) if valid else None
        if today is None and rolling is None:
            continue
        info=explain(v,CONFIGS[tag if today is not None else companion])
        if rolling is not None:
            info.update(window_dates=v['window_dates'],cnt=v['cnt'])
        if 'wave_days' in v and rolling is not None:
            info['wave_days']=v['wave_days']
        info.update(day_score=today,rolling_score=rolling,forces=[v['prior_force'],v['prev_force'],v['last_force']]
                    if valid and v['complete_three'] else [None,None,v['last_force']])
        yield StrategySignal(code,day,i,float(today if today is not None else rolling),info)


def signals(code,h,bars,tag):
    return [StrategySignal(code,h.dates[i],i,float(s),explain(v,CONFIGS[tag])) for i,v in inputs(code,h,bars,tag=tag)
            if (s:=score(v,CONFIGS[tag])) is not None]
