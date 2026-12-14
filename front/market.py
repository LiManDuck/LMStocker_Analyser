#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""前端「大盘」视图数据构建（任务1）。

聚合 cache/market/ 下的数据 + 指数日线，产出 <out>/data/market.json：
  - index: 近 N 日 点位 + 成交额
  - limit_stats: 近 N 日 涨停/跌停家数
  - hot_industries: 近 N 日 涨停最集中的行业（热门板块）
  - hot_concepts: 近 N 日 涨停股命中最多的概念（需 stock_concept_map）
  - fund_flow: 最新一期 板块资金流排名
"""
import os
import json
import glob
from collections import Counter, defaultdict
from datetime import datetime
from typing import Dict, List, Optional

CACHE = 'cache/market'


def _load(p):
    try:
        with open(p, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return None


def build_market_payload(out_dir: str, days: int = 10) -> Optional[Dict]:
    if not os.path.isdir(CACHE):
        return None
    limit = _load(os.path.join(CACHE, 'limit_pool_history.json')) or {}
    rows = limit.get('rows') or []
    rows = sorted(rows, key=lambda x: x['date'])[-days:]

    limit_stats = []
    hot_industries = {}
    for r in rows:
        limit_stats.append({'date': r['date'], 'zt': r.get('zt_count', 0), 'dt': r.get('dt_count', 0)})
        cnt = Counter()
        for s in (r.get('zt') or []):
            ind = (s.get('industry') or '').strip()
            if ind:
                cnt[ind] += 1
        hot_industries[r['date']] = [{'name': k, 'n': v} for k, v in cnt.most_common(5)]

    # 热门概念（需 stock_concept_map）
    hot_concepts = {}
    smap = _load(os.path.join(CACHE, 'stock_concept_map.json')) or {}
    smap = smap.get('map') or {}
    if smap:
        for r in rows:
            cc = Counter()
            for s in (r.get('zt') or []):
                code = str(s.get('code', '')).zfill(6)
                for c in (smap.get(code, {}).get('concepts') or []):
                    cc[c] += 1
            hot_concepts[r['date']] = [{'name': k, 'n': v} for k, v in cc.most_common(6)]

    # 资金流（最新一期）
    fund = {}
    ffs = sorted(glob.glob(os.path.join(CACHE, 'fund_flow_*.json')))
    if ffs:
        d = _load(ffs[-1]) or {}
        fund = {'date': d.get('date', ''), 'rows': (d.get('rows') or [])[:20]}

    # 热门概念（同花顺概念资金流排名，最新一期；比 stock_concept_map 更稳）
    concept_rank = {}
    crs = sorted(glob.glob(os.path.join(CACHE, 'concept_rank_*.json')))
    if crs:
        d = _load(crs[-1]) or {}
        rows_ = d.get('rows') or []
        # 按涨跌幅降序取前 20 作为「热门概念」
        rows_ = sorted([r for r in rows_ if r.get('change_pct') is not None],
                       key=lambda x: x['change_pct'], reverse=True)[:20]
        concept_rank = {'date': d.get('date', ''), 'rows': rows_}

    # 指数日线（点位）；成交额优先用东财，缺失则用本地「全市场成交额」历史补齐
    try:
        from src.data.market_data import fetch_index_daily
        index = fetch_index_daily('sh000300', days) or []
    except Exception:
        index = []
    amt_hist = (_load(os.path.join(CACHE, 'amount_history.json')) or {}).get('rows') or {}
    for x in index:
        if not x.get('amount'):
            a = amt_hist.get(x['date'])
            if a:
                x['amount'] = a
    # 兜底：同花顺「即时」成交额落在今天（周末可能是上一交易日），映射到指数最后一日
    if index and not index[-1].get('amount') and amt_hist:
        last_key = max(amt_hist.keys())
        index[-1]['amount'] = amt_hist[last_key]

    payload = {
        'generated_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'index_name': '沪深300',
        'index': index,
        'limit_stats': limit_stats,
        'hot_industries': hot_industries,
        'hot_concepts': hot_concepts,
        'concept_rank': concept_rank,
        'fund_flow': fund,
    }
    os.makedirs(os.path.join(out_dir, 'data'), exist_ok=True)
    with open(os.path.join(out_dir, 'data', 'market.json'), 'w', encoding='utf-8') as f:
        json.dump(payload, f, ensure_ascii=False)
    return payload
