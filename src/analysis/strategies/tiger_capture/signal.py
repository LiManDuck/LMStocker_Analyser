#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""tiger_capture 策略信号检测（底部两次涨停）。

纯函数：依据 TigerCaptureConfig 在整段历史上枚举所有"底部两次涨停"信号(B日)。

形态：
    A = 第一次涨停日：当日涨幅 >= 涨停阈值（按代码板块判定 10%/20%/30%）
    B = 第二次涨停日：同上
    间隔: min_interval_days <= B - A <= max_interval_days
    洗盘: A→B 间任一日最低价 >= A 当日开盘价 × (1 - break_tolerance_pct/100)

信号触发日 = B；score = B 日涨幅(%)。无任何成交量要求（用户明确取消量的要求）。
"""
from typing import List, Optional
import numpy as np

from ..base import StrategySignal
from .config import TigerCaptureConfig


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
    if prev_close is None or prev_close <= 0 or close is None:
        return False
    thr = limit_up_pct_for_code(code)
    return (close / prev_close - 1.0) * 100.0 >= thr


def _limit_up_indices(code, closes):
    """返回所有涨停日下标（不含第 0 日，因无前收）。"""
    n = len(closes)
    out = []
    for i in range(1, n):
        if closes[i - 1] > 0 and is_limit_up(code, closes[i - 1], closes[i]):
            out.append(i)
    return out


def find_signals(code, history, config, restrict_recent=False):
    """枚举所有"底部两次涨停"信号。signal_index = B 日下标。"""
    if history is None or config is None:
        return []
    closes = _series(history, 'closes')
    lows = _series(history, 'lows')
    opens = _series(history, 'opens')
    dates = _series(history, 'dates') or []
    if closes is None or lows is None:
        return []
    closes = np.asarray(closes, dtype=float)
    lows = np.asarray(lows, dtype=float)
    opens = np.asarray(opens, dtype=float) if opens is not None else closes.copy()
    n = len(closes)
    if n < config.min_history_days:
        return []

    lim = _limit_up_indices(code, closes)
    if len(lim) < 2:
        return []

    prev_close = np.r_[np.nan, closes[:-1]]
    with np.errstate(divide='ignore', invalid='ignore'):
        chg_pct = (closes - prev_close) / np.where(prev_close == 0, np.nan, prev_close) * 100.0

    tol = config.break_tolerance_pct / 100.0
    signals: List[StrategySignal] = []

    for bi in range(1, len(lim)):
        b = lim[bi]
        chosen_a = -1
        for ai in range(bi - 1, -1, -1):
            a = lim[ai]
            interval = b - a
            if interval > config.max_interval_days:
                break  # 更早的 a 只会更远，无需继续
            if interval < config.min_interval_days:
                continue  # 间隔太近，继续往前找
            seg = lows[a + 1:b]
            if seg.size == 0:
                continue
            if float(np.min(seg)) < opens[a] * (1.0 - tol):
                continue  # 破位超过允许阈值
            chosen_a = a
            break  # 取最近一个满足条件的 A

        if chosen_a < 0:
            continue

        a = chosen_a
        seg = lows[a + 1:b]
        min_low = float(np.min(seg)) if seg.size else float(opens[a])
        break_pct = (opens[a] - min_low) / opens[a] * 100.0 if opens[a] > 0 else 0.0
        b_change = float(chg_pct[b]) if not np.isnan(chg_pct[b]) else 0.0
        a_change = float(chg_pct[a]) if not np.isnan(chg_pct[a]) else 0.0

        signals.append(StrategySignal(
            code=code,
            signal_date=(dates[b] if b < len(dates) else str(b)),
            signal_index=b,
            score=b_change,
            values={
                'a_index': float(a),
                'a_date': (dates[a] if a < len(dates) else str(a)),
                'a_open': float(opens[a]),
                'a_close': float(closes[a]),
                'a_change': round(a_change, 2),
                'b_index': float(b),
                'b_close': float(closes[b]),
                'b_change': round(b_change, 2),
                'interval': float(b - a),
                'min_low': round(min_low, 4),
                'break_pct': round(break_pct, 2),
            },
        ))

    if restrict_recent and signals:
        signals = [s for s in signals if (n - 1 - s.signal_index) < config.recent_days]
    return signals
