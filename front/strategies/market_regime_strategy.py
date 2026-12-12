#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""大盘阶段分析 —— 前端页面生成器（多版本回测）。"""
from .base import BaseGenerator


_R = 'src/analysis/strategies/market_regime_strategy/recall_answer/'


class MarketRegimeGenerator(BaseGenerator):
    name = 'market_regime_strategy'
    display = '大盘阶段分析'
    strategy_name = 'market_regime_strategy'
    backtest_candidates = [
        _R + 'csi300__market_regime_v2',
        _R + 'csi300__market_regime_v1',
        _R + 'a_share__market_regime_v2',
    ]
