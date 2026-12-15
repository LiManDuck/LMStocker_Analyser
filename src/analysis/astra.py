"""主板行业、价量与指数截面实验。仅使用截至信号日的数据。"""
from bisect import bisect_left
from dataclasses import dataclass
import csv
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


def rules(f):
    r1,r3,r5,r20,ratio,body,rel,short,b,hot = (f[k] for k in
        ('r1','r3','r5','r20','ratio','body','rel','short','breadth','hot'))
    strong = (rel>2) & (short>0)
    follow = strong & (b>=.55)
    lead = rel+short+.4*r20+.5*r5
    dip = (r3<-3) & (r3>-12)
    calm = dip & (r20>0) & (ratio<.9)
    held = body>0
    theme = (hot>=2) & (r1>1)
    strength = 2*hot+r1+.2*r5
    index_pool = (r20>0) & (r5<0) & (r5>-7)
    lag = (rel>0) & (r5<0) & (r5>-8) & (r20>-5)
    catch = rel-r5+.5*body
    quiet = lag & (ratio<1) & held
    sigma = f['sigma']
    stable = (sigma>=.6) & (sigma<3) & (abs(r1)<4) & (r20<15) & (ratio<1.6)
    resistance = 2*sigma+abs(r1)+abs(r5)
    return {
        'astra_rotation': [(strong,lead),(follow,lead),
                           (follow & (r3<0) & (r3>-6),rel+short-r3-ratio),
                           (follow & stable & (r20>2),10*b-resistance)],
        'astra_daily': [(dip,-r3),(calm,-r3-2*ratio),
                        (calm & held & (abs(f['gap'])<2),-r3+body-2*ratio),
                        (dip & stable & held & (r20>-10),-r3/np.maximum(sigma,.6)-sigma)],
        'astra_theme': [(theme,strength),(theme & (r1<7),strength),
                        (theme & (r1<7) & (f['premium']>0),strength),
                        (theme & stable & (r5<6),100*f['density']-resistance)],
        'astra_index': [(index_pool & flag, -r5 + .2*r20 - ratio) for flag in f['index']] +
                       [(index_pool & stable & f['index'][0] & f['index'][2], -resistance)],
        'astra_repair': [(lag,catch),(quiet,catch-2*ratio),
                         (quiet & (f['width']>=.45),catch-2*ratio),
                         (quiet & stable & (rel<8) & (r5>-4), -resistance+body)]
    }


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
