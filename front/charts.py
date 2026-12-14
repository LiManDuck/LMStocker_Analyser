#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""前端静态站点 —— 图表渲染（日K线 / 1分钟分时图）。"""
import os
from typing import Dict, Optional

import numpy as np

from src.visualization.candlestick import plot_candlestick


def _slice(arr, start, end):
    return np.asarray(arr, dtype=float)[start:end]


def kline_payload(hist, days: int = 120, ma_periods=None) -> Optional[Dict]:
    """生成前端 ECharts 用的日K JSON（dates/open/high/low/close/volume）。

    ma_periods: 需要额外下发的均线周期（如 (10, 20, 250)），基于**完整历史**计算后再切片，
    因此即使只显示最近 120 天，也能画出 MA250 这类长周期轨道。
    """
    if hist is None:
        return None
    closes = np.asarray(hist.closes, dtype=float)
    n = len(closes)
    if n < 5:
        return None
    start = max(0, n - max(days, 30))
    return _payload_from_slice(hist, start, n, ma_periods=ma_periods)


def _payload_from_slice(hist, start: int, end: int, ma_periods=None) -> Optional[Dict]:
    """按下标 [start,end) 截取日K payload；MA 用完整历史计算后再截取。"""
    closes = np.asarray(hist.closes, dtype=float)
    n = len(closes)
    if n < 5:
        return None
    opens = np.asarray(hist.opens, dtype=float) if getattr(hist, 'opens', None) is not None else closes.copy()
    highs = np.asarray(hist.highs, dtype=float) if getattr(hist, 'highs', None) is not None else closes.copy()
    lows = np.asarray(hist.lows, dtype=float) if getattr(hist, 'lows', None) is not None else closes.copy()
    vols = np.asarray(hist.volumes, dtype=float) if getattr(hist, 'volumes', None) is not None else np.ones(n)
    dates = list(getattr(hist, 'dates', None) or [])
    start = max(0, min(start, n))
    end = max(start, min(end, n))
    sl = slice(start, end)
    payload = {
        'dates': [str(d) for d in dates[sl]],
        'open': [round(float(x), 3) for x in opens[sl]],
        'high': [round(float(x), 3) for x in highs[sl]],
        'low': [round(float(x), 3) for x in lows[sl]],
        'close': [round(float(x), 3) for x in closes[sl]],
        'volume': [round(float(x), 0) for x in vols[sl]],
    }
    if ma_periods:
        ma = {}
        for p in ma_periods:
            if p <= 0:
                continue
            arr = np.full(n, np.nan)
            if n >= p:
                csum = np.cumsum(np.r_[0.0, closes])
                arr[p - 1:] = (csum[p:] - csum[:-p]) / p
            ma[str(p)] = [None if not np.isfinite(v) else round(float(v), 3) for v in arr[sl]]
        payload['ma'] = ma
    return payload


def kline_window_payload(hist, start_date: str, end_date: str, pad_before: int = 20,
                         pad_after: int = 10, ma_periods=None) -> Optional[Dict]:
    """按交易日期截取窗口（回测买卖点 K 线用）。"""
    if hist is None:
        return None
    dates = list(getattr(hist, 'dates', None) or [])
    n = len(dates)
    if n == 0:
        return None

    def _bidx(d):
        lo, hi = 0, n
        while lo < hi:
            mid = (lo + hi) // 2
            if dates[mid] < d:
                lo = mid + 1
            else:
                hi = mid
        return lo

    start_i = max(0, _bidx(str(start_date)[:10]) - pad_before) if start_date else 0
    end_i = min(n, _bidx(str(end_date)[:10]) + pad_after + 1) if end_date else n
    if start_i >= end_i:
        start_i = max(0, n - 60)
        end_i = n
    return _payload_from_slice(hist, start_i, end_i, ma_periods=ma_periods)


def intraday_payload(day: Dict, date: str) -> Optional[Dict]:
    """生成前端 ECharts 用的某日 1 分钟分时 JSON。"""
    if not day:
        return None
    times = list(day.get('times') or [])
    closes = [float(x) for x in (day.get('close') or [])]
    if len(times) < 5 or len(closes) < 5:
        return None
    opens = [float(x) for x in (day.get('open') or [])] or closes
    highs = [float(x) for x in (day.get('high') or [])] or closes
    lows = [float(x) for x in (day.get('low') or [])] or closes
    opens = [o if o > 0 else c for o, c in zip(opens, closes)]
    return {
        'date': date,
        'times': [t for t in times],
        'open': [round(float(x), 3) for x in opens],
        'high': [round(float(x), 3) for x in highs],
        'low': [round(float(x), 3) for x in lows],
        'close': [round(float(x), 3) for x in closes],
    }


def render_kline(code: str, name: str, hist, out_png: str, days: int = 120,
                 title_suffix: str = '', markers=None, ma_lines=(5, 20)) -> bool:
    """渲染个股最近 N 个交易日的日K线，保存为 PNG。"""
    if hist is None:
        return False
    closes = np.asarray(hist.closes, dtype=float)
    n = len(closes)
    if n < 5:
        return False
    opens = np.asarray(hist.opens, dtype=float) if getattr(hist, 'opens', None) is not None else closes.copy()
    highs = np.asarray(hist.highs, dtype=float) if getattr(hist, 'highs', None) is not None else closes.copy()
    lows = np.asarray(hist.lows, dtype=float) if getattr(hist, 'lows', None) is not None else closes.copy()
    vols = np.asarray(hist.volumes, dtype=float) if getattr(hist, 'volumes', None) is not None else np.ones(n)
    dates = list(getattr(hist, 'dates', None) or [])
    start = max(0, n - max(days, 30))
    sl = slice(start, n)
    title = '%s %s%s' % (code, name or '', ('  ' + title_suffix) if title_suffix else '')
    os.makedirs(os.path.dirname(out_png), exist_ok=True)
    try:
        plot_candlestick(dates[sl], opens[sl], highs[sl], lows[sl], closes[sl], vols[sl],
                         title=title, markers=markers, out_path=out_png,
                         ma_lines=list(ma_lines), figsize=(10, 4.4))
        return os.path.exists(out_png)
    except Exception as e:
        print('   kline fail %s: %s' % (code, e))
        return False


def render_intraday(code: str, name: str, date: str, day: Dict, out_png: str,
                    markers=None) -> bool:
    """渲染某日 1 分钟分时图。day: {times, open, close, high, low, volume}。"""
    if not day:
        return False
    times = list(day.get('times') or [])
    closes = [float(x) for x in (day.get('close') or [])]
    if len(times) < 5 or len(closes) < 5:
        return False
    opens = [float(x) for x in (day.get('open') or [])] or closes
    highs = [float(x) for x in (day.get('high') or [])] or closes
    lows = [float(x) for x in (day.get('low') or [])] or closes
    vols = [float(x) for x in (day.get('volume') or [])] or [1.0] * len(closes)
    # 首根常为 open=0，用 close 兜底
    opens = [o if o > 0 else c for o, c in zip(opens, closes)]
    labels = ['%s %s:%s' % (date[5:], t[:2], t[2:]) for t in times]
    title = '%s %s  分时 %s' % (code, name or '', date)
    os.makedirs(os.path.dirname(out_png), exist_ok=True)
    try:
        plot_candlestick(labels, opens, highs, lows, closes, vols,
                         title=title, markers=markers, out_path=out_png,
                         ma_lines=[], figsize=(10, 3.8))
        return os.path.exists(out_png)
    except Exception as e:
        print('   intraday fail %s %s: %s' % (code, date, e))
        return False
