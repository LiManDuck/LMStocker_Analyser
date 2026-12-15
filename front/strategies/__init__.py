#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""前端站点 —— 各策略页面生成器注册表。"""
from .tiger_capture import TigerCaptureGenerator
from .railroad_strategy import RailroadGenerator
from .market_regime_strategy import MarketRegimeGenerator
from .weak_to_strong import WeakToStrongGenerator
from .offensive_intraday import OffensiveIntradayGenerator
from .bottom_volume_board import BottomVolumeBoardGenerator
from .ref_strategies import build_ref_generators


# 顺序 = 侧边栏顺序
GENERATOR_CLASSES = [
    TigerCaptureGenerator,
    RailroadGenerator,
    MarketRegimeGenerator,
    WeakToStrongGenerator,
    OffensiveIntradayGenerator,
    BottomVolumeBoardGenerator,
] + build_ref_generators()

GENERATORS = {cls.name: cls for cls in GENERATOR_CLASSES}

__all__ = ['GENERATOR_CLASSES', 'GENERATORS']
