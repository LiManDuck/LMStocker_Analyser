#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
动量/突破策略包。

与策略无关的可插拔模块：每个策略实现 base.Strategy（含 compute 实时打分 +
generate_signals 回测枚举），由 registry 注册与编排，backtest 提供"信号→买入→持有N日→统计" pipeline。
"""
from .base import Strategy, StrategyResult, StrategySignal, slice_mean
from .momentum_12_1 import Momentum12_1
from .momentum_12_1_weekly import Momentum12_1Weekly
from .fifty_two_week_high import FiftyTwoWeekHigh
from .tiger_capture import TigerCaptureStrategy
from .market_regime_strategy import MarketRegimeStrategy
from .weak_to_strong import WeakToStrongStrategy
from .trailroad_strategy import RailroadStrategy
from .bottom_volume_board import BottomVolumeBoardStrategy
from .registry import (
    STRATEGY_REGISTRY,
    list_strategies,
    get_strategy,
    run_momentum_scan,
    run_backtest,
)
from .backtest import StrategyBacktester, BacktestStats, run_backtest as _run_bt

__all__ = [
    'Strategy', 'StrategyResult', 'StrategySignal', 'slice_mean',
    'Momentum12_1', 'Momentum12_1Weekly', 'FiftyTwoWeekHigh',
    'TigerCaptureStrategy', 'MarketRegimeStrategy', 'WeakToStrongStrategy', 'RailroadStrategy',
    'BottomVolumeBoardStrategy',
    'STRATEGY_REGISTRY', 'list_strategies', 'get_strategy',
    'run_momentum_scan', 'run_backtest',
    'StrategyBacktester', 'BacktestStats',
]
