#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""tiger_capture 策略信号检测（底部两次涨停，v2 修正版）。

纯函数：依据 TigerCaptureConfig 在整段历史上枚举所有"底部两次涨停"信号(B日)。

形态：
    A = 第一次涨停日：当日涨幅 >= 涨停阈值（按代码板块判定 10%/20%/30%）
    B = 第二次涨停日：同上
    间隔: min_interval_days <= B - A <= max_interval_days
    洗盘: A->B 间任一日最低价 >= A 当日开盘价 x (1 - break_tolerance_pct/100)
    防二波: A->B 间最高价 <= A 当日最高价 x (1 + mid_high_tolerance_pct/100)
    量要求: B 当日成交量 >= A 当日成交量 x retest_volume_mult

信号触发日 = B；score = B 日涨幅(%)。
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
    highs = _series(history, 'highs')
    opens = _series(history, 'opens')
    volumes = _series(history, 'volumes')
    dates = _series(history, 'dates') or []
    if closes is None or lows is None:
        return []
    closes = np.asarray(closes, dtype=float)
    lows = np.asarray(lows, dtype=float)
    highs = np.asarray(highs, dtype=float) if highs is not None else closes.copy()
    opens = np.asarray(opens, dtype=float) if opens is not None else closes.copy()
    volumes = np.asarray(volumes, dtype=float) if volumes is not None else np.ones_like(closes)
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
    mid_tol = config.mid_high_tolerance_pct / 100.0
    signals: List[StrategySignal] = []

    for bi in range(1, len(lim)):
        b = lim[bi]
        if b + 1 < config.min_history_days:
            continue
        chosen_a = -1
        for ai in range(bi - 1, -1, -1):
            a = lim[ai]
            if a < config.sideways_lookback:
                continue
            interval = b - a
            if interval > config.max_interval_days:
                break  # 更早的 a 只会更远，无需继续
            if interval < config.min_interval_days:
                continue  # 间隔太近，继续往前找
            seg = lows[a + 1:b]
            if seg.size == 0:
                continue
            # 洗盘：最低价不破 A 开盘价超过 break_tolerance_pct 个点
            if float(np.min(seg)) < opens[a] * (1.0 - tol):
                continue
            # 防二波：中间最高点不高于 A 最高价超过 mid_high_tolerance_pct 个点
            seg_h = highs[a + 1:b]
            if seg_h.size and highs[a] > 0:
                if float(np.max(seg_h)) > highs[a] * (1.0 + mid_tol):
                    continue
            # 中间破首板次数（v4）：超过 A 最高价的天数 <= max(3, 间隔/4)
            if seg_h.size and highs[a] > 0:
                test_prices = closes[a+1:b] if config.count_close_only else seg_h
                break_high_days = int(np.sum(test_prices > highs[a]))
                max_break_days = max(3, int(interval / 4))
                if break_high_days > max_break_days:
                    continue
            # 量要求：B 量 >= A 量 x retest_volume_mult
            if volumes[a] > 0 and volumes[b] < volumes[a] * config.retest_volume_mult:
                continue
            # 横盘前提：A 前 sideways_lookback 个交易日处于横盘（波动不超过 sideways_range_pct）
            if config.sideways_lookback > 0 and a >= config.sideways_lookback:
                win = closes[a - config.sideways_lookback:a]
                if len(win) > 1 and float(np.min(win)) > 0:
                    rng = (float(np.max(win)) - float(np.min(win))) / float(np.min(win)) * 100.0
                    if rng > config.sideways_range_pct:
                        continue
            if config.confirm_breakout and (closes[b] <= highs[a] or volumes[a+1:b].mean() >= volumes[a]):
                continue
            chosen_a = a
            break  # 取最近一个满足条件的 A

        if chosen_a < 0:
            continue

        a = chosen_a
        seg = lows[a + 1:b]
        seg_h = highs[a + 1:b]
        min_low = float(np.min(seg)) if seg.size else float(opens[a])
        max_high = float(np.max(seg_h)) if seg_h.size else float(highs[a])
        test_prices = closes[a+1:b] if config.count_close_only else seg_h
        break_high_days = int(np.sum(test_prices > highs[a])) if (seg_h.size and highs[a] > 0) else 0
        break_pct = (opens[a] - min_low) / opens[a] * 100.0 if opens[a] > 0 else 0.0
        mid_high_pct = (max_high - highs[a]) / highs[a] * 100.0 if highs[a] > 0 else 0.0
        vol_ratio = (volumes[b] / volumes[a]) if volumes[a] > 0 else 0.0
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
                'a_high': float(highs[a]),
                'a_change': round(a_change, 2),
                'b_index': float(b),
                'b_date': (dates[b] if b < len(dates) else str(b)),
                'b_close': float(closes[b]),
                'b_change': round(b_change, 2),
                'interval': float(b - a),
                'min_low': round(min_low, 4),
                'break_pct': round(break_pct, 2),
                'max_high': round(max_high, 4),
                'mid_high_pct': round(mid_high_pct, 2),
                'break_high_days': int(break_high_days),
                'vol_ratio': round(vol_ratio, 2),
            },
        ))

    if restrict_recent and signals:
        signals = [s for s in signals if (n - 1 - s.signal_index) < config.recent_days]
    return signals

