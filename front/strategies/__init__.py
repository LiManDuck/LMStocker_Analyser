#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""前端站点 —— 各策略页面生成器注册表。"""
from .momentum_12_1 import Momentum121Generator
from .momentum_12_1_weekly import Momentum121WeeklyGenerator
from .fifty_two_week_high import FiftyTwoWeekHighGenerator
from .tiger_capture import TigerCaptureGenerator
from .railroad_strategy import RailroadGenerator
from .market_regime_strategy import MarketRegimeGenerator
from .weak_to_strong import WeakToStrongGenerator
from .offensive_intraday import OffensiveIntradayGenerator
from .bottom_volume_board import BottomVolumeBoardGenerator


# 顺序 = 侧边栏顺序
GENERATOR_CLASSES = [
    Momentum121Generator,
    Momentum121WeeklyGenerator,
    FiftyTwoWeekHighGenerator,
    TigerCaptureGenerator,
    RailroadGenerator,
    MarketRegimeGenerator,
    WeakToStrongGenerator,
    OffensiveIntradayGenerator,
    BottomVolumeBoardGenerator,
]

GENERATORS = {cls.name: cls for cls in GENERATOR_CLASSES}

__all__ = ['GENERATOR_CLASSES', 'GENERATORS']
