#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""tiger_capture 策略包（底部两次涨停，取消成交量要求）。

文件结构:
    config.py    - TigerCaptureConfig（涨停阈值/间隔/破位容忍）
    signal.py    - find_signals（纯函数枚举底部两次涨停信号）
    strategy.py  - TigerCaptureStrategy（base.Strategy 接口适配）
    backtest.py  - TigerCaptureBacktester（未来多观察期涨幅回测，不按固定卖出）
    recall.py    - 回测报告生成器（total_analysis.md + trades.csv + stats.json）
"""
from .config import TigerCaptureConfig
from .signal import find_signals, is_limit_up, limit_up_pct_for_code
from .strategy import TigerCaptureStrategy
from .backtest import TigerCaptureBacktester, CaptureTrade, CaptureStats

__all__ = [
    'TigerCaptureConfig', 'find_signals', 'is_limit_up', 'limit_up_pct_for_code',
    'TigerCaptureStrategy', 'TigerCaptureBacktester', 'CaptureTrade', 'CaptureStats',
]

