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
import math
import time
import logging
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional
from zoneinfo import ZoneInfo

logger = logging.getLogger(__name__)

CACHE_DIR = 'cache/market'


def _dir():
    os.makedirs(CACHE_DIR, exist_ok=True)
    return CACHE_DIR


def _call_with_timeout(fn, *a, timeout: float = 25.0, **kw):
    """在 daemon 线程里调用 fn，超过 timeout 秒直接放弃（避免 akshare/requests 永久阻塞）。"""
    import threading
    box = {}

    def _target():
        try:
            box['v'] = fn(*a, **kw)
        except Exception as e:
            box['e'] = e

    t = threading.Thread(target=_target, daemon=True)
    t.start()
    t.join(timeout)
    if t.is_alive():
        logger.warning('%s 调用超时 %.0fs，放弃本次调用', getattr(fn, '__name__', fn), timeout)
        return None
    if 'e' in box:
        raise box['e']
    return box.get('v')


def _retry(fn, *a, tries=3, sleep=4, timeout: float = 45.0, **kw):
    for i in range(tries):
        try:
            return _call_with_timeout(fn, *a, timeout=timeout, **kw)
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


def fetch_index_daily(symbol: str = 'sh000300', count: int = 30) -> Optional[List[Dict]]:
    """指数日线（用于大盘 K 线）：date/open/high/low/close/volume/amount。

    数据源：东财 index_zh_daily_em（含成交额，偶发限流）→ 回退新浪 index_zh_daily_sina（无成交额）。
    """
    import akshare as ak

    def _row(r, has_amount):
        def f(k):
            try:
                return round(float(r[k]), 2)
            except Exception:
                return None
        out = {
            'date': str(r['date'])[:10],
            'open': f('open'), 'high': f('high'), 'low': f('low'), 'close': f('close'),
            'volume': f('volume'),
            'amount': round(float(r['amount']), 0) if has_amount and r.get('amount') is not None else None,
        }
        return out

    df = _retry(ak.index_zh_daily_em, symbol=symbol, tries=2, sleep=2, timeout=15)
    if df is not None and not df.empty:
        d = df.tail(count)
        has_amount = 'amount' in df.columns
        return [_row(r, has_amount) for _, r in d.iterrows()]
    df = _retry(ak.index_zh_daily_sina, symbol=symbol, tries=2, sleep=2, timeout=15)
    if df is not None and not df.empty:
        d = df.tail(count)
        return [_row(r, False) for _, r in d.iterrows()]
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


CONCEPT_PERIODS = ['即时', '3日排行', '5日排行', '10日排行', '20日排行']


def _number(value):
    """即时为数值，多日涨幅可能为 '10.87%'。统一保留百分点。"""
    try:
        number = float(str(value).strip().rstrip('%％').replace(',', ''))
    except (TypeError, ValueError):
        return None
    return round(number, 2) if math.isfinite(number) else None


def fetch_concept_rank_ths(symbol: str = '即时') -> Optional[List[Dict]]:
    """同花顺概念资金流表。取概念自身涨幅，不取领涨股涨幅。

    symbol: 即时 / 3日排行 / 5日排行 / 10日排行 / 20日排行
    """
    import akshare as ak
    df = _retry(ak.stock_fund_flow_concept_ths, symbol=symbol, tries=4, sleep=3)
    if df is None or df.empty:
        return None
    def _find(*keys):
        for k in keys:
            for c in df.columns:
                if k in str(c):
                    return c
        return None
    c_name = _find('概念名称', '概念', '行业', '名称')
    c_chg = next((c for c in df.columns if '涨跌幅' in c and '领涨股' not in c), None)
    c_net = _find('净额', '净流入')
    c_in = _find('流入资金')
    c_lead = '领涨股' if '领涨股' in df.columns else None
    if not c_name or not c_chg:
        logger.warning('同花顺 %s 缺少概念名称或涨幅列', symbol)
        return None
    rows = []
    for _, r in df.iterrows():
        name = str(r[c_name]).strip()
        if name in ('', 'nan', 'None'):
            continue
        rows.append({'name': name,
                     'change_pct': _number(r[c_chg]), 'net_flow': _number(r.get(c_net)),
                     'inflow': _number(r.get(c_in)),
                     'lead_stock': str(r[c_lead]) if c_lead and str(r[c_lead]) not in ('nan', 'None') else ''})
    return rows if any(row['change_pct'] is not None for row in rows) else None


def fetch_concept_rank_periods() -> Optional[Dict[str, List[Dict]]]:
    """多周期概念排行（即时/3日/5日/10日/20日）。"""
    out = {}
    for sym in CONCEPT_PERIODS:
        rows = fetch_concept_rank_ths(sym)
        if rows:
            out[sym] = rows
    return out or None


