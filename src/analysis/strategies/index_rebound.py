"""沪深 300 加速回落、止跌确认后个股发力。所有时间窗按真实分钟交集对齐。"""
import csv
from dataclasses import dataclass
from functools import lru_cache

import numpy as np

from config.stock_universe import is_main_board_code
from src.data.observations import CACHE, database, minute_series
from ..factor_spec import RAW_SCORE
from .base import Strategy, StrategyResult, StrategySignal


@dataclass(frozen=True)
class ReboundConfig:
    drop: float = .15
    acceleration: float = .025
    max_loss: float = .45
    max_early_gain: float = .50
    drawdown: float = .65
    rise: float = .90
    slope: float = .17
    excess: float = .45
    delay: int = 3
    volume_ratio: float = 1.
    exclude_coal: bool = False


@lru_cache(maxsize=3)
def _classification(path, mtime):
    data = {}
    with path.open(encoding='utf-8-sig') as f:
        for row in csv.DictReader(f):
            d,t,sector = row['start_date'],row['update_time'],row['industry_code']
            if d and t and sector.isdigit() and len(sector)==6:
                data.setdefault(row['symbol'],[]).append((d,t,sector))
    return data


def industry(code,day):
    path=CACHE/'sw_raw.csv'
    if not path.exists():
        return ''
    records=_classification(path,path.stat().st_mtime_ns).get(code,[])
    return max((r for r in records if max(r[:2])<=day),default=('','',''))[2]


def eligible(code, sector, cfg):
    if not is_main_board_code(code) or not sector:
        return False
    if code in ('601857','600028','600938') or sector.startswith(('48','4901','4401','4403','7501','7503','2101')):
        return False
    return not (cfg.exclude_coal and sector.startswith(('74','2102')))


def clock(t):
    return int(t[:2])*60+int(t[2:])


def market_legs(bars):
    """五分钟净跌，最后两分钟斜率比头三分钟更负，随后两根不创新低且止跌。"""
    result=[]
    for day,bar in bars.items():
        times=bar['times']
        if len(times)<230 or times[-1]!='1500' or times!=sorted(set(times)):
            continue
        m=np.asarray(bar['close'],float)
        if len(m)!=len(times) or not np.isfinite(m).all() or min(m)<=0:
            continue
        stamps=np.array(list(map(clock,times)))
        # i 为下跌段末端。只对截至 i+2 的信息判定，不跨午休、缺口和收盘集合竞价。
        i=np.arange(5,len(m)-2)
        drop=(1-m[i]/m[i-5])*100
        accel=(1-m[i]/m[i-2])*50-(1-m[i-2]/m[i-5])*100/3
        mask=((stamps[i+2]-stamps[i-5]==7) & (m[i+1]>=m[i]) & (m[i+2]>=m[i])
              & (m[i]<=m[i-1]) & (m[i]<m[i-2]) & (drop>0) & (accel>0))
        for end,loss,a in zip(i[mask],drop[mask],accel[mask]):
            if min(m[end-5:end])<=m[end]:
                continue
            result.append((day,times,stamps,m,int(end),float(loss),float(a)))
    return result


def index_context(db,until=None):
    return market_legs(minute_series(db,'sh000300',until))


def candidates(code,h,minutes,legs,cfg):
    if not minutes or not legs:
        return []
    positions={d:i for i,d in enumerate(h.dates)}
    best={}
    for d,times,clock_m,m,t,drop,accel in legs:
        if d not in minutes or d not in positions or drop<cfg.drop or accel<cfg.acceleration:
            continue
        sector=industry(code,d)
        if not eligible(code,sector,cfg):
            continue
        bar=minutes[d]
        ts=bar['times']
        if len(ts)<230 or ts[-1]!='1500' or ts!=sorted(set(ts)):
            continue
        lookup={v:j for j,v in enumerate(ts)}
        start=lookup.get(times[t-5])
        if start is None or ts[start:start+8]!=times[t-5:t+3]:
            continue
        p=np.asarray(bar['close'],float)
        lo=np.asarray(bar['low'],float)
        high=np.asarray(bar['high'],float)
        volume=np.asarray(bar['volume'],float)
        if not all(len(x)==len(ts) and np.isfinite(x).all() for x in [p,lo,high,volume]) or min(p)<=0:
            continue
        ref=p[start]
        hold=(p[start+5]/ref-1)*100
        dip=(1-min(lo[start:start+6])/ref)*100
        if hold < -cfg.max_loss or dip>cfg.drawdown:
            continue
        for wait in range(cfg.delay+1):
            # 最早从确认线的收盘价起算，拉升四分钟全部位于确认之后。
            i=t+2+wait
            j=start+7+wait
            if i+4>=len(m) or clock_m[i+4]-clock_m[t]!=i+4-t or times[i+4]>'1457':
                break
            if np.min(m[t+1:i+5])<m[t] or ts[start:j+5]!=times[t-5:i+5]:
                break
            early=(np.max(high[start:j+1])/ref-1)*100
            if early>cfg.max_early_gain or (1-min(lo[start:j+1])/ref)*100>cfg.drawdown:
                break
            y=(p[j:j+5]/p[j]-1)*100
            rise=float(y[-1])
            slope=float(y@np.arange(-2,3)/10)
            excess=rise-(m[i+4]/m[i]-1)*100
            base=np.mean(volume[start:j+1])
            ratio=np.mean(volume[j+1:j+5])/base if base>0 else 0.
            if rise<cfg.rise or slope<cfg.slope or excess<cfg.excess or ratio<cfg.volume_ratio:
                continue
            def unit(x):
                return max(0.,min(1.,float(x)))
            weights=RAW_SCORE['index_rebound']
            parts=dict(hold=weights['抗跌']*unit(1-dip/.8),rise=weights['拉升']*unit(rise/2.5),
                       slope=weights['斜率']*unit(slope/.6),excess=weights['超额']*unit(excess/2),
                       volume=weights['量比']*unit(ratio/3))
            score=round(sum(parts.values()),3)
            if d not in best or score>best[d].score:
                v=dict(window_dates=d,industry_code=sector,fall_start=times[t-5],trough=times[t],
                       confirm=times[t+2],attack=times[i],finish=times[i+4],
                       index_drop=round(drop,3),acceleration=round(accel,4),
                       stock_hold=round(float(hold),3),early_gain=round(float(early),3),
                       intraday_dip=round(float(dip),3),attack_gain=round(rise,3),
                       attack_slope=round(slope,4),attack_excess=round(float(excess),3),
                       attack_volume=round(float(ratio),2),dim={k:round(x,3) for k,x in parts.items()})
                best[d]=StrategySignal(code,d,positions[d],score,v)
    return [best[d] for d in sorted(best)]


class IndexRebound(Strategy):
    name='index_rebound'
    display_name='止跌后进攻'
    description='沪深300加速下探时抗跌，止跌确认后放量拉升'
    lookback_days=2

    def __init__(self):
        super().__init__()
        self.config=ReboundConfig(**self.params)

    def generate_signals(self,code,history,benchmark_closes=None):
        with database() as db:
            minutes=minute_series(db,code,history.dates[-1])
            legs=index_context(db,history.dates[-1])
        return candidates(code,history,minutes,legs,self.config)

    def compute(self,code,history,benchmark_closes=None):
        from ..research_signals import describe
        events=self.generate_signals(code,history)
        if events and events[-1].signal_date==history.dates[-1]:
            s=events[-1]
            return StrategyResult(code,s.score,s.values,describe(self.name,s.values))
        return None
