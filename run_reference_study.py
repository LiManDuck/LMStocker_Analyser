"""以固定快照重放移植策略和三个早期动量指标。仅人工运行。"""
import argparse
import hashlib
import heapq
import json
import sqlite3
import zlib
from collections import defaultdict

import numpy as np

from run_factor_study import STUDIES, open_snapshot
from src.data.stock_master import load_master
from src.data.history_fetcher import StockHistory, align_benchmark
from src.analysis.strategies.registry import STRATEGY_REGISTRY
from src.analysis.strategies.ref_khunter.strategies import make_momentum_lookup
from src.analysis.strategies.trailroad_strategy.rps import compute_rps_matrix, make_rps_lookup
from src.analysis.research_signals import VARIANTS
from config.stock_universe import is_main_board_code


def from_snapshot(source, path):
    if not source.exists() or path.exists():
        raise ValueError("请检查输入快照是否存在，并指定一个未使用的批次")
    db = open_snapshot(path)
    db.execute("ATTACH DATABASE ? AS base", (str(source),))
    db.execute("INSERT INTO prices SELECT * FROM base.prices")
    db.execute("INSERT INTO meta SELECT * FROM base.meta WHERE key != 'versions'")
    db.commit()
    return db


def reference_parameters(strategy):
    """冻结实际用到的阈值及评分字段，避免历史研究只留下回看长度。"""
    config = dict(lookback=strategy.lookback_days)
    if strategy.defaults:
        config.update(条件=strategy.params, 强度字段=strategy.score_field)
    else:
        config.update(条件={k: v for k, v in vars(strategy).items() if not k.startswith('_') and k != 'params'},
                      强度字段='距窗口最高收盘的比例' if strategy.name == 'fifty_two_week_high' else '超额动量')
    return config


def replay(source, path, listing_only=False):
    db = from_snapshot(source, path)
    stocks = {}
    for code, body in db.execute('SELECT * FROM prices'):
        dates, *a = json.loads(zlib.decompress(body))
        if code == 'index':
            bench = dict(zip(dates, a[3]))
            continue
        if not is_main_board_code(code):
            raise ValueError(code)
        o,h,l,c,v = map(np.asarray, a)
        stocks[code] = StockHistory(code,c,v,h,l,o,dates)
    pool = {k:v for k,v in STRATEGY_REGISTRY.items() if k not in VARIANTS}
    if listing_only:
        pool = {'ref_new_stock_drawdown':pool['ref_new_stock_drawdown']}
    else:
        pool['ref_rps_breakout']._rps_lookup = make_rps_lookup(
            *compute_rps_matrix(stocks, (120,)), (120,))
        pool['ref_low_stabilize']._momentum_lookup = make_momentum_lookup(stocks,20,200)
    listing = {c:r.get('list_date') for c,r in load_master().items()}
    pool['ref_new_stock_drawdown']._listing = listing
    top = defaultdict(list)
    for i,(code,h) in enumerate(stocks.items()):
        if i % 200 == 0:
            print(i, flush=True)
        b = align_benchmark(h,bench)
        for key, strategy in pool.items():
            for event in strategy.generate_signals(code,h,b):
                if event.signal_date not in bench or not np.isfinite(event.score) or h.volumes[event.signal_index] <= 0:
                    continue
                group = top[key,event.signal_date]
                row = (float(event.score),-int(code),code,event.values)
                if len(group) < 10:
                    heapq.heappush(group,row)
                elif row[:2] > group[0][:2]:
                    heapq.heapreplace(group,row)
    for (key,day), group in top.items():
        tag = 'S2' if key=='ref_new_stock_drawdown' else 'S1'
        db.executemany("INSERT INTO signals VALUES (?,?,?,?,?,?)",[
            (key,tag,day,c,score,json.dumps(v,default=float,ensure_ascii=False,allow_nan=False))
            for score,_,c,v in group])
    specs = {k:[dict(tag='S1',note='按本仓原始形态分排序，每日留前十；仅手动复核',
                    style='raw',cooldown=0,config=reference_parameters(v))] for k,v in pool.items()}
    specs['ref_new_stock_drawdown'][0].update(tag='S2',note='要求首根日线与上市日期一致，取第 20–120 根，缺失不推断')
    info = json.dumps(listing, sort_keys=True).encode()
    specs['ref_new_stock_drawdown'][0]['config']['上市日指纹'] = hashlib.sha256(info).hexdigest()
    db.execute("INSERT INTO meta VALUES ('versions',?)",(json.dumps(specs),))
    db.commit()
    db.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--listing-only",action="store_true")
    ap.add_argument("--base",default="main-r2-20261215")
    ap.add_argument("--run",required=True)
    args = ap.parse_args()
    replay(STUDIES/(args.base+".sqlite3"), STUDIES/(args.run+".sqlite3"), args.listing_only)
    print("执行 python run_factor_study.py --report-only --run", args.run)
