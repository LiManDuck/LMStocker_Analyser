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
    for i in range(n):
        s = max(0, i - window + 1)
        out[i] = (c[i + 1] - c[s]) / float(i + 1 - s)
    return out


def pulse_flags(closes, volumes, cfg):
    """返回每分钟是否为「进攻脉冲」的布尔数组。"""
    closes = np.asarray(closes, dtype=float)
    volumes = np.asarray(volumes, dtype=float)
    n = len(closes)
    flags = np.zeros(n, dtype=bool)
    if n < cfg.pulse_lookback + 1:
        return flags
    vol_ma = rolling_mean(volumes, 20)
    lb = int(cfg.pulse_lookback)
    for i in range(lb, n):
        ref = closes[i - lb]
        if ref <= 0:
            continue
        chg = (closes[i] - ref) / ref * 100.0
        if chg > cfg.pulse_min_pct and not np.isnan(vol_ma[i]) and volumes[i] > vol_ma[i] * cfg.pulse_vol_mult:
            flags[i] = True
    return flags


def _pct3(closes, lb):
    n = len(closes)
    out = np.full(n, np.nan)
    for i in range(lb, n):
        if closes[i - lb] > 0:
            out[i] = (closes[i] - closes[i - lb]) / closes[i - lb] * 100.0
    return out


def window_score(closes, volumes, highs, lows, cfg) -> dict:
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

    flags = pulse_flags(closes, volumes, cfg)
    cnt = int(flags.sum())
    zf3 = _pct3(closes, cfg.pulse_lookback)
    vol_ma = rolling_mean(volumes, 20)
    vol_ratio = np.where(np.isnan(vol_ma) | (vol_ma == 0), 0.0, volumes / vol_ma)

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
