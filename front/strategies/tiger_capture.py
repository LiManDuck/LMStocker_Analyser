#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""底部双涨停(虎捕) —— 前端页面生成器。"""
from .base import BaseGenerator


class TigerCaptureGenerator(BaseGenerator):
    name = 'tiger_capture'
    display = '底部双涨停(虎捕)'
    strategy_name = 'tiger_capture'
    backtest_candidates = [
        'src/analysis/strategies/tiger_capture/recall_answer/a_share__tiger_capture_v3',
        'src/analysis/strategies/tiger_capture/recall_answer/csi300__tiger_capture_v3',
    ]

