"""主板行业、价量与指数截面实验。仅使用截至信号日的数据。"""
from bisect import bisect_left
from dataclasses import dataclass
import csv
import operator
import json
import zlib

import numpy as np

from config.stock_universe import is_main_board_code
from src.data.observations import CACHE

SOURCES = {
    'astra_rotation': ('行业轮动', '行业相对强度与领涨', '加入同业广度确认', '强行业内回撤接力', '限制个股涨幅，温和领涨与低波动优先'),
    'astra_daily': ('日线回撤', '三日急跌', '上升趋势中缩量调整', '限制跳空并要求收复开盘', '回撤后收回开盘，按波动率归一'),
    'astra_theme': ('题材扩散代理', '二级同行双板共振', '只跟随未封板股票', '昨日强股今天仍有溢价', '按同业近板占比而非家数，排除过热个股'),
    'astra_index': ('指数与宽度', '沪深300 站上 MA20', '高低价回归斜率走强', '宽度抬升与超跌修复', '指数站稳且宽度回升，只看低波动回撤'),
    'astra_repair': ('分歧修复', '同业强、个股弱', '缩量且日内企稳', '叠加市场广度约束', '适度分歧与低波动，限制行业过热'),
}
SW_FILE = CACHE/'sw_raw.csv'


def memberships(codes, dates, path=SW_FILE):
    """生效、更新二者均已到达才纳入。迟到的旧记录不得覆盖较新的有效分类。"""
    by_code = {}
    with path.open(encoding='utf-8-sig') as f:
        for row in csv.DictReader(f):
            start, stamp, sector = (row[k] for k in ('start_date','update_time','industry_code'))
            if start and stamp and sector.isdigit() and len(sector)==6:
                by_code.setdefault(row['symbol'], []).append((max(start,stamp),start,stamp,int(sector[:4])))
    result = np.zeros((len(dates),len(codes)),dtype=np.int32)
    for j,code in enumerate(codes):
        latest = ('','')
        for visible,start,stamp,sector in sorted(by_code.get(code,[])):
            if (start,stamp) >= latest:
                result[bisect_left(dates,visible):,j] = sector
                latest = (start,stamp)
    return result


@dataclass
class Panel:
    codes: list
    dates: list
    market: np.ndarray
    values: np.ndarray
    groups: np.ndarray

    @classmethod
    def snapshot(cls,db):
        dates,*columns = json.loads(zlib.decompress(db.execute(
            "SELECT body FROM prices WHERE code='index'").fetchone()[0]))
        cal = {d:i for i,d in enumerate(dates)}
        codes = [c for c, in db.execute("SELECT code FROM prices WHERE code!='index' ORDER BY code")]
        if not all(map(is_main_board_code,codes)):
            raise ValueError("非主板截面")
        x = np.full((len(dates),len(codes),6),np.nan)
        for j,(c,blob) in enumerate(db.execute("SELECT * FROM prices WHERE code!='index' ORDER BY code")):
            ds,*a = json.loads(zlib.decompress(blob))
            pairs = [(cal[d],i) for i,d in enumerate(ds) if d in cal and a[4][i]>0]
            if pairs:
                dst,src = zip(*pairs)
                x[list(dst),j,:5] = np.array(a).T[list(src)]
                x[list(dst),j,5] = 3
        return cls(codes,dates,np.array(columns).T,x,memberships(codes,dates))

    @classmethod
    def historical(cls):
        with np.load(CACHE/'pit.npz') as f:
            dates = f['dates'].tolist()
            codes = f['codes'].tolist()
            if not all(map(is_main_board_code,codes)):
                raise ValueError("非主板截面")
            return cls(codes,dates,f['market'],f['panel'],memberships(codes,dates))


def peers(groups, values, mask, minimum=8, total=False):
    """每只股票只看其他同行。未知行业不能合成虚假的大板块。"""
    ok = (groups>0) & mask & np.isfinite(values)
    n = np.bincount(groups,weights=ok)[groups]-ok
    v = np.where(ok,values,0.)
    s = np.bincount(groups,weights=v)[groups]-v
    return np.where(n>=minimum, s if total else s/np.maximum(n,1), np.nan)


