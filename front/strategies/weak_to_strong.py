#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""弱转强(竞价) —— 前端页面生成器。"""
from .base import BaseGenerator


class WeakToStrongGenerator(BaseGenerator):
    name = 'weak_to_strong'
    display = '弱转强(竞价)'
    strategy_name = 'weak_to_strong'
    backtest_candidates = [
        'src/analysis/strategies/weak_to_strong/recall_answer/a_share__weak_to_strong_v2',
        'src/analysis/strategies/weak_to_strong/recall_answer/a_share__weak_to_strong_v1',
    ]

