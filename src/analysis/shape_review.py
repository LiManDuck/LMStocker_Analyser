"""历史形态 R2。所有价格为未复权整数分。先确认两天的形态，再另算未来结果。"""
from collections import Counter
from dataclasses import dataclass

import numpy as np

from config.stock_universe import is_main_board_code


@dataclass(frozen=True)
class Reseal:
    bottom_days: int = 30
    bottom_pct: int = 30
    clear_days: int = 5
    min_gap: int = 2
    max_gap: int = 4
    close_pct: int = 3
    retreat_pct: int = 1
    rise_minutes: int = 30
    pullback_pct: int = 1
    min_rise_pct: int = 4
    minutes: int = 120
    range_pct: int = 2
    cost_pct: float = 0.10
    hold: int = 10


RULE = Reseal()
# 来源冻结到 8 月 6 日，下一天的公共分钟快照只有半天。
LAST = '2026-08-06'


def daily_candidates(days, codes, raw, rule=RULE):
    """按沪深 300 日历排列，列为开、高、低、收、股数、昨收、ST、交易状态。"""
    counts = Counter()
    found = []
    end = int(np.searchsorted(days, LAST, side='right'))
    for j,code in enumerate(codes):
        if not is_main_board_code(code):
            continue
        a = raw[j,:end]
        o,h,l,c,v,prev,st,status = a.T
        ok = (st==0) & (status==1) & (v>0) & (prev>0) & (l>0) & (o>=l) & (c>=l) & (h>=o) & (h>=c)
        up = ok & (c == (prev*11+5)//10) & (h==c)
        counts['universe'] += int(ok.any())
        counts['stockDays'] += int(ok.sum())
        for i in np.flatnonzero(up[:-1] & ok[1:]):
            start = i-rule.bottom_days
            if start<0 or not ok[start:i+2].all():
                continue
            # 避开昨收不连续和停牌窗口，不让缺行充当无涨停。
            if not np.array_equal(prev[start+1:i+2], c[start:i+1]):
                continue
            if up[i-rule.clear_days:i].any():
                continue
            counts['first'] += 1
            lo,hi = int(l[start:i].min()), int(h[start:i].max())
            if hi<=lo or 100*(c[i-1]-lo)>rule.bottom_pct*(hi-lo):
                continue
            counts['bottom'] += 1
            if not rule.min_gap*c[i] <= (c[i]-o[i+1])*100 <= rule.max_gap*c[i]:
                continue
            counts['gap'] += 1
            if h[i+1]*100 < c[i]*(100+rule.close_pct) or v[i+1]<=v[i]:
                continue
            counts['candidate'] += 1
            found.append((j,int(i)))
    return found,dict(counts)


def _clock(start, count):
    return [(m//60)*100 + m%60 for m in range(start,start+count)]


TIMES = _clock(570,121) + _clock(781,120)


def minute_issue(bars, daily):
    """分钟收盘时标。09:30 为开盘价，上午到 11:30，下午第一根结束于 13:01。"""
    if not bars or len(bars)!=len(TIMES):
        return 'missing'
    a = np.asarray(bars)
    if a.shape != (241,6) or not np.array_equal(a[:,0], TIMES):
        return 'clock'
    _,o,h,l,c,v = a.T
    if (not np.isfinite(a).all() or (v<0).any() or (l<=0).any()
            or (h<np.maximum(o,c)).any() or (l>np.minimum(o,c)).any()):
        return 'invalid'
    if [o[0],h.max(),l.min(),c[-1]] != list(daily[:4]):
        return 'ohlc'
    if abs(v.sum()-daily[4]) > daily[4]*.02:
        return 'volume'
    return None


def seal_events(bars, cap):
    """先有分钟收盘封板，随后低于板价算一次打开，直到再封。无法看见同分钟多次开合。"""
    sealed = False
    events = []
    for t,op,hi,lo,close,volume in bars:
        if volume<=0:
            continue
        if sealed and lo<cap:
            sealed = False
            events.append(t)
        if not sealed and close==cap:
            events.append(t)
            sealed = True
    return events


def rally_info(bars, cap, rule=RULE):
    """次日收盘与日内第一处最高点。用首板价格换算全部百分点差。"""
    peak = max(range(len(bars)),key=lambda i:bars[i][2] if bars[i][5]>0 else -1)
    high,close = bars[peak][2],bars[-1][4]
    if (close-cap)*100 < cap*rule.close_pct or (high-close)*100 < cap*rule.retreat_pct:
        return None
    legs = []
    # 分界 k 归入盘整，紧接着的 k+1 到最高点归入拉升。中间不能跳过任何一段。
    # 下标 120 为 11:30 收盘，随后第一根是 13:01。不得在午前启动。
    for k in range(max(120,rule.minutes,peak-rule.rise_minutes),peak):
        if any(b[5]<=0 for b in bars[k:peak+1]):
            continue
        prices = [b[4] for b in bars[k:peak]]+[high]
        if prices[1]<=prices[0] or 100*(high-prices[0])<cap*rule.min_rise_pct:
            continue
        draw = max(max(prices[:i+1])-v for i,v in enumerate(prices))
        if draw*100 > cap*rule.pullback_pct:
            continue
        window = bars[:k+1]
        lo,hi = min(b[3] for b in window),max(b[2] for b in window)
        legs.append(dict(start=k,lo=lo,hi=hi,draw=draw,gain=high-prices[0]))
    # 先选全段振幅最小的合法划分，同宽选更短拉升。选择不看未来走势。
    legs.sort(key=lambda leg:(leg['hi']-leg['lo'],-leg['start']))
    return dict(peak=peak,high=high,close=close,legs=legs)


def select_leg(row, minutes=RULE.minutes, speed=RULE.rise_minutes):
    return next((leg for leg in row['legs'] if leg['start']>=minutes and
                 row['peak']-leg['start']<=speed), None)


def matches(row, minutes=RULE.minutes, amplitude=RULE.range_pct, speed=RULE.rise_minutes):
    leg = select_leg(row,minutes,speed)
    return bool(leg and (leg['hi']-leg['lo'])*100<=row['cap']*amplitude)


def forward(days, data, market, signal, rule=RULE):
    """收盘才可知次日成交量。T+1 开盘模拟，T+2 收盘起可退出，损益不回传给信号。"""
    base = signal+1
    output = []
    entry = issue = None
    for i in range(base,base+rule.hold):
        if i>=len(data):
            break
        op,high,low,close,vol,prev,st,status = map(int,data[i])
        if not issue:
            if status!=1 or vol<=0 or min(op,low,close,prev)<=0 or st!=0:
                issue = '停牌、状态变化或缺行情'
            elif prev != data[i-1,3]:
                issue = '除权或昨收不连续'
            elif i==base and op >= (prev*11+5)//10:
                issue = '开盘涨停，未模拟买入'
            elif i==base:
                entry = op
        reason = issue
        if not reason and i==base:
            reason = '买入当日不可卖'
        if not reason and high==low and close <= (prev*9+5)//10:
            reason = '一字跌停，无法退出'
        net = bench = None
        if not reason:
            net = round((close/entry-1)*100-rule.cost_pct, 6)
            if market[base,0]>0 and market[i,1]>0:
                bench = round(float((market[i,1]/market[base,0]-1)*100), 6)
        output.append(dict(date=str(days[i]),net=net,bench=bench,reason=reason))
    return dict(entry=entry,results=output)


def inspect_pair(days, daily, market, i, bars1, bars2, rule=RULE):
    """i 为首板日。输出一次回封且收盘与回落达标的片段，保留时序和振幅对照。"""
    for bars,row in ((bars1,daily[i]),(bars2,daily[i+1])):
        issue = minute_issue(bars,row)
        if issue:
            return issue, None
    cap = int(daily[i,3])
    events = seal_events(bars1,cap)
    if len(events)!=3 or bars1[-1][4]!=cap:
        return 'seal',None
    info = rally_info(bars2,cap,rule)
    if not info:
        return 'close_or_retreat',None
    start = i-rule.bottom_days
    prev = daily[start:i]
    lo = int(prev[:,2].min())
    hi = int(prev[:,1].max())
    second = daily[i+1]
    end = min(i+2+rule.hold,len(days))
    candles = []
    for k in range(start,end):
        q = daily[k]
        candles.append([str(days[k]), *map(int,q[:5])] if q[7]==1 and q[4]>0 else [str(days[k])])
    result = dict(date=str(days[i+1]),first=str(days[i]),cap=cap,events=events,
                  position=round(100*(int(prev[-1,3])-lo)/(hi-lo),4),
                  gap=round(100*(int(second[0])/cap-1),4),volume=round(float(second[4]/daily[i,4]),5),
                  candles=candles,minutes=[bars1,bars2],**info)
    result.update(forward(days,daily,market,i+1,rule))
    return 'verified',result
