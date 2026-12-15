"""固定训练分档与前排胜率。按信号日、原始分数先排名，禁止按能否成交补位。"""
from collections import defaultdict
from bisect import bisect_left

import numpy as np


def score_grade(score, cuts):
    return bisect_left(cuts, score) + 1 if cuts else None


def wilson(wins, n):
    if n == 0:
        return None
    z = 1.96
    center = (wins + z*z/2) / (n + z*z)
    width = z*np.sqrt(wins*(1-wins/n) + z*z/4) / (n + z*z)
    return [round(float(100*x), 2) for x in (center - width, center + width)]


def block_win(rows, dates):
    """共同交易日历，20 日循环分块重采样，保留同日簇和空白日。"""
    if len(dates) < 60 or len({r['day'] for r in rows}) < 30:
        return None
    counts = defaultdict(lambda: [0,0])
    for r in rows:
        counts[r['day']][0] += int(r['5'][1] > 0)
        counts[r['day']][1] += 1
    a = np.array([counts[d] for d in dates])
    n = len(a)
    rng = np.random.default_rng(20261216)
    starts = rng.integers(0,n,(1000,(n+19)//20))
    ix = (starts[:,:,None] + np.arange(20)).reshape(1000,-1)[:,:n] % n
    wins,total = a[ix].sum(axis=1).T
    return np.percentile(100*wins[total>0]/total[total>0],[2.5,97.5]).round(2).tolist()


def reliability(rows, end, cuts, calendar):
    from .factor_report import summarize
    valid = [r for r in rows if '5' in r and r['5'][0] < end]

    def stats(group, block=False):
        s = summarize(group, end)
        wins = sum(r['5'][1] > 0 for r in group)
        s.update(wins=wins, ci=wilson(wins,len(group)))
        if block:
            s['block'] = block_win(group,calendar)
        return s

    bands = [[] for _ in range(5)] if cuts else []
    if cuts:
        for r in valid:
            bands[score_grade(r['score'],cuts)-1].append(r)
    return dict(first=stats([r for r in valid if r['rank']==1]),
                three=stats([r for r in valid if r['rank']<=3], True),
                grades=[stats(g) for g in bands])


def rank_choice(versions, baseline=None):
    """研究推荐与生产版本分离。只用训练、验证，不按复查表现换版。"""
    base = next((v for v in versions if v['tag']==baseline),versions[0])
    def periods(v):
        return [v['periods'][k]['reliability'] for k in ('train','validation')]
    def enough(v):
        return all(p['first']['days'] >= 30 and p['three']['days'] >= 30 for p in periods(v))
    if not enough(base):
        return base, '对照训练或验证不足 30 个有效榜首日，保持对照'
    def dominates(a,b):
        x,y = a['three'],b['three']
        return (a['first']['win'] >= b['first']['win'] and x['win'] >= y['win']
                and x['median'] >= y['median'] and x['tail'] >= y['tail']-1)
    def priority(v):
        p = periods(v)
        return (min(a['first']['win']+a['three']['win'] for a in p),
                min(a['three']['median'] for a in p))
    qualified = [v for v in versions if v is not base and enough(v)
                 and all(dominates(x,y) for x,y in zip(periods(v),periods(base)))
                 and priority(v)>priority(base)]
    if not qualified:
        return base, '两段前排胜率、中位数和下尾约束下无改善，保留对照'
    return max(qualified,key=priority), '训练与验证两段前排综合胜率优先，其次看前三中位数'
