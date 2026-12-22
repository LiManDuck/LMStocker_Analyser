#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
深历史数据获取器（OHLCV 版）。

现有 async_data_fetcher 只取 ~30 个交易日，无法支撑"过去12个月"动量与"放量突破"
（需要成交量/最高/最低）的计算。本模块通过腾讯 fqkline 接口批量获取每只股票
至少请求 800 根日 K 的开/收/高/低/量，带磁盘缓存（cache/history_deep/，7 天过期）。

同时提供基准指数（默认沪深300 sh000300）的收盘价序列，用于"对大盘做基线"。
"""
import asyncio
import aiohttp
import numpy as np
import time
import json
import tempfile
import math
import os
import logging
import random
from collections import Counter
from dataclasses import dataclass, field
from typing import List, Dict, Optional
from datetime import datetime, date

import sys
sys.path.append(os.path.join(os.path.dirname(__file__), '..', '..'))
from config.stock_universe import symbol_for_code

logger = logging.getLogger(__name__)

CACHE_DIR = './cache/history_deep'
CACHE_EXPIRE_DAYS = 7
# 数据新鲜度：缓存最后一根 K 线落后今天超过该天数即视为过期（日线无频率限制，重取很便宜）
CACHE_MAX_LAG_DAYS = 2
DEFAULT_COUNT = 320  # 约15个月日K，覆盖12-1月/12-1周/52周/放量突破所需


@dataclass
class StockHistory:
    """单只股票的 OHLCV 历史。各数组等长、按时间旧→新排列。"""
    code: str
    closes: np.ndarray
    volumes: np.ndarray
    highs: np.ndarray
    lows: np.ndarray
    opens: np.ndarray
    dates: List[str] = field(default_factory=list)

    def __len__(self):
        return len(self.closes)


def _drop_intraday_partial(dates, arrays):
    """收盘前拉取会带一根「当天」的未完成日K；盘中构建站点时应丢弃，保证最后一根是完整交易日。

    规则：若最后一根日期 == 北京今天 且 当前北京时间 < 15:05（收盘+5分钟缓冲），则丢弃该根。
    16:00 日更时（>=15:05）保留完整当天日K。
    """
    if not dates:
        return dates, arrays
    try:
        from datetime import datetime, timezone, timedelta
        now_bj = datetime.now(timezone.utc) + timedelta(hours=8)
        today = now_bj.strftime('%Y-%m-%d')
        if str(dates[-1])[:10] == today and now_bj.strftime('%H:%M') < '15:05':
            return dates[:-1], [a[:-1] for a in arrays]
    except Exception:
        pass
    return dates, arrays


class DeepHistoryFetcher:
    """异步批量深历史获取器（OHLCV）。"""

    def __init__(self, max_concurrent: int = 20, count: int = DEFAULT_COUNT, force: bool = False,
                 *, stop_on_limit: bool = False):
        self.stop_on_limit = stop_on_limit
        self.blocked = False
        self.responses = Counter()
        self.max_concurrent = max_concurrent
        self.count = count
        # 日更、竞价和回测共享缓存，短窗口调用也要保留研究所需的长度。
        self.fetch_count = max(count, 800)
        self.force = force  # True=忽略缓存强制重取
        self.semaphore = None
        self.user_agents = [
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:121.0) Gecko/20100101 Firefox/121.0',
            'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.1 Safari/605.1.15',
        ]

    def _ua(self) -> str:
        return random.choice(self.user_agents)

    def _cache_path(self, symbol: str) -> str:
        return os.path.join(CACHE_DIR, f"{symbol}.json")

    def _load_cache(self, symbol: str, ignore_freshness: bool = False) -> Optional[StockHistory]:
        """读本地日线。ignore_freshness=True 用于“重拉失败后回退旧数据”。"""
        path = self._cache_path(symbol)
        if not os.path.exists(path):
            return None
        # force=True 强制忽略缓存重取；ignore_freshness=True 是「重拉失败回退旧数据」，不受 force 影响。
        if not ignore_freshness and self.force:
            return None
        try:
            if not ignore_freshness and time.time() - os.path.getmtime(path) > CACHE_EXPIRE_DAYS * 86400:
                return None
            with open(path, 'r', encoding='utf-8') as f:
                obj = json.load(f)
            closes = obj.get('closes', [])
            volumes = obj.get('volumes', [])
            highs = obj.get('highs', [])
            lows = obj.get('lows', [])
            opens = obj.get('opens', [])
            dates = obj.get('dates', [])
            # 数据新鲜度校验：最后一根 K 线过旧则视为缓存失效（否则日更会一直用旧行情）
            if not ignore_freshness and not self.force and dates:
                try:
                    from datetime import date as _date
                    lag = (datetime.now().date() - _date.fromisoformat(str(dates[-1])[:10])).days
                    if lag > CACHE_MAX_LAG_DAYS:
                        return None
                except Exception:
                    pass
            # 盘中：丢弃缓存里可能存在的「当天未完成日K」（保证最后一根是完整交易日）
            dates, (opens, closes, highs, lows, volumes) = _drop_intraday_partial(
                dates, (opens, closes, highs, lows, volumes))
            if not ignore_freshness and len(dates) < self.count and not obj.get("short"):
                return None
            if dates and all(len(a) == len(dates) for a in (opens, closes, highs, lows, volumes)) and dates == sorted(set(dates)):
                # 截断到本次请求的 count（取最近 self.count 根），避免不同 count 混用导致
                # 个股历史与基准长度不一致（如 800 根缓存被 320 根请求复用）
                return StockHistory(
                    code='', closes=np.array(closes[-self.count:], dtype=float),
                    volumes=np.array(volumes[-self.count:], dtype=float),
                    highs=np.array(highs[-self.count:], dtype=float),
                    lows=np.array(lows[-self.count:], dtype=float),
                    opens=np.array(opens[-self.count:], dtype=float),
                    dates=dates[-self.count:])
        except Exception:
            return None
        return None

    def _save_cache(self, symbol: str, dates, opens, closes, highs, lows, volumes):
        try:
            os.makedirs(CACHE_DIR, exist_ok=True)
            with tempfile.NamedTemporaryFile("w", dir=CACHE_DIR, delete=False) as f:
                json.dump({
                    'symbol': symbol, 'saved_at': datetime.now().isoformat(),
                    'dates': dates, 'opens': opens, 'closes': closes,
                    'highs': highs, 'lows': lows, 'volumes': volumes,
                    'short': len(closes) < self.fetch_count,
                }, f)
            os.replace(f.name, self._cache_path(symbol))
        except Exception as e:
            logger.debug(f"写缓存失败 {symbol}: {e}")

    async def _fetch_text(self, session: aiohttp.ClientSession, url: str,
                          max_retries: int = 3, timeout: int = 15) -> Optional[str]:
        headers = {'User-Agent': self._ua(), 'Referer': 'https://gu.qq.com/'}
        for attempt in range(max_retries):
            if self.blocked:
                return None
            try:
                async with session.get(url, headers=headers, timeout=timeout) as resp:
                    self.responses[resp.status] += 1
                    if self.stop_on_limit and resp.status in (401, 403, 429, 501):
                        self.blocked = True
                        return None
                    if resp.status == 200:
                        return await resp.text()
                    if attempt < max_retries - 1:
                        await asyncio.sleep(0.5 * (2 ** attempt))
            except Exception as e:
                self.responses[type(e).__name__] += 1
                logger.debug(f"请求失败 {url[:60]} (尝试{attempt+1}): {e}")
                if attempt < max_retries - 1:
                    await asyncio.sleep(0.5 * (2 ** attempt))
        return None

    def _parse_klines(self, text: str, symbol: str) -> Optional[tuple]:
        """解析腾讯K线文本，返回 (dates, opens, closes, highs, lows, volumes) 列表。"""
        if not text:
            return None
        payload = text
        if 'kline_dayqfq=' in payload:
            payload = payload.split('kline_dayqfq=', 1)[1]
        try:
            data = json.loads(payload)
        except Exception:
            return None
        # data['data'] 正常为 {symbol: {...}}；param error 时为 [] —— 容错
        d = data.get('data') if isinstance(data, dict) else None
        if not isinstance(d, dict):
            return None
        kdata = d.get(symbol, {})
        if not isinstance(kdata, dict):
            return None
        klines = kdata.get('qfqday') or kdata.get('day') or []
        if not klines:
            return None
        dates, opens, closes, highs, lows, volumes = [], [], [], [], [], []
        for row in klines:
            if len(row) < 6:
                continue
            try:
                day = datetime.strptime(str(row[0]), "%Y-%m-%d").date().isoformat()
                o, c, h, low = map(float, row[1:5])
                vol = float(row[5] or 0)
            except (ValueError, TypeError):
                continue
            if not all(map(math.isfinite, (o, c, h, low, vol))) or min(o, c, h, low) <= 0:
                continue
            if dates and day <= dates[-1]:
                return None
            dates.append(day)
            opens.append(o)
            closes.append(c)
            highs.append(h)
            lows.append(low)
            volumes.append(vol)
        if len(closes) < 60:
            return None
        dates, (opens, closes, highs, lows, volumes) = _drop_intraday_partial(
            dates, (opens, closes, highs, lows, volumes))
        if len(closes) < 60:
            return None
        return dates, opens, closes, highs, lows, volumes

    async def _fetch_one(self, session: aiohttp.ClientSession, code: str) -> Optional[StockHistory]:
        async with self.semaphore:
            if self.blocked:
                return None
            symbol = symbol_for_code(code)

            cached = self._load_cache(symbol)
            if cached is not None:
                cached.code = code
                return cached

            # 腾讯 fqkline param 为 6 段: symbol,type,start,end,count,fq；start/end 留空
            url = (f"https://web.ifzq.gtimg.cn/appstock/app/fqkline/get"
                   f"?param={symbol},day,,,{self.fetch_count},qfq&_var=kline_dayqfq")
            text = await self._fetch_text(session, url)
            if not self.blocked and (not text or 'kline_dayqfq=' not in text):
                # 指数等可能直接返回 JSON，再试一次不带 _var
                url2 = (f"https://web.ifzq.gtimg.cn/appstock/app/fqkline/get"
                        f"?param={symbol},day,,,{self.fetch_count},qfq")
                text = await self._fetch_text(session, url2)

            parsed = self._parse_klines(text, symbol)
            if parsed is None:
                self.responses['无有效日线'] += 1
                # 重拉失败 -> 回退本地旧数据，避免该股票本次直接缺失
                fallback = self._load_cache(symbol, ignore_freshness=True)
                if fallback is not None:
                    fallback.code = code
                return fallback
            dates, opens, closes, highs, lows, volumes = parsed
            self._save_cache(symbol, dates, opens, closes, highs, lows, volumes)
            return StockHistory(code=code, dates=dates[-self.count:],
                                **{name: np.asarray(values[-self.count:], dtype=float)
                                   for name, values in zip(("opens", "closes", "highs", "lows", "volumes"),
                                                           (opens, closes, highs, lows, volumes))})

    async def fetch_many(self, codes: List[str]) -> Dict[str, StockHistory]:
        """批量获取，返回 {code: StockHistory}。"""
        self.semaphore = asyncio.Semaphore(self.max_concurrent)
        codes = list(dict.fromkeys(codes))
        logger.info(f"深历史获取(OHLCV): {len(codes)} 只, 并发={self.max_concurrent}, count={self.count}")

        connector = aiohttp.TCPConnector(limit=self.max_concurrent * 2,
                                         limit_per_host=self.max_concurrent,
                                         ttl_dns_cache=300)
        timeout = aiohttp.ClientTimeout(total=60, connect=10, sock_read=15)
        result: Dict[str, StockHistory] = {}
        start = time.time()

        async with aiohttp.ClientSession(connector=connector, timeout=timeout) as session:
            tasks = [self._fetch_one(session, c) for c in codes]
            done = 0
            for code, hist in zip(codes, await asyncio.gather(*tasks)):
                done += 1
                if done % 200 == 0:
                    logger.info(f"  深历史进度: {done}/{len(codes)} (成功{len(result)})")
                if hist is not None:
                    result[code] = hist

        elapsed = time.time() - start
        logger.info(f"深历史获取完成: {len(result)}/{len(codes)} 只, 用时 {elapsed:.1f}s")
        return result

    async def fetch_benchmark(self, symbol: str = 'sh000300') -> Optional[np.ndarray]:
        """获取基准指数收盘价序列（默认沪深300）。symbol 已含市场前缀。"""
        async with aiohttp.ClientSession() as session:
            cached = self._load_cache(symbol)
            if cached is not None:
                return cached.closes
            url = (f"https://web.ifzq.gtimg.cn/appstock/app/fqkline/get"
                   f"?param={symbol},day,,,{self.fetch_count},qfq")
            text = await self._fetch_text(session, url)
            parsed = self._parse_klines(text, symbol)
            if parsed is None:
                fallback = self._load_cache(symbol, ignore_freshness=True)
                return fallback.closes if fallback else None
            dates, opens, closes, highs, lows, volumes = parsed
            self._save_cache(symbol, dates, opens, closes, highs, lows, volumes)
            return np.array(closes[-self.count:], dtype=float)


def cleanup_expired_cache():
    """清理 7 天前的深历史缓存。"""
    if not os.path.exists(CACHE_DIR):
        return
    removed = 0
    for f in os.listdir(CACHE_DIR):
        if not f.endswith('.json'):
            continue
        path = os.path.join(CACHE_DIR, f)
        try:
            if not ignore_freshness and time.time() - os.path.getmtime(path) > CACHE_EXPIRE_DAYS * 86400:
                os.remove(path)
                removed += 1
        except OSError:
            pass
    if removed:
        logger.info(f"清理过期深历史缓存: {removed} 个")


def fetch_deep_history_sync(codes: List[str], max_concurrent: int = 20,
                            count: int = DEFAULT_COUNT,
                            force: bool = False) -> Dict[str, StockHistory]:
    """同步包装：批量获取深历史(OHLCV)。"""
    fetcher = DeepHistoryFetcher(max_concurrent=max_concurrent, count=count, force=force)
    return asyncio.run(fetcher.fetch_many(codes))


def local_history(symbol, count=800):
    """显式离线读，不触发外部接口。"""
    return DeepHistoryFetcher(count=count)._load_cache(symbol, ignore_freshness=True)


def benchmark_series(symbol='sh000300', count=800, force=False, offline=False):
    """收盘价和日期来自同一份快照，禁止把停牌股按数组末端对齐。"""
    if not offline:
        asyncio.run(DeepHistoryFetcher(count=count, force=force).fetch_benchmark(symbol))
    hist = local_history(symbol, count)
    return dict(zip(hist.dates, hist.closes)) if hist else {}


def align_benchmark(history, by_date):
    if not by_date:
        return None
    return np.array([by_date.get(d, np.nan) for d in history.dates], dtype=float)


def fetch_benchmark_history_sync(symbol: str = 'sh000300',
                                 count: int = DEFAULT_COUNT) -> Optional[np.ndarray]:
    """同步包装：获取基准指数收盘价序列。"""
    fetcher = DeepHistoryFetcher(count=count)
    return asyncio.run(fetcher.fetch_benchmark(symbol))
