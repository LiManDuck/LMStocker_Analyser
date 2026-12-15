#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""进攻型分时策略 —— 信号检测 v2。

输入：单只股票分钟数据 {date: {times/open/close/high/low/volume}}。
对每个候选日 t，拼接最近 window_days 个交易日的分钟线，算强弱分；满足进攻型则产出信号。
"""
from typing import List, Optional, Dict
import numpy as np

from ..base import StrategySignal
from .config import OffensiveIntradayConfig
from .formula import window_score


def concat_window(minute_days, win_dates):
    closes, vols, highs, lows = [], [], [], []
    for d in win_dates:
        day = minute_days.get(d)
        if not day:
            return None, None, None, None
        times = day.get("times", [])
        if (len(times) < 230 or times[-1] != "1500" or times != sorted(set(times))
                or any(len(day.get(k, [])) != len(times) for k in ("close", "volume", "high", "low"))):
            return None, None, None, None
        if min(day["close"]) <= 0 or min(day["low"]) <= 0:
            return None, None, None, None
        closes.extend(day["close"])
        vols.extend(day["volume"])
        highs.extend(day["high"])
        lows.extend(day["low"])
    return closes, vols, highs, lows


def find_signals(code: str, minute_days: Dict, config: OffensiveIntradayConfig,
                 restrict_recent: bool = False) -> List[StrategySignal]:
    if not minute_days:
        return []
    dates = sorted(minute_days.keys())
    n = len(dates)
    wd = int(config.window_days)
    if n < wd:
        return []

    signals: List[StrategySignal] = []
    for t in range(wd - 1, n):
        win_dates = dates[t - wd + 1:t + 1]
        closes, vols, highs, lows = concat_window(minute_days, win_dates)
        if closes is None:
            continue
        times = [t for d in win_dates for t in minute_days[d]["times"]]
        boundaries = [i for i in range(1, len(times))
                      if times[i] < times[i-1] or times[i-1] < "1200" <= times[i]]
        w = window_score(closes, vols, highs, lows, config, boundaries)
        if not w.get('offensive'):
            continue
        w['window_dates'] = ','.join(win_dates)
        w['window_first_close'] = round(float(closes[0]), 2)
        w['window_last_close'] = round(float(closes[-1]), 2)
        w.pop('flags', None)  # numpy 数组不进 values
        signals.append(StrategySignal(
            code=code, signal_date=dates[t], signal_index=t,
            score=float(w.get('score', 0.0)), values=w))

    if restrict_recent and signals:
        signals = [s for s in signals if (n - 1 - s.signal_index) < int(config.recent_days)]
    return signals
