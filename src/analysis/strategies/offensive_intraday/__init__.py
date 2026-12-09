#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""进攻型分时策略（offensive_intraday）包 —— v2。

脉冲(同花顺口径) + 5维强弱分 + 阈值/前N 实验回测(1/2日收益+涨停率)。
"""
from .config import OffensiveIntradayConfig
from .formula import pulse_flags, window_score, rolling_mean
from .signal import find_signals
from .experiment import build_records, summarize, SignalRecord

__all__ = [
    'OffensiveIntradayConfig', 'pulse_flags', 'window_score', 'rolling_mean',
    'find_signals', 'build_records', 'summarize', 'SignalRecord',
]
