"""收盘后确认的量价攻击波。原始一分钟 OHLCV 只在同一交易日内使用。"""
from dataclasses import dataclass
import math

import numpy as np

from .signal import _clock, concat_window


@dataclass(frozen=True)
class WaveRules:
    minutes: int = 3
    pre_minutes: int = 20
    pre_minimum: int = 5
    candidate_pct: float = 1.5
    confirm_minutes: int = 5
    gain_min: float = 2.5
    volume_min: float = 1.8
    up_share_min: float = .65
    inner_max: float = .55
    end_max: float = .35
    after_max: float = .65
    spacing: int = 6
    gain_full: float = 6.
    volume_full: float = 5.
    count_full: int = 3
    wave_weights: tuple = (30,20,15,10,10,15)
    quality_weight: float = .8


def bounds(cfg):
    """候选提取只做一次，其余门槛在同一组窗口上逐一比较。"""
    return cfg.minutes,cfg.pre_minutes,cfg.pre_minimum,cfg.candidate_pct,cfg.confirm_minutes


def candidates(bar, cfg=WaveRules()):
    prices,volume,high,low=concat_window({'d':bar},['d'])
    if prices is None:
        return None
    c,v,h,l=np.asarray([prices,volume,high,low],float)
    if not all(np.isfinite(x).all() for x in (c,v,h,l)) or np.any(v<0) or np.any((h<c)|(l>c)):
        return None
    width,lookback,minimum,floor,wait=bounds(cfg)
    if min(width,minimum,wait)<1 or minimum>lookback:
        raise ValueError('攻击波窗口长度不合法')
    changes=100*(c[width:]/c[:-width]-1)
    times=bar['times']
    possible=np.flatnonzero(changes>=floor-1e-9)
    if not len(possible):
        return []
    clock=np.array([_clock(t) for t in times])
    output=[]
    for i in possible.tolist():
        end=i+width
        check=end+wait
        if check>=len(c) or clock[check]-clock[i]!=width+wait:
            continue
        # 量能基准允许午前实盘量进入下午均量，价格与确认不能跨午休。
        pre=v[max(0,i-lookback+1):i+1]
        if len(pre)<minimum or pre.mean()<=0:
            continue
        window=slice(i+1,end+1)
        shares=v[window]
        base,peak=c[i],max(h[window])
        amount=shares.sum()
        if amount<=0 or peak<=base:
            continue
        # 同一分钟内高低先后未知。只计算前一分钟及更早的高点到后续分钟的低点。
        drop=max([0.,*(max(h[i+1:j])-l[j] for j in range(i+2,end+1))])
        after_low=min(l[end+1:check+1])
        up=shares[np.diff(c[i:end+1])>0].sum()
        height=peak-base
        output.append(dict(start=times[i],end=times[end],check=times[check],at=end,
                    gain=float(changes[i]),peak=float(peak),base=float(base),close=float(c[end]),
                    amount=float(amount),pre=float(pre.mean()),pre_n=len(pre),ratio=float(shares.mean()/pre.mean()),
                    up=float(up/amount),inner=float(drop/height),giveback=float((peak-c[end])/height),
                    after=float(max(0.,peak-after_low)/height),after_low=float(after_low),
                    clock=int(clock[end]),session=int(clock[end]>=780),
                    held=float((c[-1]-base)/height)))
    return output


def reasons(w,cfg):
    failures=[]
    for key,limit,label in [('gain',cfg.gain_min,'涨幅不足'),('ratio',cfg.volume_min,'整段量能不足'),
                            ('up',cfg.up_share_min,'上涨分钟量占比低')]:
        if w[key]+1e-9<limit:
            failures.append(label)
    for key,limit,label in [('inner',cfg.inner_max,'波内回撤过深'),('giveback',cfg.end_max,'尾端回吐过多'),
                            ('after',cfg.after_max,'确认期回吐过多')]:
        if limit is not None and w[key]>limit+1e-9:
            failures.append(label)
    return failures


def quality(w,cfg):
    parts=[w['gain']/cfg.gain_full,w['ratio']/cfg.volume_full,w['up'],
           1-w['inner'],1-w['giveback'],1-w['after']]
    return math.fsum(weight*min(1,max(0,part)) for weight,part in zip(cfg.wave_weights,parts,strict=True))


def evaluate(raw,cfg=WaveRules()):
    if raw is None:
        return None
    # 先对相邻滑窗去重，再做质量闸门。不能用同一拉升较早的窗口绕过峰后回撤检查。
    picked=[]
    for w in sorted(raw,key=lambda t:(-t['gain'],-t['ratio'],t['end'])):
        if any(abs(w['clock']-other['clock'])<max(cfg.spacing,cfg.minutes) for other in picked):
            continue
        picked.append(w)
    waves=[]
    valid=[]
    for w in sorted(picked,key=lambda t:t['end']):
        why=reasons(w,cfg)
        record={k:round(v,6) if isinstance(v,float) else v for k,v in w.items() if k not in ('at','clock','session')}
        waves.append(dict(record,score=round(quality(w,cfg),3),rejected=why))
        if not why:
            valid.append(w)
    pairs=[]
    for j,b in enumerate(valid):
        for a in valid[:j]:
            if a['session']==b['session'] and b['at']-a['at']==b['clock']-a['clock']:
                pairs.append([b['clock']-a['clock'],min(a['gain'],b['gain']),a['end'],b['end']])
    avg=sum(quality(w,cfg) for w in valid)/max(1,len(valid))
    force=cfg.quality_weight*avg+(1-cfg.quality_weight)*100*min(1,len(valid)/cfg.count_full)
    return dict(cnt=len(valid),force=round(force,3),waves=waves,pairs=pairs,
                retention=round(valid[-1]['held'],4) if valid else 0.,
                last_clock=valid[-1]['end'] if valid else '',
                max_zf=round(max((w['gain'] for w in valid),default=0.),4),
                pullback=round(max((100*w['after'] for w in valid),default=0.),3))