def rsrs(market):
    out = np.full(len(market),np.nan)
    beta = np.full(len(market),np.nan)
    for i in range(17,len(market)):
        h,l = market[i-17:i+1,1:3].T
        x,y = l-l.mean(),h-h.mean()
        if not (x@x and y@y):
            continue
        beta[i] = (x@y)/(x@x)
        past = beta[i-120:i] if i>=137 else None
        if past is not None and past.std()>0:
            out[i] = ((beta[i]-past.mean())/past.std())*(x@y)**2/((x@x)*(y@y))
    return out


def features(panel, stop=None):
    x = panel.values
    op,cl,vol = x[:,:,0],x[:,:,3],x[:,:,4]
    market = panel.market[:,3]
    slopes = rsrs(panel.market)
    widths = []
    for i in range(60, len(x) if stop is None else stop):
        price = cl[i]
        r1,r3,r5,r20 = [(price/cl[i-k]-1)*100 for k in (1,3,5,20)]
        gap = (op[i]/cl[i-1]-1)*100
        body = (price/op[i]-1)*100
        ratio = vol[i] / vol[i-20:i].mean(axis=0)
        above = price > cl[i-19:i+1].mean(axis=0)
        ok = ((x[i,:,5]>=3) & (x[i,:,5]<=4) & np.isfinite(ratio+r20+r5+r3+r1+gap+body)
              & (vol[i]>0) & (ratio>0) & (np.abs(r1)<11))
        width = float(above[ok].mean()) if ok.any() else np.nan
        widths.append(width)
        broad = len(widths)>5 and width > widths[-6] and width >= .4
        g = panel.groups[i]
        rel = peers(g//100,r20,ok)-(market[i]/market[i-20]-1)*100
        short = peers(g//100,r5,ok)-(market[i]/market[i-5]-1)*100
        breadth = peers(g//100,above,ok)
        hot = peers(g,r1>=9.5,ok,minimum=4,total=True)
        density = peers(g,r1>=9.5,ok,minimum=4)
        sigma = (cl[i-19:i+1]/cl[i-20:i]-1).std(axis=0)*100
        old = (cl[i-1]/cl[i-2]-1)*100 >= 9.5
        premium = peers(g,r1,ok & old,minimum=1)
        trend = (market[i] > market[i-19:i+1].mean())
        flags = (trend, slopes[i] > .5, broad)
        yield i, dict(ok=ok, r1=r1, r3=r3, r5=r5, r20=r20, gap=gap, body=body, ratio=ratio,
                      above=above, width=width, breadth=breadth, rel=rel, short=short, hot=hot,
                      density=density, sigma=sigma, premium=premium, index=flags, slope=slopes[i])


# 参数为开闭边界与权重。版本间复用相同的特征定义，同一条件置 None 即跳过。
def parameter_sets():
    stable = {'波动率≥': .6, '波动率<': 3, '绝对单日涨幅<': 4, '20日涨幅<': 15, '量比<': 1.6}
    strong = {'同行20日超额>': 2, '同行5日超额>': 0}
    follow = {**strong, '同行宽度≥': .55}
    dip = {'3日涨幅>': -12, '3日涨幅<': -3}
    calm = {**dip, '20日涨幅>': 0, '量比<': .9}
    theme = {'同行近板数≥': 2, '单日涨幅>': 1}
    pool = {'20日涨幅>': 0, '5日涨幅<': 0, '5日涨幅>': -7}
    lag = {'同行20日超额>': 0, '5日涨幅<': 0, '5日涨幅>': -8, '20日涨幅>': -5}
    quiet = {**lag, '量比<': 1, '日内涨幅>': 0}
    lead = {'同行20日超额': 1, '同行5日超额': 1, '20日涨幅': .4, '5日涨幅': .5}
    strength = {'同行近板数': 2, '单日涨幅': 1, '5日涨幅': .2}
    catch = {'同行20日超额': 1, '5日涨幅': -1, '日内涨幅': .5}
    trend = {'指数在均线之上': True}
    broad = {'宽度上升且达标': True}
    groups = {
        'astra_rotation': [
            (strong, lead), (follow, lead),
            ({**follow, '3日涨幅<': 0, '3日涨幅>': -6},
             {'同行20日超额': 1, '同行5日超额': 1, '3日涨幅': -1, '量比': -1}),
            ({**follow, **stable, '20日涨幅>': 2}, {'同行宽度': 10, '阻力分': -1})],
        'astra_daily': [
            (dip, {'3日涨幅': -1}), (calm, {'3日涨幅': -1, '量比': -2}),
            ({**calm, '日内涨幅>': 0, '绝对跳空<': 2}, {'3日涨幅': -1, '日内涨幅': 1, '量比': -2}),
            ({**dip, **stable, '日内涨幅>': 0, '20日涨幅>': -10}, {'标准化3日涨幅': -1, '波动率': -1})],
        'astra_theme': [
            (theme, strength), ({**theme, '单日涨幅<': 7}, strength),
            ({**theme, '单日涨幅<': 7, '昨日强股溢价>': 0}, strength),
            ({**theme, **stable, '5日涨幅<': 6}, {'同行近板占比': 100, '阻力分': -1})],
        'astra_index': [
            ({**pool, **flag}, {'5日涨幅': -1, '20日涨幅': .2, '量比': -1})
            for flag in (trend, {'回归斜率达标': True}, broad)
        ] + [({**pool, **stable, **trend, **broad}, {'阻力分': -1})],
        'astra_repair': [
            (lag, catch), (quiet, {**catch, '量比': -2}),
            ({**quiet, '市场宽度≥': .45}, {**catch, '量比': -2}),
            ({**stable, **quiet, '同行20日超额<': 8, '5日涨幅>': -4},
             {'阻力分': -1, '日内涨幅': 1})]
    }
    return {key: {f'A{i}': {'条件': dict(mask), '评分系数': dict(score)}
                  for i, (mask, score) in enumerate(group, 1)} for key, group in groups.items()}


PARAMETERS = parameter_sets()


def rules(f, parameters=PARAMETERS):
    compare = {'>': operator.gt, '<': operator.lt, '≥': operator.ge}
    v = {k: f[field] for k, field in (
        ('单日涨幅', 'r1'), ('3日涨幅', 'r3'), ('5日涨幅', 'r5'), ('20日涨幅', 'r20'),
        ('量比', 'ratio'), ('日内涨幅', 'body'), ('同行20日超额', 'rel'), ('同行5日超额', 'short'),
        ('同行宽度', 'breadth'), ('同行近板数', 'hot'), ('同行近板占比', 'density'),
        ('市场宽度', 'width'), ('昨日强股溢价', 'premium'), ('波动率', 'sigma'))}
    v.update({'绝对单日涨幅': abs(f['r1']), '绝对跳空': abs(f['gap']),
              '标准化3日涨幅': f['r3'] / np.maximum(f['sigma'], .6),
              '阻力分': 2*f['sigma'] + abs(f['r1']) + abs(f['r5']),
              '指数在均线之上': f['index'][0], '回归斜率达标': f['index'][1], '宽度上升且达标': f['index'][2]})

    def evaluate(spec):
        mask = np.ones_like(f['r1'], dtype=bool)
        for k, x in spec['条件'].items():
            if x is not None:
                mask &= compare[k[-1]](v[k[:-1]], x) if k[-1] in compare else v[k] == x
        score = sum(w*v[k] for k, w in spec['评分系数'].items() if w is not None)
        return mask, score

    return {key: [evaluate(spec) for spec in versions.values()] for key, versions in parameters.items()}


def picks(f):
    for k,group in rules(f).items():
        for n,(mask,score) in enumerate(group,1):
            ids = np.flatnonzero(f['ok'] & mask & np.isfinite(score))
            order = np.argsort(-score[ids],kind='stable')[:10]
            for rank,j in enumerate(ids[order],1):
                yield k,'A'+str(n),rank,j,float(score[j])


def details(f,j,g):
    d = dict(行业组=int(g),主板宽度=round(f['width']*100,2))
    for name,key in [('波动率','sigma'),('近板占比','density'),('三日涨幅','r3'),('五日涨幅','r5'),('二十日涨幅','r20'),('量比','ratio'),
                     ('日内涨幅','body'),('行业相对强度','rel'),('同业近板家数','hot'),('昨板溢价','premium')]:
        if np.isfinite(f[key][j]):
            d[name] = round(float(f[key][j]),3)
    if np.isfinite(f['slope']):
        d['RSRS'] = round(float(f['slope']),3)
    return d