def compute_market_amount_ths() -> Optional[float]:
    """用同花顺行业资金流（流入+流出之和）估算全市场成交额（元）。"""
    import akshare as ak
    df = _retry(ak.stock_fund_flow_industry_ths, symbol='即时', tries=3, sleep=3)
    if df is None or df.empty:
        return None
    cin = next((c for c in df.columns if '流入资金' in str(c)), None)
    cout = next((c for c in df.columns if '流出资金' in str(c)), None)
    if not cin or not cout:
        return None
    total_yi = 0.0
    for _, r in df.iterrows():
        try:
            total_yi += float(r[cin]) + float(r[cout])
        except Exception:
            pass
    # 同花顺资金流单位=亿
    return round(total_yi * 1e8, 0) if total_yi > 0 else None


def sync_market_data(days: int = 10) -> Dict:
    """同步全部大盘/板块/概念数据。"""
    result = {}
    d = _dir()
    today = datetime.now()

    # 涨跌停家数（近 N 个交易日，**增量合并**：保留历史行，仅补缺失日期）
    hist_path = os.path.join(d, 'limit_pool_history.json')
    old_rows = {}
    if os.path.exists(hist_path):
        try:
            for r in (json.load(open(hist_path, encoding='utf-8')).get('rows') or []):
                old_rows[str(r['date'])] = r
        except Exception:
            old_rows = {}
    fetched = 0
    for i in range(days):
        ds = (today - timedelta(days=i)).strftime('%Y%m%d')
        if ds in old_rows:      # 已有 -> 跳过（增量；非交易日返回空也会缓存）
            continue
        zt = fetch_limit_pool(ds)
        dt_ = fetch_limit_down_pool(ds)
        fetched += 1
        old_rows[ds] = {'date': ds, 'zt': zt or [], 'dt': dt_ or [],
                        'zt_count': len(zt or []), 'dt_count': len(dt_ or [])}
        time.sleep(0.5)
    all_rows = [old_rows[k] for k in sorted(old_rows.keys())]
    if all_rows:
        with open(hist_path, 'w', encoding='utf-8') as f:
            json.dump({'updated': datetime.now().strftime('%Y-%m-%d %H:%M:%S'), 'rows': all_rows}, f, ensure_ascii=False)
    result['limit_pool_days'] = len(all_rows)
    result['limit_pool_fetched'] = fetched

    # 板块列表 + 个股概念映射
    boards = {'industry': fetch_board_names('industry'), 'concept': fetch_board_names('concept')}
    if boards['industry'] or boards['concept']:
        with open(os.path.join(d, 'boards.json'), 'w', encoding='utf-8') as f:
            json.dump({'updated': datetime.now().strftime('%Y-%m-%d %H:%M:%S'), 'boards': boards}, f, ensure_ascii=False)
    result['boards'] = {k: (len(v) if v else 0) for k, v in boards.items()}

    # 资金流（行业）
    ff = fetch_fund_flow_rank()
    if ff:
        with open(os.path.join(d, 'fund_flow_%s.json' % today.strftime('%Y%m%d')), 'w', encoding='utf-8') as f:
            json.dump({'date': today.strftime('%Y-%m-%d'), 'rows': ff}, f, ensure_ascii=False)
    result['fund_flow'] = len(ff or [])

    # 分页表没有交易日。只保存收盘后的采集时间，构建时另对指数收盘日。
    captured = datetime.now(ZoneInfo('Asia/Shanghai'))
    periods = {}
    if captured.strftime('%H%M') >= '1505' or captured.weekday() >= 5:
        from src.analysis.factor_report import write_json
        periods = fetch_concept_rank_periods() or {}
        if periods.get('即时'):
            write_json(Path(d) / f'concept_rank_{captured:%Y%m%d}.json', {
                'date': captured.date().isoformat(), 'captured_at': captured.isoformat(timespec='seconds'),
                'rows': periods['即时'], 'periods': periods})
        else:
            logger.warning('同花顺即时概念榜不可用，保留已有快照')
    else:
        logger.info('盘中不写收盘概念快照')
    result['concept_rank'] = len((periods.get('即时') or []))

    # 全市场成交额（同花顺行业资金流求和，补齐东财缺失）
    amt = compute_market_amount_ths()
    if amt:
        p = os.path.join(d, 'amount_history.json')
        hist = {}
        if os.path.exists(p):
            try:
                hist = json.load(open(p, encoding='utf-8')).get('rows') or {}
            except Exception:
                hist = {}
        hist[today.strftime('%Y-%m-%d')] = amt
        with open(p, 'w', encoding='utf-8') as f:
            json.dump({'rows': hist}, f, ensure_ascii=False)
    result['market_amount'] = amt

    return result
