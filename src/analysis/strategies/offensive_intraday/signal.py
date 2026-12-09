#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""进攻型分时策略 —— 信号检测。

输入：单只股票的分钟数据 {date: {"close": [...], ...}}（升序或乱序均可，内部排序）。
对每个候选日 t，取窗口 [t-window_days+1, t] 的分钟数据，逐日算进攻型分时，
再按 window_strength 汇总；满足进攻型门槛则产生信号（信号日=t，次日开盘买入）。

本策略只依赖分钟数据做「信号检测」；买入/卖出价格由日线数据提供（见 backtest.py）。
"""
from typing import List, Optional, Dict
import numpy as np

from ..base import StrategySignal
from .config import OffensiveIntradayConfig
from .formula import day_offensive, window_strength


def _closes(minute_day: Dict) -> np.ndarray:
    if not minute_day:
        return np.array([])
    c = minute_day.get('close')
    if c is None:
        return np.array([])
    arr = np.asarray(c, dtype=float)
    return arr[arr > 0]


def find_signals(code: str, minute_days: Dict, config: OffensiveIntradayConfig,
                 restrict_recent: bool = False) -> List[StrategySignal]:
    """枚举窗口内满足进攻型分时的信号日。"""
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
        day_offs = []
        ok = True
        for d in win_dates:
            closes = _closes(minute_days.get(d, {}))
            if len(closes) < 2:
                ok = False
                break
            day_offs.append(day_offensive(closes, config.pulse_min_pct, config.reversal_pct, date=d))
        if not ok or not day_offs:
            continue
        w = window_strength(day_offs, config)
        if not w.get('offensive'):
            continue
        # 窗口内首日首分钟 -> 末日末分钟的涨幅（辅助展示）
        try:
            first_c = float(_closes(minute_days.get(win_dates[0], {}))[0])
            last_c = float(_closes(minute_days.get(win_dates[-1], {}))[-1])
            w['window_ret_pct'] = round((last_c / first_c - 1.0) * 100.0, 2) if first_c > 0 else 0.0
        except Exception:
            w['window_ret_pct'] = 0.0
        w['window_dates'] = ','.join(win_dates)
        signals.append(StrategySignal(
            code=code,
            signal_date=dates[t],
            signal_index=t,
            score=float(w.get('score', 0.0)),
            values=w,
        ))

    if restrict_recent and signals:
        signals = [s for s in signals if (n - 1 - s.signal_index) < int(config.recent_days)]
    return signals
