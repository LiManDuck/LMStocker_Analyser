#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""1分钟级别行情数据下载与存储（进攻型分时策略用）。

数据源：东方财富（经 akshare stock_zh_a_hist_min_em）。
约束：东财 1 分钟历史仅约最近 5 个交易日；且有 IP 限流（短时间请求过多会被临时封禁）。

存储：cache/minute_<period>min/<code>.json
  {
    "code": "000001", "period": "1", "updated": "...",
    "days": {
      "2026-12-08": {"times": ["0930",...], "open": [...], "close": [...],
                     "high": [...], "low": [...], "volume": [...], "amount": [...]},
      ...
    }
  }
"""
import os
import json
import time
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional

logger = logging.getLogger(__name__)

CACHE_ROOT = 'cache'


def _cache_path(period: str, code: str) -> str:
    d = os.path.join(CACHE_ROOT, 'minute_%smin' % period)
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, '%s.json' % code)


def load_minute(code: str, period: str = '1') -> Optional[Dict]:
    p = _cache_path(period, code)
    if not os.path.exists(p):
        return None
    try:
        with open(p, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return None


def save_minute(code: str, period: str, payload: Dict):
    p = _cache_path(period, code)
    payload['updated'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    with open(p, 'w', encoding='utf-8') as f:
        json.dump(payload, f, ensure_ascii=False)


def _sina_symbol(code: str) -> str:
    """6位代码 -> 新浪符号(sh/sz/bj 前缀)。"""
    try:
        from config.stock_universe import symbol_for_code
        return symbol_for_code(code)
    except Exception:
        code = str(code).zfill(6)
        if code.startswith(('6', '68', '5')):
            return 'sh' + code
        return 'sz' + code


def fetch_stock_minute_sina(code: str, period: str = '1') -> Optional[Dict]:
    """新浪 1 分钟数据（约最近 9 个交易日），返回 {date: {times, open, close, high, low, volume, amount}}。"""
    import akshare as ak
    sym = _sina_symbol(code)
    df = ak.stock_zh_a_hist_min_sina(symbol=sym, period=period, adjust='')
    if df is None or len(df) == 0:
        return None
    days: Dict[str, Dict] = {}
    for _, r in df.iterrows():
        ts = str(r['day'])
        date = ts[:10]
        hhmm = ts[11:16].replace(':', '')
        rec = days.setdefault(date, {'times': [], 'open': [], 'close': [],
                                     'high': [], 'low': [], 'volume': [], 'amount': []})
        rec['times'].append(hhmm)
        rec['open'].append(float(r['open']))
        rec['close'].append(float(r['close']))
        rec['high'].append(float(r['high']))
        rec['low'].append(float(r['low']))
        rec['volume'].append(float(r['volume']))
        rec['amount'].append(float(r['amount']))
    return days


def fetch_stock_minute(code: str, period: str = '1', lookback_days: int = 10) -> Optional[Dict]:
    """抓单只股票分钟数据。优先新浪(约9日)，失败回退东财(约5日)。"""
    try:
        days = fetch_stock_minute_sina(code, period)
        if days:
            return days
    except Exception as e:
        msg = str(e)
        if '限流' in msg or 'RateLimit' in msg or '断开' in msg:
            raise
        logger.debug('sina %s fail: %s', code, e)
    # 回退东财
    import akshare as ak
    end = datetime.now()
    start = end - timedelta(days=lookback_days)
    try:
        df = ak.stock_zh_a_hist_min_em(
            symbol=code, period=period,
            start_date=start.strftime('%Y-%m-%d %H:%M:%S'),
            end_date=end.strftime('%Y-%m-%d %H:%M:%S'),
            adjust='')
    except Exception as e:
        msg = str(e)
        if '限流' in msg or 'RateLimit' in msg or '断开' in msg:
            raise
        logger.debug('fetch %s fail: %s', code, e)
        return None
    if df is None or len(df) == 0:
        return None
    days: Dict[str, Dict] = {}
    for _, r in df.iterrows():
        ts = str(r['时间'])
        date = ts[:10]
        hhmm = ts[11:16].replace(':', '')
        rec = days.setdefault(date, {'times': [], 'open': [], 'close': [],
                                     'high': [], 'low': [], 'volume': [], 'amount': []})
        rec['times'].append(hhmm)
        rec['open'].append(float(r['开盘']))
        rec['close'].append(float(r['收盘']))
        rec['high'].append(float(r['最高']))
        rec['low'].append(float(r['最低']))
        rec['volume'].append(float(r['成交量']))
        rec['amount'].append(float(r['成交额']))
    return days


def merge_days(old: Optional[Dict], new: Dict) -> Dict:
    """合并新旧数据（按日期）。"""
    old = old or {}
    old_days = old.get('days', {})
    old_days.update(new)
    old['days'] = old_days
    return old


def is_rate_limited(exc: Exception) -> bool:
    msg = str(exc)
    return ('限流' in msg) or ('RateLimit' in msg) or ('断开' in msg)


def download_codes(codes: List[str], period: str = '1', lookback_days: int = 10,
                   sleep: float = 3.0, rate_limit_sleep: float = 300.0,
                   max_retry: int = 4, force: bool = False,
                   progress_every: int = 20):
    """批量下载分钟数据（限流友好：串行 + 间隔 + 限流长休眠重试）。

    Returns: dict(ok=..., fail=..., skipped=..., rate_limited=...)
    """
    ok = fail = skipped = 0
    t0 = time.time()
    for idx, code in enumerate(codes, 1):
        if not force:
            existing = load_minute(code, period)
            if existing and existing.get('days'):
                skipped += 1
                if idx % progress_every == 0:
                    logger.info('  进度 %d/%d  ok=%d skip=%d fail=%d (%.0fs)',
                                idx, len(codes), ok, skipped, fail, time.time() - t0)
                continue
        attempt = 0
        while True:
            try:
                days = fetch_stock_minute(code, period, lookback_days)
                if days:
                    payload = load_minute(code, period) or {'code': code, 'period': period, 'days': {}}
                    payload = merge_days(payload, days)
                    save_minute(code, period, payload)
                    ok += 1
                else:
                    fail += 1
                break
            except Exception as e:
                if is_rate_limited(e) and attempt < max_retry:
                    attempt += 1
                    logger.warning('  限流，休眠 %.0fs 后重试(%d/%d) %s', rate_limit_sleep, attempt, max_retry, code)
                    time.sleep(rate_limit_sleep)
                    continue
                fail += 1
                break
        time.sleep(sleep)
        if idx % progress_every == 0:
            logger.info('  进度 %d/%d  ok=%d skip=%d fail=%d (%.0fs)',
                        idx, len(codes), ok, skipped, fail, time.time() - t0)
    return {'ok': ok, 'fail': fail, 'skipped': skipped,
            'elapsed': round(time.time() - t0, 1)}


def load_minute_days(code: str, period: str = '1') -> Optional[Dict[str, Dict]]:
    p = load_minute(code, period)
    return p.get('days') if p else None


def fetch_auction_volume(code: str) -> Optional[Dict]:
    """取当日 9:25 集合竞价成交量（盘前分时 9:25 那根），供弱转强策略实盘使用。

    返回 {date, auction_price, auction_volume, auction_amount}；竞价量仅当日可取，无历史。
    """
    import akshare as ak
    try:
        df = ak.stock_zh_a_hist_pre_min_em(symbol=code, start_time='09:15:00', end_time='09:26:00')
    except Exception as e:
        logger.warning('竞价量获取失败 %s: %s', code, e)
        return None
    if df is None or df.empty:
        return None
    # 找 09:25 那根（竞价撮合定盘的成交量）
    tcol = '时间' if '时间' in df.columns else df.columns[0]
    vcol = '成交量' if '成交量' in df.columns else df.columns[2]
    pcol = '收盘' if '收盘' in df.columns else df.columns[3]
    arow = None
    for _, r in df.iterrows():
        t = str(r[tcol])
        if '09:25' in t:
            arow = r
            break
    if arow is None and len(df):
        arow = df.iloc[-1]  # 兜底取最后一根(9:25)
    if arow is None:
        return None
    return {
        'date': datetime.now().strftime('%Y-%m-%d'),
        'auction_price': float(arow[pcol]),
        'auction_volume': float(arow[vcol]),
    }
