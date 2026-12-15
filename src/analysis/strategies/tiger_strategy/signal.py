#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""tiger 策略信号检测（开发任务2 阶段2 子任务1/3）。

纯函数：依据 TigerConfig 在一段历史上枚举所有"二次放量大涨突破"信号(B日)。
与策略接口解耦，便于回测/选股/可视化分别复用。

形态（见 config.TigerConfig 默认值，对齐阶段2 spec）：
    A = 第一次放量大涨日：涨幅>first_change_pct、量≥volume_mult×过去volume_avg_days日均量、
        (breakout_above_avg)收盘>过去volume_avg_days日平均收盘
    B = 第二次放量大涨日：在A后max_interval_days内、涨幅>second_change_pct(默认沿用A)、
        量≥retest_volume_mult×A量、(breakout_high)收盘>A最高
    洗盘：A→B间任一日最低价不低于A开盘价（washout_mode='a_open'，阶段2 spec）
          或 A→B间最低 ≤ A收盘×(1+depth/100)（washout_mode='depth'，阶段1标定）
    信号触发日 = B；score = B量/A量（二次放量倍数）。
"""
from typing import List, Optional
import numpy as np

from ..base import StrategySignal
from .config import TigerConfig


def _series(history, attr: str) -> Optional[np.ndarray]:
    if history is None:
        return None
    return getattr(history, attr, None) if hasattr(history, attr) else None


def find_signals(code: str, history, config: TigerConfig,
                 restrict_recent: bool = False) -> List[StrategySignal]:
    """枚举所有满足形态的 B 日信号。

    restrict_recent=True 时（实时选股用），仅保留落在最近 config.recent_days 个交易日内的 B。
    """
    if history is None or config is None:
        return []
    closes = _series(history, 'closes')
    volumes = _series(history, 'volumes')
    highs = _series(history, 'highs')
    lows = _series(history, 'lows')
    opens = _series(history, 'opens')
    dates = _series(history, 'dates') or []
    if closes is None or volumes is None or highs is None or lows is None:
        return []
    n = len(closes)
    need = config.volume_avg_days + 1
    if n < need + 1:
        return []

    closes = np.asarray(closes, dtype=float)
    volumes = np.asarray(volumes, dtype=float)
    highs = np.asarray(highs, dtype=float)
    lows = np.asarray(lows, dtype=float)
    opens = np.asarray(opens, dtype=float) if opens is not None else closes.copy()

    # 涨幅（以前一日收盘为基准）与前 N 日均量
    prev_close = np.r_[np.nan, closes[:-1]]
    with np.errstate(divide='ignore', invalid='ignore'):
        chg_pct = (closes - prev_close) / np.where(prev_close == 0, np.nan, prev_close) * 100.0
    def prior_mean(values):
        width = config.volume_avg_days
        total = np.r_[0., values.cumsum()]
        return np.r_[np.full(width, np.nan), (total[width:n] - total[:n-width]) / width]

    avg_vol = prior_mean(volumes)
    volume_ok = (avg_vol > 0) & (volumes >= config.volume_mult * avg_vol)
    a_mask = (chg_pct > config.first_change_pct) & volume_ok
    if config.breakout_above_avg:
        a_mask &= closes > prior_mean(closes)
    second_pct = config.second_change_pct if config.second_change_pct is not None else config.first_change_pct
    b_mask = chg_pct > second_pct
    if config.b_volume_breakout:
        b_mask &= volume_ok
    a_cand = (np.flatnonzero(a_mask[need:]) + need).tolist()
    b_cand = (np.flatnonzero(b_mask[need:]) + need).tolist()
    if not b_cand:
        return []

    signals: List[StrategySignal] = []
    for b in b_cand:
        close_b = closes[b]
        vol_b = volumes[b]
        # 在 b 之前、max_interval_days 内倒序找最近的 A
        chosen_a = -1
        for a in reversed(a_cand):
            if a >= b:
                continue
            if b - a > config.max_interval_days:
                break
            vol_a = volumes[a]
            if vol_a <= 0:
                continue
            # B 量 ≥ retest_volume_mult × A 量
            if vol_b < config.retest_volume_mult * vol_a:
                continue
            # 突破：B 收盘 > A 最高
            if config.breakout_high and close_b <= highs[a]:
                continue
            # 核心约束（用户 review 点1 / 阶段2 spec 默认）：A→B 洗盘期不得跌破 A 当日开盘价。
            # 始终生效(no_break_a_open=True)，与 washout 开关无关；比"不破A低点"更严(open≥low，已含后者)。
            seg_lows = lows[a + 1:b]
            seg_min = float(np.min(seg_lows)) if len(seg_lows) else None
            if config.no_break_a_open:
                if seg_min is None:
                    continue  # A 次日即 B，无洗盘期，不构成"洗盘后再突破"信号
                if seg_min < opens[a]:
                    continue  # 跌破 A 开盘价 → 策略失败（用户 review 点1 默认要求）
            # 附加洗盘约束（在 no_break_a_open 之上叠加深度要求）
            if config.washout_enabled:
                if seg_min is None:
                    continue  # A 次日即 B，无洗盘，不构成信号
                if config.washout_mode == 'depth':
                    # 阶段1标定：回撤须够深(≥|depth|%)
                    threshold = closes[a] * (1.0 + config.washout_min_drawdown_pct / 100.0)
                    if seg_min > threshold:
                        continue
                # 'a_open' 模式已被核心 no_break_a_open 覆盖，无需重复
            # 底部前提（阶段1标定用，阶段2默认关）
            if config.bottom_enabled:
                if a < config.bottom_lookback:
                    continue
                win = closes[a - config.bottom_lookback:a]
                if len(win) and closes[a] > float(np.quantile(win, config.bottom_quantile)):
                    continue
            # 流动性过滤（用户 review 建议：过滤小盘股）：B 前 turnover_lookback 日平均日成交额 ≥ 阈值。
            # 成交额=vol×100×close（volume 单位=手）；仅用 B 之前数据，无前视。
            if config.min_avg_turnover > 0:
                tl = config.turnover_lookback
                lo = max(0, b - tl)
                if b - lo > 0:
                    seg_turn = volumes[lo:b] * 100.0 * closes[lo:b]
                    avg_turn = float(seg_turn.mean())
                else:
                    avg_turn = 0.0
                if avg_turn < config.min_avg_turnover:
                    continue
            chosen_a = a
            break
        if chosen_a < 0:
            continue
        a = chosen_a
        vol_a = volumes[a]
        score = float(vol_b / vol_a) if vol_a > 0 else 0.0
        sig_date = dates[b] if b < len(dates) else str(b)
        signals.append(StrategySignal(
            code=code, signal_date=sig_date, signal_index=b,
            score=score,
            values={
                'vol_ratio': score,
                'a_index': float(a),
                'a_date': (dates[a] if a < len(dates) else str(a)),
                'a_close': float(closes[a]),
                'a_open': float(opens[a]),
                'a_change': float(chg_pct[a]) if not np.isnan(chg_pct[a]) else 0.0,
                'b_close': float(close_b),
                'b_change': float(chg_pct[b]) if not np.isnan(chg_pct[b]) else 0.0,
            },
        ))

    if restrict_recent and signals:
        recent = [s for s in signals if (n - 1 - s.signal_index) < config.recent_days]
        signals = recent
    return signals
