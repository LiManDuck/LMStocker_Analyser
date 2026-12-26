"""放量急拉 V2。分钟线按结束时刻记录，收盘才可确认。"""
from dataclasses import dataclass
import json
import zlib

import numpy as np

from config.stock_universe import is_main_board_code
from src.data.observations import CACHE
from .base import Strategy, StrategyResult, StrategySignal

EXTRA = CACHE/'rapid_minutes_v1'
CLOCK = (*range(570,691), *range(781,901))
TIMES = [f'{m//60:02d}{m%60:02d}' for m in CLOCK]
MINUTES = dict(zip(TIMES,CLOCK))


@dataclass(frozen=True)
class RallyConfig:
    minutes: int = 5
    gain_pct: float = 4.5
    strict_gain: bool = True
    volume_ratio: float = 2.
    base_minutes: int = 20
    min_base: int = 5
    yellow_draw_pct: float = 1.
    weight_gain: float = 35.
    weight_speed: float = 15.
    weight_volume: float = 25.
    weight_yellow: float = 15.
    weight_floor: float = 10.


def extra_day(code, day):
    path=EXTRA/day/(code+'.z')
    if not path.exists():
        return None
    bar=json.loads(zlib.decompress(path.read_bytes()))
    for key in ('open','close','high','low','amount'):
        bar[key]=[x/100 for x in bar[key]]
    bar['times']=TIMES
    bar['source']='extra'
    return bar


def session(bar):
    """同一交易日的原价和累计成交均价。无成交不产生新的价格观测。"""
    if not bar:
        return None
    times=bar.get('times') or []
    if (len(times)<230 or times[0] not in ('0930','0931') or times[-1]!='1500'
            or times!=sorted(set(times)) or any(t not in MINUTES for t in times)):
        return None
    try:
        c,v,a=(np.asarray(bar[k],dtype=float) for k in ('close','volume','amount'))
    except (KeyError,TypeError,ValueError):
        return None
    if any(x.shape!=(len(times),) for x in (c,v,a)) or not np.all(
            np.isfinite(c+v+a) & (c>0) & (v>=0) & (a>=0) & ((v>0)==(a>0))):
        return None
    total=v.cumsum()
    if not total[-1]:
        return None
    # 部分老缓存的成交量是手。先核对成交均价与股价量纲，再统一成股。
    ratio=a.sum()/total[-1]/c[-1]
    if 50<ratio<200:
        v=v*100
        total=total*100
        ratio/=100
    if not .5<ratio<2:
        return None
    avg=np.divide(a.cumsum(),total,out=np.zeros_like(total),where=total>0)
    return c,v,avg


def series(code,history,bars,days):
    """只对指定日期补缺，优先使用当天原始分钟，绝不逐分钟拼接两个来源。"""
    out={}
    positions={day:i for i,day in enumerate(history.dates)}
    for day in days:
        i=positions.get(day)
        if i is None or history.volumes[i]<=0:
            continue
        raw=bars.get(day)
        for source in ('recent','extra'):
            if source=='extra':
                if not (EXTRA/day).is_dir():
                    break
                raw=extra_day(code,day)
            data=session(raw)
            if data is None:
                continue
            shares=data[1].sum()
            # 腾讯日线上报手数。缺分钟只接受总量相符且拉升至收盘全段可核验的记录。
            diff=abs(shares-history.volumes[i]*100)
            if diff>max(100,shares*.01):
                continue
            out[day]=raw
            break
    return out


