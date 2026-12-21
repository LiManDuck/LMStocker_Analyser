#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""tiger 策略包（开发任务2 阶段2 子任务3：每策略单独一个文件夹）。

文件结构：
    config.py    — TigerConfig（信号检测配置）+ ReturnConfig（收益计算配置）
    signal.py    — 信号检测（纯函数，依据 TigerConfig 枚举 B 日信号）
    strategy.py  — TigerStrategy（base.Strategy 接口适配，供 registry/邮件/通用回测复用）
    backtest.py  — TigerBacktester（按 ReturnConfig 计算买卖收益的回测计算类）
    recall.py    — 回测复盘生成器（逐股K线图+MD+total_analysis，落盘到 recall_answer/）
注：recall.py 重(matplotlib)，未在此导入；由 scripts/recall/run_tiger_recall.py 按需 import。
"""
from .config import TigerConfig, ReturnConfig
from .signal import find_signals
from .strategy import TigerStrategy, TaigerStrategy
from .backtest import TigerBacktester, Trade, BacktestStats

__all__ = [
    'TigerConfig', 'ReturnConfig', 'find_signals',
    'TigerStrategy', 'TaigerStrategy',
    'TigerBacktester', 'Trade', 'BacktestStats',
]
