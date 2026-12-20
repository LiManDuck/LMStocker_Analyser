"""按形态与决定时可见的日线重排现行版本，保留现行去重结果。"""
from dataclasses import replace

import numpy as np

from .factor_spec import rank_spec

BASE = {
    'bottom_volume_board':'v3a', 'conditional_strength':'R2a', 'market_regime_strategy':'R2b',
    'offensive_intraday':'v3', 'railroad_strategy':'v3a', 'tiger_capture':'v4',
    'tiger_strategy':'v2', 'weak_to_strong':'R2a',
}
TRAIT = {
    'bottom_volume_board':'适度维持量和整理后涨幅',
    'conditional_strength':'三态最弱概率和最少分态天数',
    'market_regime_strategy':'适中超额与状态多样性',
    'offensive_intraday':'脉冲次数与拉升后回落',
    'railroad_strategy':'MA20 贴合与双周期排名均衡',
    'tiger_capture':'首板支撑与整理缩量',
    'tiger_strategy':'回踩支撑与整理缩量',
    'weak_to_strong':'适中高开和较低板数',
}
EXPERIMENTS = {
    'P1':'保留候选，按形态、波动与涨幅重排',
    'P2':'P1 限制过高波动与短期加速',
    'P3':'P1 加指数趋势确认和缩量偏好',
    'P4':'保留候选，原分六成与 P1 四成混合',
    'P5':'P4 排除放大振幅的弱收盘，加入下行波动',
}


def unit(x):
    return min(1.,max(0.,float(x)))


def shape(key,v,h,i):
    if key.startswith('tiger'):
        a = int(v['a_index'])
        if i-a<=1:
            return 0.
        lift = h.lows[a+1:i].min()/h.opens[a]-1
        dry = np.mean(h.volumes[a+1:i])/max(h.volumes[a],1.)
        return .5*unit((lift+.03)/.09)+.5*unit(1.3-dry)
    if key=='conditional_strength':
        strength = min(v[k] for k in ('attack','follow','resist'))
        days = min(v[k+'_n'] for k in ('attack','follow','resist'))
        return .65*unit((strength-35)/25)+.35*unit(days/25)
    if key=='railroad_strategy':
        return .6*unit(1-abs(v['ma20_gap'])/12)+.4*unit(1-abs(v['rps120']-v['rps250'])/20)
    if key=='weak_to_strong':
        return .6*unit(1-abs(v['open_up_pct']-1.7)/3)+.4*unit((4-v['limit_up_10d'])/3)
    if key=='bottom_volume_board':
        return .5*unit(1-abs(v['sustain_ratio']-1.5)/2)+.5*unit(1-abs(v['gain_since_board'])/12)
    if key=='offensive_intraday':
        return .5*unit(v['cnt']/4)+.5*unit(1-abs(v['pullback'])/6)
    if key=='market_regime_strategy':
        types = sum(v[k]>0 for k in ('n_down','n_sideways','n_up'))
        return .5*unit(1-abs(v['avg_excess_pct']-7)/12)+.5*types/3
    raise KeyError(key)


def rerank(key,tag,signal,h,benchmark):
    i = signal.signal_index-int(key=='weak_to_strong')
    if i<20:
        return signal if tag=='P1' else None
    v = signal.values
    c = h.closes[i-20:i+1]
    sigma = float(100*np.std(c[1:]/c[:-1]-1))
    r5 = float(100*(c[-1]/c[-6]-1))
    r20 = float(100*(c[-1]/c[0]-1))
    ratio = float(h.volumes[i]/max(1.,np.mean(h.volumes[i-20:i])))
    breakout = key.startswith('tiger')
    # 双虎 B 日本来要求放量突破，保留该日形态，将短期拥挤扣除 B 日涨幅。
    recent = r5-(v['b_change'] if breakout else 0)
    quality = shape(key,v,h,i)
    stable = unit(1-(sigma-.8)/4)
    calm = unit(1-abs(recent+1)/12)
    mild = unit(1-abs(r20-4)/25)
    p = rank_spec(key, tag)
    score = p['形态']*quality+p['稳定']*stable+p['短涨幅']*calm+p['二十日涨幅']*mild
    if tag=='P2' and (sigma>p['波动上限百分数'] or recent>p['短涨幅上限百分数'] or r20>p['二十日涨幅上限百分数']):
        return None
    if tag=='P3':
        if benchmark is None or not np.isfinite(benchmark[i+1-p['指数均线']:i+1]).all():
            return None
        if benchmark[i]<np.mean(benchmark[i+1-p['指数均线']:i+1]):
            return None
        vol = v['vol_ratio'] if breakout else ratio
        score = p['P1比例']*score+p['量比分']*unit(1-abs(vol-p['理想量比'])/2)
    if tag in ('P4','P5'):
        raw = signal.score
        if key=='tiger_capture':
            raw = 100*unit((raw-9)/2)
        if key=='tiger_strategy':
            raw = 100*unit(raw/3)
        score = p['原始分']*unit(raw/100)+p['P1比例']*score
        if tag=='P5':
            span = h.highs[i]-h.lows[i]
            ranges = (h.highs[i-20:i]-h.lows[i-20:i])/h.closes[i-20:i]
            if span>0 and span/c[-1]>p['振幅倍数']*np.median(ranges) and (c[-1]-h.lows[i])/span<p['收盘分位']:
                return None
            downside = np.sqrt(np.mean(np.minimum(c[1:]/c[:-1]-1,0)**2))
            score = p['P4比例']*score+p['下行波动分']*unit(1-downside/.035)
    fields = dict(v, 原始分=signal.score, 形态分=round(quality*35,3),
                  波动率=round(sigma,3), 五日涨幅=round(r5,3), 二十日涨幅=round(r20,3))
    return replace(signal,score=round(score,4),values=fields)
