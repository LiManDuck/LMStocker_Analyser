#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""弱转强(竞价) —— 前端页面生成器（多版本回测）。"""
from .base import BaseGenerator


_R = 'src/analysis/strategies/weak_to_strong/recall_answer/'


class WeakToStrongGenerator(BaseGenerator):
    name = 'weak_to_strong'
    display = '弱转强(竞价)'
    strategy_name = 'weak_to_strong'
    backtest_candidates = [
        _R + 'a_share__weak_to_strong_v2',
        _R + 'a_share__weak_to_strong_v1',
        _R + 'csi300__weak_to_strong_v1',
    ]
