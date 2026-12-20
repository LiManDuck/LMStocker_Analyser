"""底部异动。角度按固定纵横比例定义，独立于图表显示大小。"""
from dataclasses import dataclass
from math import atan, degrees

import numpy as np

from config.stock_universe import is_main_board_code
from .base import Strategy, StrategyResult, StrategySignal
from .offensive_intraday.signal import _clock


@dataclass(frozen=True)
class SurgeConfig:
    volume_days: int = 30
    peak_multiple: float = 2.5
    bottom_days: int = 60
    low_max_pct: float = 25.
    min_angle: float = 80.
    scale_pct: float = .2
    volume_weight: float = 35.
    speed_weight: float = 45.
    bottom_weight: float = 20.


def fastest(bar, scale):
    times=bar['times']
    if len(times)<230 or times[-1]!='1500' or times!=sorted(set(times)) or scale<=0:
        return None
    c=np.asarray(bar['close'],float)
    if len(c)!=len(times) or not np.all(np.isfinite(c)&(c>0)):
        return None
    gaps=np.diff([_clock(t) for t in times])
    gains=np.where(gaps==1,(c[1:]/c[:-1]-1)*100,-np.inf)
    i=int(np.argmax(gains))
    if not np.isfinite(gains[i]):
        return None
    return times[i],times[i+1],float(gains[i]),degrees(atan(gains[i]/scale))


def setup(h,i,cfg):
    if i<max(cfg.volume_days,cfg.bottom_days):
        return None
    volume=max(h.volumes[i-cfg.volume_days:i])
    low=min(h.lows[i-cfg.bottom_days:i])
    if not (volume>0 and low>0 and h.closes[i-1]>0 and h.volumes[i]>0):
        return None
    mult=h.volumes[i]/volume
    distance=(h.closes[i-1]/low-1)*100
    if mult<cfg.peak_multiple or distance>cfg.low_max_pct+1e-9:
        return None
    return float(mult),float(distance)


def signals(code,h,bars,cfg):
    if not is_main_board_code(code) or not bars:
        return []
    positions={d:i for i,d in enumerate(h.dates)}
    results=[]
    for day in sorted(bars):
        i=positions.get(day)
        if i is None or not (candidate:=setup(h,i,cfg)):
            continue
        item=fastest(bars[day],cfg.scale_pct)
        if not item or item[-1]<=cfg.min_angle:
            continue
        start,end,gain,angle=item
        mult,dist=candidate
        score=(cfg.volume_weight*min(1,mult/5)+cfg.speed_weight*min(1,gain/4)
               +cfg.bottom_weight*max(0,min(1,1-dist/40)))
        values=dict(window_dates=day,attack=start,finish=end,angle=round(angle,4),
                    minute_gain=round(gain,4),peak_multiple=round(mult,5),
                    low_distance=round(dist,4),volume_days=cfg.volume_days)
        results.append(StrategySignal(code,day,i,round(score,4),values))
    return results


class BottomSurge(Strategy):
    name='bottom_surge'
    display_name='底部放量异动'
    description='底部创量并出现一分钟陡升'
    lookback_days=61

    def __init__(self):
        super().__init__()
        self.config=SurgeConfig(**self.params)

    def generate_signals(self,code,history,benchmark_closes=None):
        from src.data.observations import database,minute_series
        with database() as db:
            return signals(code,history,minute_series(db,code,history.dates[-1]),self.config)

    def compute(self,code,history,benchmark_closes=None):
        from ..research_signals import describe
        records=self.generate_signals(code,history)
        if records and records[-1].signal_date==history.dates[-1]:
            r=records[-1]
            return StrategyResult(code,r.score,r.values,describe(self.name,r.values))
        return None
