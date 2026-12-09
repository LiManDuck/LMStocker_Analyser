#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""弱转强策略（weak_to_strong）包。

文件结构：
    config.py   - WeakToStrongConfig（涨停窗口/高开放量/卖出）
    signal.py   - find_signals（纯函数枚举弱转强信号）
    strategy.py - WeakToStrongStrategy（base.Strategy 接口适配）
    backtest.py - WeakToStrongBacktester（回测计算）
    recall.py   - 回测报告生成器
"""
from .config import WeakToStrongConfig
from .signal import find_signals, is_limit_up, limit_up_pct_for_code
from .strategy import WeakToStrongStrategy
from .backtest import WeakToStrongBacktester, WtsTrade, WtsStats

__all__ = [
    'WeakToStrongConfig', 'find_signals', 'is_limit_up', 'limit_up_pct_for_code',
    'WeakToStrongStrategy', 'WeakToStrongBacktester', 'WtsTrade', 'WtsStats',
]
