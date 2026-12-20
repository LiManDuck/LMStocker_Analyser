#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""前端「大盘」视图数据构建。

聚合 cache/market/ 数据 + 指数日线，产出 <out>/data/market.json：
  - index: 近 N 日 K线（OHLC）+ 成交额
  - limit_stats: 近 N 日 涨停/跌停家数、涨跌停比例、连板家数、连板/涨停比、
                 上涨/下跌家数、赚钱效应指数（上涨家数占比，按主板股票历史计算）
  - hot_industries: 每日热门行业（按涨停家数）
  - hot_concepts: 每日热门概念（同花顺概念排行快照，按天累积）
  - concept_periods: 最新一期 多周期概念排行（即时/3日/5日/10日/20日）
  - fund_flow: 最新一期 板块资金流排名
"""
import os
import json
import glob
from collections import Counter, defaultdict
from pathlib import Path
from config.concepts import market_topic
from src.analysis.factor_report import write_json
from src.data.history_fetcher import local_history
from datetime import datetime
from typing import Dict, List, Optional

import numpy as np

CACHE = 'cache/market'


def _load(p):
    try:
        with open(p, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return None


def _limit_stats_row(r: Dict) -> Dict:
    zt = r.get('zt') or []
    dt = r.get('dt') or []
    n_zt, n_dt = len(zt), len(dt)
    lb = sum(1 for x in zt if (x.get('lb_count') or 0) >= 2)
    return {
        'date': r.get('date'),
        'zt': n_zt, 'dt': n_dt,
        'zt_ratio': round(n_zt / (n_zt + n_dt) * 100, 1) if (n_zt + n_dt) else None,
        'lianban': lb,
        'lianban_ratio': round(lb / n_zt * 100, 1) if n_zt else None,
    }


def _breadth(history_map, days: int) -> Dict[str, Dict]:
    """按主板股票日线计算每日上涨/下跌家数与赚钱效应指数（上涨家数占比）。"""
    stats: Dict[str, List[int]] = {}
    if not history_map:
        return {}
    for hist in history_map.values():
        if hist is None:
            continue
        dates = list(getattr(hist, 'dates', None) or [])
        _closes = getattr(hist, 'closes', None)
        closes = np.asarray([] if _closes is None else _closes, dtype=float)
        if len(dates) < 2 or len(closes) != len(dates):
            continue
        for i in range(max(1, len(dates) - days), len(dates)):
            d = str(dates[i])
            prev = closes[i - 1]
            cur = closes[i]
            if prev <= 0 or cur <= 0:
                continue
            rec = stats.setdefault(d, [0, 0, 0])  # up, down, flat
            if cur > prev:
                rec[0] += 1
            elif cur < prev:
                rec[1] += 1
            else:
                rec[2] += 1
    out = {}
    for d, (up, down, flat) in stats.items():
        tot = up + down + flat
        out[d] = {
            'up': up, 'down': down, 'flat': flat,
            # 赚钱效应指数：上涨家数占比（0~100）
            'profit_effect': round(up / (up + down) * 100, 1) if (up + down) else None,
            'up_ratio': round(up / tot * 100, 1) if tot else None,
        }
    return out


def limit_follow(rows, history_map, calendar):
    """昨日涨停股今日表现。仅比较相邻交易日且两端都在池的股票。"""
    by_date = {r["date"]:r["zt"] for r in rows if r.get("zt")}
    result = []
    for prev, day in zip(calendar, calendar[1:]):
        old, new = (by_date.get(d.replace("-", "")) for d in (prev, day))
        if not old or not new:
            continue
        today = {r["code"]: r for r in new if r["code"] in history_map}
        values, promoted = [], Counter()
        for item in old:
            c = item["code"]
            h = history_map.get(c)
            if not h or prev not in h.dates or day not in h.dates:
                continue
            value = (h.closes[h.dates.index(day)] / h.closes[h.dates.index(prev)] - 1) * 100
            if not np.isfinite(value):
                continue
            values.append(value)
            level = min(int(item.get("lb_count") or 1), 3)
            promoted[level, "total"] += 1
            promoted[level, "hit"] += c in today
        if values:
            ladder = sorted((x for x in today.values() if (x.get("lb_count") or 0) >= 2),
                            key=lambda r: (-r["lb_count"], r["code"]))
            result.append(dict(day=day, n=len(values), median=round(float(np.median(values)),2),
                               positive=round(100*sum(float(x)>0 for x in values)/len(values),1),
                               levels=[[promoted[k,"hit"],promoted[k,"total"]] for k in (1,2,3)],
                               leaders=[dict(code=x["code"], name=x["name"], height=x["lb_count"],
                                             industry=x.get("industry") or "") for x in ladder]))
    return result


def sector_strength(history_map, themes, day, calendar):
    groups = defaultdict(list)
    if not calendar or calendar[-1] != day:
        return []
    for code, h in history_map.items():
        if code not in themes or h.dates[-1] != day or len(h.dates) < 2:
            continue
        prices = dict(zip(h.dates[-21:], h.closes[-21:]))
        returns = [float(h.closes[-1]/prices[calendar[-n-1]]-1)*100
                   if len(calendar) > n and calendar[-n-1] in prices else None for n in (1,5,20)]
        if returns[0] is None:
            continue
        info = themes[code]
        groups["行业", info["industry"]].append(returns)
        for tag in info.get("topics", []):
            groups["上位概念", tag].append(returns)
        for tag in info["concepts"]:
            groups["板块", tag].append(returns)
    rows = []
    for (kind, name), observations in groups.items():
        if len(observations) < 5:
            continue
        row = dict(kind=kind, name=name, count=len(observations),
                   breadth=round(100*sum(o[0]>0 for o in observations)/len(observations),1))
        for n, col in zip((1,5,20), zip(*observations)):
            valid = [v for v in col if v is not None]
            row[str(n)] = round(float(np.mean(valid)), 2) if valid else None
        rows.append(row)
    return sorted(rows, key=lambda r: -r["1"])


def build_market_payload(out_dir: str, days: int = 30, history_map=None, themes=None) -> Optional[Dict]:
    if not os.path.isdir(CACHE):
        return None
    # 数据日期（最后一根日K）——过滤掉晚于它的市场数据（例如凌晨会多抓到当日尚未收盘的池子）
    data_date = ''
    if history_map:
        ds = []
        for h in history_map.values():
            d = list(getattr(h, 'dates', None) or []) if h is not None else []
            if d:
                ds.append(str(d[-1]))
        data_date = max(ds) if ds else ''
    limit = _load(os.path.join(CACHE, 'limit_pool_history.json')) or {}
    rows = limit.get('rows') or []
    if data_date:
        rows = [r for r in rows if ('%s-%s-%s' % (str(r['date'])[:4], str(r['date'])[4:6], str(r['date'])[6:8])) <= data_date]
    rows = sorted(rows, key=lambda x: x['date'])

    hot_industries = {}
    limit_stats = []
    for r in rows:
        limit_stats.append(_limit_stats_row(r))
        cnt = Counter()
        for s in (r.get('zt') or []):
            ind = (s.get('industry') or '').strip()
            if ind:
                cnt[ind] += 1
        hot_industries[r['date']] = [{'name': k, 'n': v} for k, v in cnt.most_common(6)]

    # 每日热门概念：来自按天保存的同花顺概念排行快照（多周期文件逐步累积）
    hot_concepts = {}
    for p in sorted(glob.glob(os.path.join(CACHE, 'concept_rank_*.json'))):
        d = _load(p) or {}
        dt = d.get('date') or ''
        rws = d.get('rows') or []
        if not dt or not rws:
            continue
        rws = sorted([x for x in rws if x.get('change_pct') is not None and market_topic(x.get('name'))],
                     key=lambda x: x['change_pct'], reverse=True)[:8]
        hot_concepts[dt] = rws

    # 过滤掉晚于数据日期的概念快照（保持与 K 线数据日一致）
    if data_date:
        hot_concepts = {k: v for k, v in hot_concepts.items() if str(k)[:10] <= data_date}

    # 最新一期 多周期概念排行
    concept_periods = {}
    crs = sorted(glob.glob(os.path.join(CACHE, 'concept_rank_*.json')))
    crs = [p for p in crs if not data_date or (_load(p) or {}).get("date", "9999") <= data_date]
    if crs:
        d = _load(crs[-1]) or {}
        ps = d.get('periods') or {}
        if ps and (not data_date or str(d.get('date', ''))[:10] <= data_date):
            concept_periods = {
                'date': d.get('date', ''),
                'periods': {k: sorted([x for x in v if x.get('change_pct') is not None and market_topic(x.get('name'))],
                                      key=lambda x: x['change_pct'], reverse=True)[:20]
                            for k, v in ps.items()},
            }
        else:
            rows_ = sorted([x for x in (d.get('rows') or []) if x.get('change_pct') is not None and market_topic(x.get('name'))],
                           key=lambda x: x['change_pct'], reverse=True)[:20]
            concept_periods = {'date': d.get('date', ''), 'periods': {'即时': rows_}}

    # 资金流（最新一期）
    fund = {}
    ffs = sorted(glob.glob(os.path.join(CACHE, 'fund_flow_*.json')))
    ffs = [p for p in ffs if not data_date or (_load(p) or {}).get("date", "9999") <= data_date]
    if ffs:
        d = _load(ffs[-1]) or {}
        fund = {'date': d.get('date', ''), 'rows': (d.get('rows') or [])[:20]}

    from .rotation import rotation
    idx = local_history("sh000300", max(320,days))
    amt_hist = (_load(os.path.join(CACHE, "amount_history.json")) or {}).get("rows") or {}
    index = []
    if idx:
        for i, d in enumerate(idx.dates):
            if d <= data_date:
                index.append(dict(date=d, open=float(idx.opens[i]), close=float(idx.closes[i]),
                                  high=float(idx.highs[i]), low=float(idx.lows[i]), volume=float(idx.volumes[i]),
                                  amount=amt_hist.get(d)))
    rotations = rotation(history_map or {},[row["date"] for row in index])
    index = index[-days:]
    themes = themes or {}
    sectors = sector_strength(history_map or {}, themes, data_date, [r["date"] for r in index])

    # 市场宽度（涨跌家数、赚钱效应指数）
    breadth = _breadth(history_map, days)
    # 与 limit_stats 日期对齐（limit 用 YYYYMMDD，指数/宽度用 YYYY-MM-DD）
    for row in limit_stats:
        d = row['date'] or ''
        iso = '%s-%s-%s' % (d[:4], d[4:6], d[6:8]) if len(d) == 8 else d
        row['date_iso'] = iso
        b = breadth.get(iso)
        if b:
            row.update({'up': b['up'], 'down': b['down'], 'profit_effect': b['profit_effect']})

    payload = {
        'generated_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'data_date': data_date,
        'index_name': '沪深300',
        'index': index, 'breadth': breadth, 'sectors': sectors, 'rotation': rotations,
        'promotion': limit_follow(rows, history_map or {}, [r["date"] for r in index]),
        'themes_date': max((v["as_of"] for v in themes.values()), default=None),
        'limit_stats': limit_stats,
        'hot_industries': hot_industries,
        'hot_concepts': hot_concepts,
        'concept_periods': concept_periods,
        'fund_flow': fund,
    }
    os.makedirs(os.path.join(out_dir, 'data'), exist_ok=True)
    write_json(Path(out_dir)/"data"/"market.json", payload)
    return payload
