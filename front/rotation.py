"""大盘轮动。主板使用当时可见的申万一级分类，概念只使用指数历史。"""
from collections import Counter, defaultdict
import json
import math

import numpy as np

from config.stock_universe import is_main_board_code
from src.analysis.astra import SW_FILE, memberships
from src.data.observations import CACHE

NAMES = {
    11:'农林牧渔',22:'基础化工',23:'钢铁',24:'有色金属',27:'电子',28:'汽车',33:'家用电器',
    34:'食品饮料',35:'纺织服饰',36:'轻工制造',37:'医药生物',41:'公用事业',42:'交通运输',
    43:'房地产',45:'商贸零售',46:'社会服务',48:'银行',49:'非银金融',51:'综合',61:'建筑材料',
    62:'建筑装饰',63:'电力设备',64:'机械设备',65:'国防军工',71:'计算机',72:'传媒',73:'通信',
    74:'煤炭',75:'石油石化',76:'环保',77:'美容护理',
}


def wilder(calendar,changes,period=14):
    """涨跌幅连乘为指数后按价格差平滑，断档从头预热，完全走平记 50。"""
    level=100.
    gain=loss=0.
    n=0
    points=[]
    for day in calendar:
        value=changes.get(day)
        if value is None or not math.isfinite(value) or value<=-1:
            level,gain,loss,n=100.,0.,0.,0
            points=[]
            continue
        diff=level*value
        level+=diff
        n+=1
        weight=min(n,period)
        gain+=(max(diff,0)-gain)/weight
        loss+=(max(-diff,0)-loss)/weight
        if n>=period:
            points.append(round(100*gain/(gain+loss),2) if gain+loss else 50.)
    return points[-20:]


def aggregate(calendar, changes):
    """每列单独排名。月度逐日复合，缺任一日就不推算整月。"""
    if len(calendar)<2 or not changes:
        return {}
    coverage=Counter(d for row in changes.values() for d in row)
    # 剔除供应商尚在更新的尾部，避免几只先到的指数被当作全榜。
    minimum=max(1,math.ceil(.8*max(coverage.values(),default=0)))
    end=max((i for i,d in enumerate(calendar) if coverage[d]>=minimum),default=0)
    if end<1:
        return {}
    days=calendar[1:end+1]
    months=defaultdict(list)
    for d in days:
        if d[:7]!=calendar[0][:7]:
            months[d[:7]].append(d)

    def matrix(windows):
        values={k:[] for k in changes}
        columns=[]
        for label,span in windows:
            column=[]
            for name,history in changes.items():
                if any(t not in history for t in span):
                    continue
                ret=(math.prod(1+history[t] for t in span)-1)*100
                column.append((name,ret))
            column.sort(key=lambda pair:(-pair[1],pair[0]))
            columns.append(dict(label=label,start=span[0],end=span[-1],days=len(span),n=len(column),
                                up=sum(r>0 for _,r in column)))
            cells={name:[round(ret,2),rank] for rank,(name,ret) in enumerate(column,1)}
            for name,series in values.items():
                series.append(cells.get(name))
        return dict(columns=columns,rows=[dict(name=k,cells=v) for k,v in values.items() if any(v)])
    rsi={k:series for k,v in changes.items() if (series:=wilder(days,v))}
    return dict(as_of=days[-1],rsi=rsi,daily=matrix([(d,[d]) for d in days[-20:]]),
                monthly=matrix(list(months.items())[-12:]))


def industry_moves(histories,calendar,labels=None):
    codes=sorted(c for c in histories if is_main_board_code(c))
    if not codes or len(calendar)<2:
        return {}
    if labels is None:
        if not SW_FILE.is_file():
            return {}
        labels=memberships(codes,calendar)//100
    pos={d:i for i,d in enumerate(calendar)}
    prices=np.full((len(calendar),len(codes)),np.nan)
    for j,c in enumerate(codes):
        h=histories[c]
        for d,price,vol in zip(h.dates[-len(calendar):],h.closes[-len(calendar):],h.volumes[-len(calendar):]):
            if d in pos and vol>0 and price>0:
                prices[pos[d],j]=price
    moves=prices[1:]/prices[:-1]-1
    series={}
    for key,name in NAMES.items():
        can=(labels[:-1]==key)&np.isfinite(moves)
        count=can.sum(axis=1)
        totals=np.where(can,moves,0).sum(axis=1)
        series[name]={calendar[i+1]:float(totals[i]/count[i]) for i in np.flatnonzero(count>=5)}
    return aggregate(calendar,series)


def concept_returns(calendar,root=CACHE/'market'/'concept_index'):
    """保留未筛选的日收益，供板块轮动及同花顺资金流表日期核对共用。"""
    changes={}
    for path in sorted(root.glob('*.json')):
        data=json.loads(path.read_text())
        prices=data['closes']
        changes[data['name']]={d:prices[d]/prices[p]-1 for p,d in zip(calendar,calendar[1:])
                               if prices.get(p,0)>0 and prices.get(d,0)>0}
    return changes


def concept_moves(calendar,root=CACHE/'market'/'concept_index',*,changes=None):
    from config.concepts import market_topic
    if changes is None:
        changes=concept_returns(calendar,root)
    return aggregate(calendar,{k:v for k,v in changes.items() if market_topic(k)})


def rotation(histories,calendar,changes=None):
    return {k:v for k,v in [('industry',industry_moves(histories,calendar)),
                            ('concept',concept_moves(calendar,changes=changes))] if v}
