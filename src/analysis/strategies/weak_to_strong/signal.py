#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""弱转强策略信号检测。

纯函数：枚举「弱转强」信号日（今日 = 触发日）。

判定（对某交易日 i）：
  1. 前期强：近 win1_days 日涨停 >= win1_min 次，或近 win2_days 日涨停 >= win2_min 次；
  2. 已走弱：昨日(i-1)收绿线（阴线 close < open）；
  3. 转强触发：今日 open >= 昨收 x (1 + open_up_pct/100) 且 量比 >= vol_ratio；
  4. (exclude_yiziban) 今日开盘不是涨停价（否则买不进）。

前期涨停次数用于 ranking（score = 近 win2_days 日涨停次数）。
"""
from typing import List, Optional
import numpy as np

from ..base import StrategySignal
from .config import WeakToStrongConfig


def _series(history, attr):
    if history is None:
        return None
    return getattr(history, attr, None) if hasattr(history, attr) else None


def limit_up_pct_for_code(code):
    """按代码板块返回涨停近似阈值(%)。"""
    code = str(code).strip().zfill(6)
    if code.startswith(('30', '68')):
        return 19.5
    if code.startswith(('43', '83', '87', '88', '920')):
        return 29.5
    return 9.5


def is_limit_up(code, prev_close, close):
    """判定某日是否涨停（近似：涨幅达到阈值）。"""
    if prev_close is None or prev_close <= 0 or close is None or close <= 0:
        return False
    thr = limit_up_pct_for_code(code)
    return (close / prev_close - 1.0) * 100.0 >= thr


def _limit_up_flags(code, closes):
    """返回每日是否涨停的布尔数组（长度=len(closes)）。"""
    closes = np.asarray(closes, dtype=float)
    n = len(closes)
    flags = np.zeros(n, dtype=bool)
    prev = np.r_[np.nan, closes[:-1]]
    thr = limit_up_pct_for_code(code)
    with np.errstate(divide='ignore', invalid='ignore'):
        chg = (closes - prev) / np.where(prev == 0, np.nan, prev) * 100.0
    flags = chg >= thr
    return flags


def _count_limit_up(flags, end_idx, lookback):
    """[end_idx-lookback+1, end_idx] 内的涨停次数。"""
    if end_idx < 0:
        return 0
    start = max(0, end_idx - lookback + 1)
    return int(flags[start:end_idx + 1].sum())


def find_signals(code, history, config, restrict_recent=False, auction=None):
    """枚举所有弱转强信号日。signal_index = 触发日(今日)下标。"""
    if history is None or config is None:
        return []
    closes = _series(history, 'closes')
    opens = _series(history, 'opens')
    volumes = _series(history, 'volumes')
    dates = _series(history, 'dates') or []
    if closes is None or opens is None:
        return []
    closes = np.asarray(closes, dtype=float)
    opens = np.asarray(opens, dtype=float)
    volumes = np.asarray(volumes, dtype=float) if volumes is not None else np.ones_like(closes)
    n = len(closes)
    if n < config.min_history_days:
        return []

    flags = _limit_up_flags(code, closes)
    if config.volume_mode not in ("yesterday", "auction", "gap"):
        raise ValueError(config.volume_mode)
    va = config.vol_avg_days
    start = max(config.win2_days, config.win1_days, va + 1, config.min_history_days - 1)
    if restrict_recent:
        start = max(start, n - config.recent_days)
    idx = np.arange(start, n)
    counts = np.r_[0, flags.cumsum()]
    c5 = counts[idx] - counts[idx - config.win1_days]
    c10 = counts[idx] - counts[idx - config.win2_days]
    with np.errstate(invalid="ignore", divide="ignore"):
        gaps = (opens[idx] / closes[idx - 1] - 1) * 100
    mask = ((c5 >= config.win1_min) | (c10 >= config.win2_min)) & (gaps >= config.open_up_pct)
    if config.require_green_y:
        mask &= closes[idx - 1] < opens[idx - 1]
    if config.exclude_yiziban:
        mask &= gaps < limit_up_pct_for_code(code)
    signals = []
    for k in np.flatnonzero(mask):
        i = int(idx[k])
        if config.volume_mode == "auction":
            series = auction or getattr(history, "auction", {})
            samples = [series.get(d) for d in dates[i-va:i]]
            previous = [x for x in samples if x and x > 0]
            current = series.get(dates[i])
            if not current or len(previous) < 2 or not all(samples[-2:]):
                continue
            ratio = current / np.mean(previous)
        else:
            base = volumes[i-va-1:i-1].mean()
            ratio = volumes[i-1] / base if base > 0 else 0
        if config.volume_mode != "gap" and ratio < config.vol_ratio:
            continue
        signals.append(StrategySignal(
            code=code, signal_date=dates[i], signal_index=i, score=float(c10[k]),
            values=dict(limit_up_5d=int(c5[k]), limit_up_10d=int(c10[k]),
                        open_up_pct=round(float(gaps[k]), 3), vol_ratio=round(float(ratio), 3),
                        volume_mode=config.volume_mode, y_close=float(closes[i-1]),
                        y_open=float(opens[i-1]), today_open=float(opens[i]))))
    return signals
