#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""12-1周动量 —— 前端页面生成器。"""
from .base import BaseGenerator


class Momentum121WeeklyGenerator(BaseGenerator):
    name = 'momentum_12_1_weekly'
    display = '12-1周动量'
    strategy_name = 'momentum_12_1_weekly'
    backtest_candidates = [
        'test:momentum_12_1_weekly',
    ]

