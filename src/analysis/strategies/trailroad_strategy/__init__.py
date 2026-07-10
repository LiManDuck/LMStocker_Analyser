#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""量化火车轨（顺向火车轨）策略包。

陶博士 SXHCG 公式拆解为:
    SXHCG1: RPS120+RPS250 > rps_sum_min
    SXHCG2: 均线多头排列(MA20/200/250/10多条)
    SXHCG3: 20日回撤小 + 距250日高点近
    SXHCG4: 均线上升趋势(MA10≥MA20)
    SXHCG5: (v3.0) 换手率<10%
    去重: BARSSINCEN 信号后N日不重复

文件结构:
    config.py    — RailroadConfig（信号检测配置）+ ReturnConfig
    signal.py    — find_signals（纯函数 SXHCG 条件判断 + 信号去重）
    strategy.py  — RailroadStrategy（base.Strategy 接口适配）
    backtest.py  — RailroadBacktester（按 ReturnConfig 计算买卖收益）
    recall.py    — 回测复盘生成器（逐股K线图+MD+total_analysis）
"""

from .config import RailroadConfig, ReturnConfig
from .signal import find_signals, check_latest
from .strategy import RailroadStrategy
from .backtest import RailroadBacktester, Trade, BacktestStats
from .rps import compute_rps_matrix, make_rps_lookup

__all__ = [
    'RailroadConfig', 'ReturnConfig', 'find_signals', 'check_latest',
    'RailroadStrategy', 'RailroadBacktester', 'Trade', 'BacktestStats',
    'compute_rps_matrix', 'make_rps_lookup',
]
