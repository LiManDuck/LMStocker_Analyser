#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
52 周新高距离策略（George & Hwang 2004 经典动量变体）。

    distance = closes[-1] / max(closes[-WINDOW:]) - 1   # ≤ 0，越接近 0 表示越接近年内高点
    score    = -distance                                 # 转成"越大越强"，处于高点时为 0

价格驱动、不依赖基本面，ETF 同样适用。同时给出相对基准的"超额距离"。

回测：沿用基类 generate_signals() —— 当 -distance > SIGNAL_THRESHOLD(默认-2%，即距高点<2%) 时触发信号。
"""
from typing import Optional
import numpy as np

from .base import Strategy, StrategyResult


# === 可配置常量（默认值；可在 config/strategy_config.py 的 STRATEGY_PARAMS['fifty_two_week_high'] 中同名键覆盖）===
SIGNAL_THRESHOLD = -0.02     # 距高点≤2% (score≥-0.02) 视为信号
LOOKBACK_DAYS = 252          # 所需最小历史日数
WINDOW = 252                 # 52周≈252交易日


class FiftyTwoWeekHigh(Strategy):
    name = 'fifty_two_week_high'
    display_name = '52周新高'
    description = '当前价相对过去52周最高价的距离(越接近高点越强)，George-Hwang动量变体'

    def __init__(self):
        super().__init__()
        self.signal_threshold: float = float(self._p('signal_threshold', SIGNAL_THRESHOLD))
        self.lookback_days: int = int(self._p('lookback_days', LOOKBACK_DAYS))
        self.window: int = int(self._p('window', WINDOW))

    def compute(self, code: str, history,
                benchmark_closes: Optional[np.ndarray] = None) -> Optional[StrategyResult]:
        closes = history.closes if hasattr(history, 'closes') else history
        if not self._check_lookback(closes):
            return None

        window = closes[-self.window:]
        high = float(np.max(window))
        last = float(closes[-1])
        if high <= 0:
            return None
        distance = last / high - 1  # ≤ 0

        mkt_distance = None
        excess_distance = distance
        if benchmark_closes is not None and len(benchmark_closes) >= self.window:
            b_high = float(np.max(benchmark_closes[-self.window:]))
            b_last = float(benchmark_closes[-1])
            if b_high > 0:
                mkt_distance = b_last / b_high - 1
                excess_distance = distance - mkt_distance

        return StrategyResult(
            code=code,
            score=-distance,  # 越大越强（处于高点=0）
            values={
                'distance_to_high': distance * 100,        # 负值，距高点的百分比
                'market_distance': (mkt_distance * 100) if mkt_distance is not None else 0.0,
                'excess_distance': excess_distance * 100,
            },
            detail=f"52周新高: 距高点{distance*100:+.2f}% 基线{(mkt_distance*100) if mkt_distance is not None else 0:+.2f}%"
        )
