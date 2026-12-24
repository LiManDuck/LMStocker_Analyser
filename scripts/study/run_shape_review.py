"""生成历史走势回顾 R2。只按日线预筛的沪深主板股日下载分钟，离线可复核。"""
import argparse
from collections import Counter
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import statistics

import numpy as np

from scripts import ROOT
from scripts.data.shape_minutes import CACHE, DEST, PANEL, SHA, STOCK, download, prepare
from src.analysis.shape_review import LAST, RULE, TIMES, daily_candidates, inspect_pair, matches, select_leg

STUDY = ROOT/'docs/research/shape-review-20261224/r2'


def price_path(days, daily, signal, length=20):
    """确认后连续可比的原价日线。与买入资格、退出限制和回测持有期独立。"""
    bars = []
    for i in range(signal+1, min(len(days), signal+1+length)):
        op,high,low,close,vol,prev,st,status = map(int,daily[i])
        if (status!=1 or st or vol<=0 or prev!=daily[i-1,3] or low<=0
                or low>min(op,close) or high<max(op,close)):
            break
        bars.append([str(days[i]),op,high,low,close,vol])
    return bars


def summarize(rows, horizon):
    outcomes = [r['results'][horizon-1]['net'] for r in rows if len(r['results'])>=horizon]
    net = [a for a in outcomes if a is not None]
    return dict(n=len(net), wins=sum(v>0 for v in net),
                mean=round(statistics.mean(net),4) if net else None,
                median=round(statistics.median(net),4) if net else None)


def build(fetch=False, workers=4):
    with np.load(PANEL) as z:
        dates,codes,raw,market = (z[k] for k in ('dates','codes','raw','market'))
        if str(z['digest'])!=SHA or LAST not in dates:
            raise ValueError('冻结数据不匹配')
    found,stats = daily_candidates(dates,codes,raw)
    if fetch:
        download([(str(codes[j]),str(dates[i]),str(dates[i+1])) for j,i in found],workers)
    names = {r['code']:r['name'] for r in json.loads((CACHE/'a_share_list.json').read_text())}
    reasons = Counter()
    rows,audit,paths = [],[],{}
    for j,i in found:
        code = str(codes[j])
        path = DEST/f'{code}.json'
        saved = json.loads(path.read_text()) if path.is_file() else {}
        pair = [saved.get(dates[k]) for k in (i,i+1)]
        reason,case = inspect_pair(dates,raw[j],market,i,*pair)
        reasons[reason] += 1
        digest = hashlib.sha256(json.dumps(pair,separators=(',',':')).encode()).hexdigest()
        audit.append([code,str(dates[i]),str(dates[i+1]),reason,digest])
        if case:
            case.update(code=code,name=names.get(code,''))
            rows.append(case)
            paths[code+'@'+case['date']] = price_path(dates,raw[j],i+1)
    rows.sort(key=lambda r:(r['date'],r['code']),reverse=True)
    first = str(dates[RULE.bottom_days+1])
    stats.update(issues=dict(reasons),verified=len(rows)+reasons['close_or_retreat'],
                 finish=len(rows), later=sum(r['peak']>RULE.minutes for r in rows),
                 rising=sum(select_leg(r) is not None for r in rows))
    # 前端可逐项查看收盘形态达标的样本，拉升与横盘均不符合的只作对照。
    sample = [r for r in rows if matches(r)]
    stats['strict'] = len(sample)
    return dict(version='R2',start=first,end=LAST,pricesEnd=str(dates[-1]),rule=asdict(RULE),
                sources=dict(raw=SHA,minutes=STOCK),stats=stats,
                baseline={str(n):summarize(sample,n) for n in (2,3,5,10)},times=TIMES,rows=rows),audit,paths


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--prepare',action='store_true',help='从本地原价包构建日线面板')
    ap.add_argument('--fetch',action='store_true',help='补取指定公开快照的分钟片段')
    ap.add_argument('--workers',type=int,choices=range(1,6),default=4)
    ap.add_argument('--out',type=Path,default=CACHE/'shape_review_report')
    args = ap.parse_args()
    if args.prepare:
        prepare()
    result,audit,paths = build(args.fetch,args.workers)
    print(result['stats'],result['baseline'])
    args.out.mkdir(exist_ok=True,parents=True)
    for filename,content in [('review.json',result),('audit.json',audit),('paths.json',paths)]:
        path = args.out/filename
        text = json.dumps(content,ensure_ascii=False,separators=(',',':'),allow_nan=False)+'\n'
        if path.exists() and args.out.resolve()==STUDY.resolve() and path.read_text()!=text:
            raise ValueError('已冻结，改用独立批次')
        temp = path.with_suffix('.tmp')
        temp.write_text(text)
        temp.replace(path)


if __name__ == '__main__':
    main()
