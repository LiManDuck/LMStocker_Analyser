"""普通主板的首触涨停 / 跌破买价 95% 对照实验。价格用分做边界运算。"""
from collections import Counter
from math import floor

import numpy as np

from .reliability import score_grade, wilson


def cents(price):
    return floor(float(price)*100+.50000001)


def first_touch(open_, high, low, limit, stop, bar=None):
    if open_ <= stop:
        return '止损',open_,'开盘'
    if open_ >= limit:
        return '涨停',open_,'开盘'
    if high >= limit and low <= stop:
        # 仅在两个阈值都被触及时才需要分钟顺序，分钟价格与日线按开盘价等比对齐。
        if bar and len(bar['times'])>=230 and bar['times'][-1]=='1500' and bar['open'][0]>0:
            scale = open_/100/bar['open'][0]
            for t,h,l in zip(bar['times'],bar['high'],bar['low']):
                if cents(l*scale)<=stop:
                    return '止损',stop,t
                if cents(h*scale)>=limit:
                    return '涨停',limit,t
        return '止损',stop,'顺序不明'
    if low <= stop:
        return '止损',stop,'盘中'
    if high >= limit:
        return '涨停',limit,'盘中'
    return None


def exit_path(calendar, prices, entry, max_hold=5, cost=.1, minute=None):
    """entry 为买入日在基准日历中的位置。买入日触发、停牌或一字跌停则排队。"""
    ix,op,hi,lo,close,vol = prices
    base = float(op[ix[calendar[entry]]])
    # 严格小于，不把恰好 -5% 当成穿越。
    stop = (cents(base)*95-1)//100
    pending = None
    for k in range(entry,len(calendar)):
        d = calendar[k]
        j = ix.get(d)
        if j is None or j==0 or vol[j]<=0 or min(op[j],lo[j],close[j])<=0:
            if k-entry>=max_hold and not pending:
                pending = ('到期',d,'停牌')
            continue
        pre = cents(close[j-1])
        limit,down = (pre*11+5)//10,(pre*9+5)//10
        o,h,l = map(cents,(op[j],hi[j],lo[j]))
        locked = h==l and h<=down
        if pending:
            if locked:
                continue
            reason,trigger,clock = pending
            price = o
        else:
            bar = minute(d) if minute and h>=limit and l<=stop and stop<o<limit else None
            hit = first_touch(o,h,l,limit,stop,bar)
            if hit:
                reason,price,clock = hit
            elif k-entry>=max_hold:
                reason,price,clock = '到期',cents(close[j]),'收盘'
            else:
                continue
            trigger = d
            if k==entry or locked:
                pending = (reason,trigger,clock)
                continue
        return dict(date=d,price=price/100,net=round((price/100/base-1)*100-cost,4),
                    trigger=trigger,clock=clock,reason=reason,delayed=bool(pending),holding=k-entry)
    return None


def exit_comparison(rows,end,cuts):
    """仅比较同一批已完成五日观察、且两种方式均已退出的原始名次。"""
    complete = [r for r in rows if '5' in r and r['5'][0]<end]
    matched = [r for r in complete if r.get('exit') and r['exit']['date']<end]

    def pair(group):
        data = dict(n=len(group),days=len({r['day'] for r in group}))
        for label,values in [('fixed',[r['5'][1] for r in group]),('rule',[r['exit']['net'] for r in group])]:
            if values:
                wins = sum(v>0 for v in values)
                data[label] = dict(win=round(100*wins/len(values),3),median=round(float(np.median(values)),3),
                                   tail=round(float(np.percentile(values,10)),3),ci=wilson(wins,len(values)))
        return data

    return dict(first=pair([r for r in matched if r['rank']==1]),
                three=pair([r for r in matched if r['rank']<=3]),all=pair(matched),
                grades=[pair([r for r in matched if score_grade(r['score'],cuts)==i]) for i in range(1,6)] if cuts else [],
                reasons=dict(Counter(r['exit']['reason'] for r in matched)),
                delayed=sum(r['exit']['delayed'] for r in matched),unmatched=len(complete)-len(matched))

