#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""进攻型分时策略 —— 核心公式模块（纯函数，与数据源解耦）。

双阈值设计：
  - reversal_pct（默认 2.0%）：ZigZag 反转阈值，价格自最近极值反向运动超过它才确认一个转折点
    （即「回落横盘」需至少这么深，才把两次拉升切成两次脉冲）。
  - pulse_min_pct（默认 2.0%）：一次「低点->高点」拉升的涨幅下限，>= 它才算一次进攻型分时脉冲。

窗口内「进攻型」结构要求：
  下一次脉冲的高点 > 上一次高点，且回落后的低点 > 上一次低点（逐波抬高）。
"""
from dataclasses import dataclass, field
from typing import List, Optional
import numpy as np


@dataclass
class Pulse:
    trough_idx: int
    trough_price: float
    peak_idx: int
    peak_price: float
    amp_pct: float


@dataclass
class DayOffensive:
    date: str = ""
    n_pulses: int = 0
    total_amp_pct: float = 0.0
    raise_ratio: float = 0.0
    pulses: List[Pulse] = field(default_factory=list)


def zigzag_pivots(prices, reversal_pct: float = 2.0):
    """ZigZag 提取转折点，返回 [(idx, price, 'L'|'H'), ...]。"""
    prices = np.asarray(prices, dtype=float)
    n = len(prices)
    pivots = []
    if n < 2:
        return pivots
    up = None
    ext_i, ext_p = 0, float(prices[0])
    base = float(prices[0])
    for i in range(1, n):
        p = float(prices[i])
        if up is None:
            if p >= base * (1 + reversal_pct / 100.0):
                pivots.append((0, base, 'L'))
                up = True
                ext_i, ext_p = i, p
            elif p <= base * (1 - reversal_pct / 100.0):
                pivots.append((0, base, 'H'))
                up = False
                ext_i, ext_p = i, p
            else:
                if p > ext_p:
                    ext_i, ext_p = i, p
        elif up:
            if p > ext_p:
                ext_i, ext_p = i, p
            elif p <= ext_p * (1 - reversal_pct / 100.0):
                pivots.append((ext_i, ext_p, 'H'))
                up = False
                ext_i, ext_p = i, p
        else:
            if p < ext_p:
                ext_i, ext_p = i, p
            elif p >= ext_p * (1 + reversal_pct / 100.0):
                pivots.append((ext_i, ext_p, 'L'))
                up = True
                ext_i, ext_p = i, p
    if up is None:
        pivots.append((ext_i, ext_p, 'H' if ext_p >= base else 'L'))
    else:
        pivots.append((ext_i, ext_p, 'H' if up else 'L'))
    return pivots


def extract_pulses(prices, pulse_min_pct: float = 2.0, reversal_pct: float = 2.0) -> List[Pulse]:
    """从波谷 -> 波峰提取脉冲，只保留涨幅 >= pulse_min_pct 的脉冲。"""
    pivots = zigzag_pivots(prices, reversal_pct)
    pulses = []
    i = 0
    while i < len(pivots) - 1:
        a = pivots[i]
        b = pivots[i + 1]
        if a[2] == 'L' and b[2] == 'H' and a[1] > 0:
            amp = (b[1] / a[1] - 1.0) * 100.0
            if amp >= pulse_min_pct:
                pulses.append(Pulse(a[0], float(a[1]), b[0], float(b[1]), round(amp, 2)))
            i += 1
        else:
            i += 1
    return pulses


def _raise_stats(pulses: List[Pulse]):
    """逐波抬高统计：相邻脉冲需 peak 更高 且 trough 更高。"""
    if len(pulses) < 2:
        return 0, 0
    ok = 0
    for i in range(1, len(pulses)):
        if pulses[i].peak_price > pulses[i - 1].peak_price and pulses[i].trough_price > pulses[i - 1].trough_price:
            ok += 1
    return ok, len(pulses) - 1


def day_offensive(closes, pulse_min_pct: float = 2.0, reversal_pct: float = 2.0, date: str = "") -> DayOffensive:
    """单日分时统计。"""
    pulses = extract_pulses(closes, pulse_min_pct, reversal_pct)
    total_amp = round(float(sum(p.amp_pct for p in pulses)), 2) if pulses else 0.0
    ok, pairs = _raise_stats(pulses)
    raise_ratio = round(ok / pairs, 4) if pairs > 0 else (1.0 if len(pulses) == 1 else 0.0)
    return DayOffensive(date=date, n_pulses=len(pulses), total_amp_pct=total_amp,
                        raise_ratio=raise_ratio, pulses=pulses)


def window_strength(days: List[DayOffensive], cfg) -> dict:
    """3日窗口汇总 + 强弱分。

    强弱分 score = weight_n*脉冲总数 + weight_amp*总拉升% + weight_struct*抬高比例
    """
    n = sum(d.n_pulses for d in days)
    total_amp = round(float(sum(d.total_amp_pct for d in days)), 2)
    weighted_ok = 0.0
    weighted_pairs = 0
    for d in days:
        ok, pairs = _raise_stats(d.pulses)
        weighted_ok += ok
        weighted_pairs += pairs
    raise_ratio = round(weighted_ok / weighted_pairs, 4) if weighted_pairs > 0 else (1.0 if n == 1 else 0.0)

    min_pulses = float(getattr(cfg, 'min_pulses', 1))
    min_raise = float(getattr(cfg, 'min_raise_ratio', 0.0))
    offensive = (n >= min_pulses) and (raise_ratio >= min_raise)

    w_n = float(getattr(cfg, 'weight_n', 2.0))
    w_amp = float(getattr(cfg, 'weight_amp', 1.0))
    w_struct = float(getattr(cfg, 'weight_struct', 10.0))
    score = round(w_n * n + w_amp * total_amp + w_struct * raise_ratio, 4)

    return {
        'n_pulses': int(n),
        'total_amp_pct': total_amp,
        'raise_ratio': raise_ratio,
        'offensive': bool(offensive),
        'score': score,
    }
