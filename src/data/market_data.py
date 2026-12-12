#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""大盘/板块/概念 数据采集模块（任务1）。

采集内容：
  - 大盘指数：点位 + 成交额（腾讯 fqkline，可靠）
  - 涨跌停家数：东财涨停池/跌停池（含 所属行业/连板数/封板资金）
  - 板块：行业板块 + 概念板块列表（东财 _em，失败回退同花顺 _ths）
  - 个股所属板块+概念：概念成分股反向映射
  - 资金流：板块资金流排名（东财 rank，失败回退同花顺 _ths）

存储（JSON，非实时量化，每日同步一次即可）：
  cache/market/index_daily.json          大盘指数近 N 日
  cache/market/limit_pool_<date>.json    涨停池明细
  cache/market/limit_down_<date>.json    跌停池明细
  cache/market/boards.json               行业/概念板块列表
  cache/market/stock_concept_map.json    每只股票 -> 所属行业 + 概念列表
  cache/market/fund_flow_<date>.json     板块资金流排名
"""
import os
import json
import time
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional

logger = logging.getLogger(__name__)

CACHE_DIR = 'cache/market'


def _dir():
    os.makedirs(CACHE_DIR, exist_ok=True)
    return CACHE_DIR


def _retry(fn, *a, tries=3, sleep=4, **kw):
    for i in range(tries):
        try:
            return fn(*a, **kw)
        except Exception as e:
            logger.debug('%s try%d fail: %s', getattr(fn, '__name__', fn), i + 1, str(e)[:80])
            if i < tries - 1:
                time.sleep(sleep)
    return None


def fetch_limit_pool(date: str) -> Optional[List[Dict]]:
    """涨停池明细（东财）。date='YYYYMMDD'。"""
    import akshare as ak
    df = _retry(ak.stock_zt_pool_em, date=date)
    if df is None or df.empty:
        return None
    rows = []
    for _, r in df.iterrows():
        rows.append({
            'code': str(r.get('代码', '')).zfill(6), 'name': str(r.get('名称', '')),
            'change_pct': r.get('涨跌幅'), 'price': r.get('最新价'),
            'amount': r.get('成交额'), 'industry': str(r.get('所属行业', '')),
            'lb_count': r.get('连板数'), 'first_seal': str(r.get('首次封板时间', '')),
            'last_seal': str(r.get('最后封板时间', '')), 'zha_ban': r.get('炸板次数'),
            'zt_stat': str(r.get('涨停统计', '')), 'seal_amount': r.get('封板资金'),
            'turnover': r.get('换手率'),
        })
    return rows


def fetch_limit_down_pool(date: str) -> Optional[List[Dict]]:
    """跌停池明细（东财）。"""
    import akshare as ak
    df = _retry(ak.stock_zt_pool_dtgc_em, date=date)
    if df is None or df.empty:
        return None
    rows = []
    for _, r in df.iterrows():
        rows.append({'code': str(r.get('代码', '')).zfill(6), 'name': str(r.get('名称', '')),
                     'change_pct': r.get('涨跌幅'), 'industry': str(r.get('所属行业', ''))})
    return rows


def fetch_index_daily(symbol: str = 'sh000300', count: int = 10) -> Optional[List[Dict]]:
    """大盘指数近 count 个交易日（点位 + 成交额）。"""
    import akshare as ak
    # 东财指数日线：含成交额（多试几次，push2his 偶发 502）
    df = _retry(ak.index_zh_daily_em, symbol=symbol, tries=6, sleep=3)
    if df is not None and not df.empty:
        d = df.tail(count)
        return [{'date': str(r['date'])[:10], 'close': round(float(r['close']), 2),
                 'amount': round(float(r['amount']), 0) if 'amount' in df.columns else None}
                for _, r in d.iterrows()]
    # 回退新浪（无成交额，但有 volume）
    df = _retry(ak.index_zh_daily_sina, symbol=symbol)
    if df is not None and not df.empty:
        d = df.tail(count)
        return [{'date': str(r['date'])[:10], 'close': round(float(r['close']), 2),
                 'amount': None} for _, r in d.iterrows()]
    return None


def fetch_board_names(kind: str = 'industry') -> Optional[List[Dict]]:
    """行业/概念板块列表。kind='industry'|'concept'。"""
    import akshare as ak
    if kind == 'industry':
        fn = ak.stock_board_industry_name_em
        fn2 = ak.stock_board_industry_name_ths
    else:
        fn = ak.stock_board_concept_name_em
        fn2 = ak.stock_board_concept_name_ths
    df = _retry(fn)
    if df is None or df.empty:
        df = _retry(fn2)
    if df is None or df.empty:
        return None
    col_name = next((c for c in df.columns if '名称' in c), df.columns[0])
    col_code = next((c for c in df.columns if '代码' in c), None)
    rows = []
    for _, r in df.iterrows():
        rec = {'name': str(r[col_name])}
        if col_code:
            rec['code'] = str(r[col_code])
        rows.append(rec)
    return rows


def fetch_board_cons(board_name: str, kind: str = 'concept') -> Optional[List[str]]:
    """某板块成分股代码列表。kind='concept'|'industry'。"""
    import akshare as ak
    if kind == 'concept':
        df = _retry(ak.stock_board_concept_cons_em, symbol=board_name)
    else:
        df = _retry(ak.stock_board_industry_cons_em, symbol=board_name)
    if df is None or df.empty:
        return None
    col = next((c for c in df.columns if '代码' in c), df.columns[0])
    return [str(x).zfill(6) for x in df[col].tolist()]


def build_stock_concept_map() -> Optional[Dict[str, Dict]]:
    """每只股票 -> {concepts: [...], industry: '...'} 反向映射。"""
    concepts = fetch_board_names('concept')
    industries = fetch_board_names('industry')
    if not concepts:
        return None
    stock_map: Dict[str, Dict] = {}
    def add(code, field, val):
        code = str(code).zfill(6)
        rec = stock_map.setdefault(code, {'concepts': [], 'industry': ''})
        if field == 'concepts':
            if val not in rec['concepts']:
                rec['concepts'].append(val)
        else:
            rec['industry'] = val

    for b in concepts:
        codes = fetch_board_cons(b['name'], 'concept')
        if codes:
            for c in codes:
                add(c, 'concepts', b['name'])
        time.sleep(0.3)
    if industries:
        for b in industries:
            codes = fetch_board_cons(b['name'], 'industry')
            if codes:
                for c in codes:
                    add(c, 'industry', b['name'])
            time.sleep(0.3)
    return stock_map


def fetch_fund_flow_rank() -> Optional[List[Dict]]:
    """板块资金流排名（行业，即时）。同花顺优先（东财 push2 常 502）。"""
    import akshare as ak
    df = _retry(ak.stock_fund_flow_industry_ths, symbol='即时')
    if df is None or df.empty:
        df = _retry(ak.stock_fund_flow_sector_rank_em, indicator='今日', sector_type='行业资金流')
    if df is None or df.empty:
        return None
    col_name = next((c for c in df.columns if c in ('行业', '名称', '板块名称')), None)
    col_net = next((c for c in df.columns if '净额' in c or '净流入' in c), None)
    col_chg = next((c for c in df.columns if '涨跌幅' in c), None)
    col_lead = next((c for c in df.columns if c == '领涨股'), None)
    rows = []
    for _, r in df.iterrows():
        rows.append({'name': str(r[col_name]) if col_name else '',
                     'net_flow': r[col_net] if col_net else None,
                     'change_pct': r[col_chg] if col_chg else None,
                     'lead_stock': str(r[col_lead]) if col_lead and not (isinstance(r[col_lead], float)) else ''})
    return rows


def sync_market_data(days: int = 10) -> Dict:
    """同步全部大盘/板块/概念数据。"""
    result = {}
    d = _dir()
    today = datetime.now()

    # 涨跌停家数（近 N 个交易日）
    limit_rows = []
    for i in range(days):
        dt = today - timedelta(days=i)
        ds = dt.strftime('%Y%m%d')
        zt = fetch_limit_pool(ds)
        dt_ = fetch_limit_down_pool(ds)
        if zt is None and dt_ is None:
            continue
        limit_rows.append({'date': ds, 'zt': zt or [], 'dt': dt_ or [],
                           'zt_count': len(zt or []), 'dt_count': len(dt_ or [])})
        time.sleep(0.5)
    if limit_rows:
        with open(os.path.join(d, 'limit_pool_history.json'), 'w', encoding='utf-8') as f:
            json.dump({'updated': datetime.now().strftime('%Y-%m-%d %H:%M:%S'), 'rows': limit_rows}, f, ensure_ascii=False)
    result['limit_pool_days'] = len(limit_rows)

    # 板块列表 + 个股概念映射
    boards = {'industry': fetch_board_names('industry'), 'concept': fetch_board_names('concept')}
    if boards['industry'] or boards['concept']:
        with open(os.path.join(d, 'boards.json'), 'w', encoding='utf-8') as f:
            json.dump({'updated': datetime.now().strftime('%Y-%m-%d %H:%M:%S'), 'boards': boards}, f, ensure_ascii=False)
    result['boards'] = {k: (len(v) if v else 0) for k, v in boards.items()}

    # 资金流
    ff = fetch_fund_flow_rank()
    if ff:
        with open(os.path.join(d, 'fund_flow_%s.json' % today.strftime('%Y%m%d')), 'w', encoding='utf-8') as f:
            json.dump({'date': today.strftime('%Y-%m-%d'), 'rows': ff}, f, ensure_ascii=False)
    result['fund_flow'] = len(ff or [])

    return result
