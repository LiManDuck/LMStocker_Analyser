#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""52周新高 —— 前端页面生成器。"""
from .base import BaseGenerator


class FiftyTwoWeekHighGenerator(BaseGenerator):
    name = 'fifty_two_week_high'
    display = '52周新高'
    strategy_name = 'fifty_two_week_high'
    backtest_candidates = [
        'test:fifty_two_week_high',
    ]

