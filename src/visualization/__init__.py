#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""可视化工具包（开发任务2 阶段2 子任务2）。

公共绘图接口，供策略回测/邮件报告/人工复盘复用。与具体策略解耦：
    - candlestick.plot_candlestick(): OHLC K线图 + 成交量副图 + 买卖/信号点标注
"""
from .candlestick import plot_candlestick, Marker, plot_equity_curve

__all__ = ['plot_candlestick', 'Marker', 'plot_equity_curve']
