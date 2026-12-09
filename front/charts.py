#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""前端静态站点 —— 图表渲染（日K线 / 1分钟分时图）。"""
import os
from typing import Dict, Optional

import numpy as np

from src.visualization.candlestick import plot_candlestick


def _slice(arr, start, end):
    return np.asarray(arr, dtype=float)[start:end]


def kline_payload(hist, days: int = 120) -> Optional[Dict]:
    """生成前端 ECharts 用的日K JSON（dates/open/high/low/close/volume）。"""
    if hist is None:
        return None
    closes = np.asarray(hist.closes, dtype=float)
    n = len(closes)
    if n < 5:
        return None
    opens = np.asarray(hist.opens, dtype=float) if getattr(hist, 'opens', None) is not None else closes.copy()
    highs = np.asarray(hist.highs, dtype=float) if getattr(hist, 'highs', None) is not None else closes.copy()
    lows = np.asarray(hist.lows, dtype=float) if getattr(hist, 'lows', None) is not None else closes.copy()
    vols = np.asarray(hist.volumes, dtype=float) if getattr(hist, 'volumes', None) is not None else np.ones(n)
    dates = list(getattr(hist, 'dates', None) or [])
    start = max(0, n - max(days, 30))
    sl = slice(start, n)
    return {
        'dates': [str(d) for d in dates[sl]],
        'open': [round(float(x), 3) for x in opens[sl]],
        'high': [round(float(x), 3) for x in highs[sl]],
        'low': [round(float(x), 3) for x in lows[sl]],
        'close': [round(float(x), 3) for x in closes[sl]],
        'volume': [round(float(x), 0) for x in vols[sl]],
    }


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
