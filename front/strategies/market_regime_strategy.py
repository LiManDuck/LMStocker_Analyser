#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""大盘阶段分析 —— 前端页面生成器。"""
from .base import BaseGenerator


class MarketRegimeGenerator(BaseGenerator):
    name = 'market_regime_strategy'
    display = '大盘阶段分析'
    strategy_name = 'market_regime_strategy'
    backtest_candidates = [
        'src/analysis/strategies/market_regime_strategy/recall_answer/csi300__market_regime_v2',
        'src/analysis/strategies/market_regime_strategy/recall_answer/csi300__market_regime_v1',
    ]

