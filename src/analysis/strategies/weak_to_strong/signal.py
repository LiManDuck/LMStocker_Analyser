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


def find_signals(code, history, config, restrict_recent=False):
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
    # 前 vol_avg_days 日均量（不含当日，避免前视）
    avg_vol = np.full(n, np.nan)
    va = config.vol_avg_days
    for i in range(va, n):
        avg_vol[i] = float(np.mean(volumes[i - va:i]))

    thr = limit_up_pct_for_code(code)
    signals: List[StrategySignal] = []
    for i in range(config.win2_days, n):
        if closes[i - 1] <= 0 or opens[i] <= 0:
            continue
        # 1. 前期强
        c5 = _count_limit_up(flags, i - 1, config.win1_days)     # 截至昨日 5 日
        c10 = _count_limit_up(flags, i - 1, config.win2_days)    # 截至昨日 10 日
        is_strong_recent = (c5 >= config.win1_min) or (c10 >= config.win2_min)
        if not is_strong_recent:
            continue
        # 2. 已走弱：昨日收绿线（阴线 close < open）
        if config.require_green_y:
            y_close, y_open = closes[i - 1], opens[i - 1]
            if not (y_close < y_open):
                continue
        # 3. 转强触发：高开 + 放量
        open_up = (opens[i] / closes[i - 1] - 1.0) * 100.0
        if open_up < config.open_up_pct:
            continue
        vol_ratio = 0.0
        if not np.isnan(avg_vol[i]) and avg_vol[i] > 0:
            vol_ratio = float(volumes[i] / avg_vol[i])
            if vol_ratio < config.vol_ratio:
                continue
        # 4. 剔除开盘即涨停（一字/开盘涨停，买不进）
        if config.exclude_yiziban:
            open_chg = (opens[i] / closes[i - 1] - 1.0) * 100.0
            if open_chg >= thr:
                continue
        # score = 近 win2_days 日涨停次数（用于排名，越多越强）
        score = float(c10)
        sig_date = dates[i] if i < len(dates) else str(i)
        signals.append(StrategySignal(
            code=code,
            signal_date=sig_date,
            signal_index=i,
            score=score,
            values={
                'limit_up_5d': float(c5),
                'limit_up_10d': float(c10),
                'open_up_pct': round(open_up, 2),
                'vol_ratio': round(vol_ratio, 2),
                'y_close': float(closes[i - 1]),
                'y_open': float(opens[i - 1]),
                'today_open': float(opens[i]),
                'today_close': float(closes[i]),
            },
        ))

    if restrict_recent and signals:
        signals = [s for s in signals if (n - 1 - s.signal_index) < config.recent_days]
    return signals
