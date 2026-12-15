#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""进攻型分时策略 —— 核心公式 v2（同花顺口径 + 5 维强弱分）。

脉冲（一次进攻）：
  3 分钟内急拉 > pulse_min_pct(1.5%)，且该分钟量 > MA(VOL,20) x pulse_vol_mult(2.5)。

强弱分（5 维，各维封顶）：
  A 出现次数(脉冲频次)      -> min(cnt*3, 15)
  B 最大脉冲幅度(3分钟涨幅) -> min(max_zf*6, 25)
  C 平均量比(脉冲时均量比)  -> min(avg_vol*4, 20)
  D 回落抗跌度(脉冲高点后回撤) -> max(25 - pullback*10, 0)
  E 3日窗口涨幅             -> min(max(zf_3d,0)*1, 15)
  总分 = A+B+C+D+E（满分 100）

进攻型判定：窗口内脉冲 >= min_pulses(2) 且 窗口末价 > 窗口首价。
"""
from typing import List, Optional
import numpy as np


def rolling_mean(a, window):
    """滚动均值（O(n)，累计和实现）。"""
    a = np.asarray(a, dtype=float)
    n = len(a)
    out = np.full(n, np.nan)
    if n == 0 or window <= 0:
        return out
    c = np.cumsum(np.r_[0.0, a])
    ends = np.arange(1, n + 1)
    starts = np.maximum(ends - window, 0)
    return (c[ends] - c[starts]) / (ends - starts)


def _pct3(closes, lb):
    out = np.full(len(closes), np.nan)
    with np.errstate(invalid="ignore", divide="ignore"):
        out[lb:] = (closes[lb:] / closes[:-lb] - 1.) * 100.
    return out


def pulse_flags(closes, volumes, cfg):
    closes, volumes = np.asarray(closes, float), np.asarray(volumes, float)
    return ((_pct3(closes, cfg.pulse_lookback) > cfg.pulse_min_pct)
            & (volumes > rolling_mean(volumes, 20) * cfg.pulse_vol_mult))


def window_score(closes, volumes, highs, lows, cfg, boundaries=()) -> dict:
    """对一段（拼接的）分钟序列计算进攻型分时强弱分。"""
    closes = np.asarray(closes, dtype=float)
    volumes = np.asarray(volumes, dtype=float)
    highs = np.asarray(highs, dtype=float) if highs is not None else closes.copy()
    lows = np.asarray(lows, dtype=float) if lows is not None else closes.copy()
    n = len(closes)
    empty = {'cnt': 0, 'max_zf': 0.0, 'avg_vol': 0.0, 'pullback': 0.0,
             'zf_3d': 0.0, 'score': 0.0, 'offensive': False, 'flags': np.zeros(n, bool)}
    if n < 5:
        return empty

    # 涨幅和均量在每个连续竞价时段重置，避免把午间和隔夜跳空当成脉冲。
    flags = np.zeros(n, dtype=bool)
    zf3 = np.full(n, np.nan)
    vol_ratio = np.zeros(n)
    for block in np.split(np.arange(n), boundaries):
        if not len(block):
            continue
        avg = rolling_mean(volumes[block], 20)
        vol_ratio[block] = np.divide(volumes[block], avg, out=np.zeros_like(avg), where=avg > 0)
        zf3[block] = _pct3(closes[block], cfg.pulse_lookback)
        pulses = block[(zf3[block] > cfg.pulse_min_pct) & (vol_ratio[block] > cfg.pulse_vol_mult)]
        last = -cfg.pulse_lookback
        for idx in pulses:
            if idx - last >= cfg.pulse_lookback:
                flags[idx] = True
                last = idx
    cnt = int(flags.sum())

    max_zf = 0.0
    avg_vol = 0.0
    if cnt > 0:
        zf_act = np.where(flags, np.nan_to_num(zf3, nan=0.0), 0.0)
        max_zf = float(np.max(zf_act))
        vr_act = np.where(flags, vol_ratio, 0.0)
        avg_vol = float(np.sum(vr_act) / cnt)

    # 回落抗跌度：最近一次脉冲高点后的最大回撤
    pullback = 0.0
    idxs = np.where(flags)[0]
    if len(idxs) > 0:
        last = int(idxs[-1])
        peak_high = float(np.max(highs[max(0, last - cfg.pulse_lookback):last + 1]))
        if peak_high > 0:
            seg_low = float(np.min(lows[last:]))
            pullback = max(0.0, (peak_high - seg_low) / peak_high * 100.0)

    zf_3d = (closes[-1] - closes[0]) / closes[0] * 100.0 if closes[0] > 0 else 0.0

    s_cnt = min(cnt * cfg.score_cnt_mult, cfg.score_cnt_cap)
    s_zf = min(max_zf * cfg.score_zf_mult, cfg.score_zf_cap)
    s_vol = min(avg_vol * cfg.score_vol_mult, cfg.score_vol_cap)
    s_hold = max(cfg.score_hold_base - pullback * 10.0, 0.0)
    s_lead = min(max(zf_3d, 0.0) * cfg.score_lead_mult, cfg.score_lead_cap)
    score = round(float(s_cnt + s_zf + s_vol + s_hold + s_lead), 2)

    offensive = (cnt >= cfg.min_pulses)
    if cfg.require_trend_up:
        offensive = offensive and (closes[-1] > closes[0])

    return {
        'cnt': cnt, 'max_zf': round(max_zf, 2), 'avg_vol': round(avg_vol, 2),
        'pullback': round(pullback, 2), 'zf_3d': round(zf_3d, 2),
        'score': score, 'offensive': bool(offensive),
        'dim': {'cnt': round(s_cnt, 2), 'zf': round(s_zf, 2), 'vol': round(s_vol, 2),
                'hold': round(s_hold, 2), 'lead': round(s_lead, 2)},
        'flags': flags,
    }
