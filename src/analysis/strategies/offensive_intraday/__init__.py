#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""进攻型分时策略（offensive_intraday）包。

文件结构：
    config.py   - OffensiveIntradayConfig
    formula.py  - 进攻型分时核心公式（ZigZag 脉冲 / 逐波抬高 / 强弱分）
    signal.py   - find_signals（分钟数据窗口信号）
    backtest.py - OffensiveIntradayBacktester（分钟信号 + 日线买卖）
    recall.py   - 回测报告生成器（1分钟分时图内嵌）

注：本策略依赖 1 分钟数据，未接入通用日线 registry；使用独立 CLI run_offensive_intraday_recall.py。
"""
from .config import OffensiveIntradayConfig
from .formula import zigzag_pivots, extract_pulses, day_offensive, window_strength
from .signal import find_signals
from .backtest import OffensiveIntradayBacktester, OiTrade, OiStats

__all__ = [
    'OffensiveIntradayConfig', 'zigzag_pivots', 'extract_pulses',
    'day_offensive', 'window_strength', 'find_signals',
    'OffensiveIntradayBacktester', 'OiTrade', 'OiStats',
]