def detect(bar,cfg=RallyConfig()):
    data=session(bar)
    if data is None:
        return None
    close,vol,yellow=data
    times=bar['times']
    # 起点指首根拉升分钟，基价是它之前一分钟收盘。午休和收盘集合不计入急拉段。
    last_bad=np.flatnonzero((vol>0)&(close<=yellow+1e-10))
    start=max(cfg.min_base+int(times[0]=='0930'),int(last_bad[-1])+1 if last_bad.size else 1)
    n=len(close)
    if start>=n or close[start:].max()<close[start-1:].min()*(1+cfg.gain_pct/100)-1e-9:
        return None
    hit=None
    minutes=np.array([MINUTES[t] for t in times])
    # 14:57 后为收盘集合，15:00 仍须站上均价。午休不算缺口。
    gaps=np.flatnonzero((np.diff(minutes)!=1)&(minutes[1:]<=897)&
                       ~((minutes[:-1]==690)&(minutes[1:]==781)))
    if gaps.size:
        start=max(start,int(gaps[-1])+2)
    if '1457' not in times:
        return None
    for width in range(1,cfg.minutes+1):
        # 比较原始价差的交叉乘积，避免显示舍入让等于 4.5% 的边界入选。
        delta=close[width:]*100-close[:-width]*(100+cfg.gain_pct)
        end_idx=np.flatnonzero(delta>1e-8 if cfg.strict_gain else delta>=-1e-8)+width
        for end in end_idx.tolist():
            base=end-width
            first=base+1
            if first<start or minutes[end]>897 or minutes[end]-minutes[base]!=width:
                continue
            if close[first]<=close[base] or close[end]<=close[end-1] or not np.all(vol[first:end+1]>0):
                continue
            left=max(int(times[0]=='0930'),first-cfg.base_minutes)
            if gaps.size and gaps[-1]>=left:
                continue
            prev=vol[left:first]
            if len(prev)<cfg.min_base or prev.mean()<=0 or yellow[base]<=0:
                continue
            q=vol[first:end+1]
            mult=q.mean()/prev.mean()
            if mult<cfg.volume_ratio or yellow[end]<=yellow[base]:
                continue
            # 至少一根实际上涨分钟同步放量，避免仅凭下跌时的巨量过线。
            rising=np.diff(close[base:end+1])>0
            if q[rising].max()<cfg.volume_ratio*prev.mean():
                continue
            line=yellow[first:]
            draw=100*(1-line/np.maximum.accumulate(line)).max()
            if draw>=cfg.yellow_draw_pct-1e-9:
                continue
            floor=100*(close[first:]/line-1)[vol[first:]>0].min()
            gain=100*(close[end]/close[base]-1)
            lift=100*(yellow[end]/yellow[base]-1)
            score=(cfg.weight_gain*min(1,gain/8)+cfg.weight_speed*min(1,gain/width/2)
                   +cfg.weight_volume*min(1,mult/8)+cfg.weight_yellow*min(1,lift)
                   +cfg.weight_floor*min(1,floor))
            # 同股同日只取最强段。全程不读取下一交易日。
            values=dict(base_time=times[base],attack=times[first],finish=times[end],duration=width,
                        base_price=float(close[base]),attack_price=float(close[first]),day_close=float(close[-1]),
                        finish_price=float(close[end]),
                        gain=round(float(gain),4),ratio=round(float(mult),4),base_n=len(prev),
                        yellow_gain=round(float(lift),5),yellow_draw=round(float(draw),5),
                        floor=round(float(floor),5),yellow_close=round(float(yellow[-1]),5),
                        minute_source=bar.get('source','recent'))
            if hit is None or score>hit[0]:
                hit=float(score),values
    return hit


def signals(code,history,bars,cfg):
    if not is_main_board_code(code) or not bars:
        return []
    by_date={d:i for i,d in enumerate(history.dates)}
    result=[]
    for day,bar in sorted(bars.items()):
        i=by_date.get(day)
        if i is None or history.volumes[i]<=0:
            continue
        hit=detect(bar,cfg)
        if hit:
            score,values=hit
            result.append(StrategySignal(code,day,i,round(score,4),dict(window_dates=day,**values)))
    return result


class VolumeRally(Strategy):
    name='volume_rally'
    display_name='放量急拉'
    description='急拉放量，黄线抬升，拉升后始终在均价之上'
    lookback_days=1

    def __init__(self):
        super().__init__()
        self.config=RallyConfig(**self.params)

    def generate_signals(self,code,history,benchmark_closes=None):
        from src.data.observations import database,minute_series
        with database() as db:
            bars=minute_series(db,code,history.dates[-1])
        return signals(code,history,series(code,history,bars,history.dates),self.config)

    def compute(self,code,history,benchmark_closes=None):
        from ..research_signals import describe
        from src.data.observations import database,minute_series
        with database() as db:
            bars=minute_series(db,code,history.dates[-1],1)
        found=signals(code,history,series(code,history,bars,history.dates[-1:]),self.config)
        if found:
            s=found[-1]
            return StrategyResult(code,s.score,s.values,describe(self.name,s.values))
