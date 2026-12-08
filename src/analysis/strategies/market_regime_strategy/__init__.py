#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""大盘阶段分析策略（market_regime_strategy）包。

文件结构：
    config.py    — MarketRegimeConfig（观察窗口/阶段阈值/权重）
    signal.py    — classify_regime / evaluate_day / find_signals / check_latest
    strategy.py  — MarketRegimeStrategy（base.Strategy 接口适配）
"""
from .config import MarketRegimeConfig
from .signal import classify_regime, evaluate_day, find_signals, check_latest, find_entry_signals
from .strategy import MarketRegimeStrategy
from .backtest import MarketRegimeBacktester, RegimeTrade, RegimeStats

__all__ = [
    'MarketRegimeConfig', 'classify_regime', 'evaluate_day',
    'find_signals', 'check_latest', 'find_entry_signals', 'MarketRegimeStrategy',
    'MarketRegimeBacktester', 'RegimeTrade', 'RegimeStats',
]
