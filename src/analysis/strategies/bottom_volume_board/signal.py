#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""底部爆量涨停首板 + 量能不萎缩 + 震荡 —— 信号检测（按首板枚举，高效）。

对每个「首板」(当日涨停、前一日不涨停) sb：
  1. 爆量：vol[sb] >= 前 vol_avg_days 日均量 x vol_mult；
  2. 底部：首板前收盘处于前 bottom_lookback 日区间的位置 <= bottom_pos_max；
  3. 向前扫描 i = sb+min_days_after .. sb+max_days_after：
     - 不连板（出现连板即 break，之后不可能满足）；
     - 不破首板开盘价（跌破即 break）；
     - 平均量不萎缩 >= vol_sustain x 前均量；
     - 最大涨幅 <= max_gain_pct；
     - 当日涨幅在 [min_gain_pct, max_gain_pct]；
     - 股价 < price_max。
"""
from typing import List
import numpy as np

from ..base import StrategySignal
from .config import BottomVolumeConfig


def limit_up_pct_for_code(code):
    code = str(code).strip().zfill(6)
    if code.startswith(('30', '68')):
        return 19.5
    if code.startswith(('43', '83', '87', '88', '920')):
        return 29.5
    return 9.5


def _limit_up_mask(closes, code):
    n = len(closes)
    m = np.zeros(n, dtype=bool)
    thr = limit_up_pct_for_code(code)
    for i in range(1, n):
        if closes[i - 1] > 0:
            m[i] = (closes[i] / closes[i - 1] - 1.0) * 100.0 >= thr
    return m


def _prepare(code, history, cfg):
    if history is None:
        return None
    closes = np.asarray(history.closes, dtype=float)
    n = len(closes)
    if n < cfg.min_history_days:
        return None
    opens = np.asarray(history.opens, dtype=float) if getattr(history, 'opens', None) is not None else closes.copy()
    highs = np.asarray(history.highs, dtype=float) if getattr(history, 'highs', None) is not None else closes.copy()
    lows = np.asarray(history.lows, dtype=float) if getattr(history, 'lows', None) is not None else closes.copy()
    vols = np.asarray(history.volumes, dtype=float) if getattr(history, 'volumes', None) is not None else np.ones(n)
    return {'closes': closes, 'opens': opens, 'highs': highs, 'lows': lows, 'volumes': vols,
            'n': n, 'lu': _limit_up_mask(closes, code), 'dates': list(getattr(history, 'dates', None) or [])}


def find_signals(code, history, config, restrict_recent=False):
    p = _prepare(code, history, config)
    if p is None:
        return []
    closes, opens, lows, vols = p['closes'], p['opens'], p['lows'], p['volumes']
    lu, dates, n = p['lu'], p['dates'], p['n']
    tol = 1.0 - config.break_tolerance_pct / 100.0
    out = []
    for sb in range(1, n):
        if not (lu[sb] and not lu[sb - 1]):
            continue
        if sb < config.vol_avg_days + 1:
            continue
        base_from = max(0, sb - config.vol_avg_days)
        base_vol = float(np.mean(vols[base_from:sb]))
        if base_vol <= 0:
            continue
        vol_ratio = float(vols[sb] / base_vol)
        if vol_ratio < config.vol_mult:
            continue
        bfrom = max(0, sb - config.bottom_lookback)
        seg = closes[bfrom:sb]
        if seg.size < 10:
            continue
        mn, mx = float(np.min(seg)), float(np.max(seg))
        pos = (float(closes[sb - 1]) - mn) / (mx - mn) if mx > mn else 0.5
        if pos > config.bottom_pos_max:
            continue
        b_open = float(opens[sb])
        b_close = float(closes[sb])
        if b_open <= 0 or b_close <= 0:
            continue
        stop_level = b_open * tol
        run_low = float('inf')
        run_max_close = -float('inf')
        run_vol = 0.0
        end = min(n, sb + config.max_days_after + 1)
        for i in range(sb + 1, end):
            if config.no_lianban and lu[i] and lu[i - 1]:
                break  # 加速：后续不可能满足
            run_low = min(run_low, float(lows[i]))
            if config.no_break_open and run_low < stop_level:
                break  # 破位：min 只会更低
            run_max_close = max(run_max_close, float(closes[i]))
            run_vol += float(vols[i])
            days = i - sb
            if days < config.min_days_after:
                continue
            sustain = (run_vol / days) / base_vol
            if sustain < config.vol_sustain:
                continue
            max_gain = (run_max_close / b_close - 1.0) * 100.0
            if max_gain > config.max_gain_pct:
                continue
            gain = (float(closes[i]) / b_close - 1.0) * 100.0
            if gain < config.min_gain_pct or gain > config.max_gain_pct:
                continue
            if config.price_max > 0 and float(closes[i]) >= config.price_max:
                continue
            out.append(StrategySignal(
                code=code, signal_date=dates[i] if i < len(dates) else str(i),
                signal_index=i, score=round(vol_ratio, 2),
                values={
                    'board_index': int(sb), 'board_date': dates[sb] if sb < len(dates) else str(sb),
                    'board_open': round(b_open, 2), 'board_close': round(b_close, 2),
                    'board_change': round((b_close / float(closes[sb - 1]) - 1.0) * 100.0, 2) if closes[sb - 1] > 0 else 0.0,
                    'vol_ratio': round(vol_ratio, 2), 'sustain_ratio': round(sustain, 2),
                    'bottom_pos': round(pos, 3), 'days_after': int(days),
                    'gain_since_board': round(gain, 2), 'max_gain': round(max_gain, 2),
                    'min_low_after': round(run_low, 2), 'price': round(float(closes[i]), 2),
                }))
    if restrict_recent and out:
        out = [s for s in out if (n - 1 - s.signal_index) < config.recent_days]
    return out


def evaluate_day(code, i, p, cfg):
    """兼容旧接口：用 find_signals 的结果筛出第 i 日（供 compute 使用）。"""
    if p is None:
        return None
    for s in find_signals(code, {'closes': p['closes'], 'opens': p['opens'], 'highs': p['highs'],
                                 'lows': p['lows'], 'volumes': p['volumes'], 'dates': p['dates']}, cfg):
        if s.signal_index == i:
            return s.values
    return None
