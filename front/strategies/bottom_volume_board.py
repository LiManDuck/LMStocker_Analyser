#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""底部爆量首板(震荡埋伏) —— 前端页面生成器。"""
from .base import BaseGenerator


class BottomVolumeBoardGenerator(BaseGenerator):
    name = 'bottom_volume_board'
    display = '底部爆量首板(埋伏)'
    strategy_name = 'bottom_volume_board'
    backtest_candidates = []
