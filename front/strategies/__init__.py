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


from .base import BaseGenerator


class RallyGenerator(BaseGenerator):
    name = strategy_name = 'volume_rally'
    display = '放量急拉'


class SurgeGenerator(BaseGenerator):
    name = strategy_name = 'bottom_surge'
    display = '底部放量异动'


class IndexReboundGenerator(BaseGenerator):
    name = strategy_name = "index_rebound"
    display = "止跌后进攻"


class ConditionalGenerator(BaseGenerator):
    name = "conditional_strength"
    display = "三态条件强度"


class TigerGenerator(BaseGenerator):
    name = "tiger_strategy"
    display = "Tiger · 底部震荡向上"


# 顺序 = 侧边栏顺序
CORE_CLASSES = [
    ConditionalGenerator,
    TigerCaptureGenerator,
    TigerGenerator,
    RailroadGenerator,
    MarketRegimeGenerator,
    WeakToStrongGenerator,
    OffensiveIntradayGenerator,
    IndexReboundGenerator,
    BottomVolumeBoardGenerator,
    SurgeGenerator,
    RallyGenerator,
]
DAILY_NAMES = tuple(cls.name for cls in CORE_CLASSES)
REFERENCE_CLASSES = build_ref_generators()
REFERENCE_SOURCES = {cls.name: cls.origin for cls in REFERENCE_CLASSES}
GENERATOR_CLASSES = CORE_CLASSES + REFERENCE_CLASSES

GENERATORS = {cls.name: cls for cls in GENERATOR_CLASSES}

__all__ = ['GENERATOR_CLASSES', 'GENERATORS']
