#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""12-1月动量 —— 前端页面生成器。"""
from .base import BaseGenerator


class Momentum121Generator(BaseGenerator):
    name = 'momentum_12_1'
    display = '12-1月动量'
    strategy_name = 'momentum_12_1'
    backtest_candidates = [
        'test:momentum_12_1',
    ]

