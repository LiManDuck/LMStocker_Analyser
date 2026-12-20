#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""底部双涨停(虎捕) —— 前端页面生成器（多版本回测）。"""
from .base import BaseGenerator


_R = 'src/analysis/strategies/tiger_capture/recall_answer/'


class TigerCaptureGenerator(BaseGenerator):
    name = 'tiger_capture'
    display = 'Tiger · 底部双涨停'
    strategy_name = 'tiger_capture'
    backtest_candidates = [
        _R + 'main_board__tiger_capture_v4',
        _R + 'a_share__tiger_capture_v3',
        _R + 'a_share__tiger_capture_v2',
        _R + 'csi300__tiger_capture_v3',
        _R + 'csi300__tiger_capture_v2',
        _R + 'csi300__tiger_capture_v1',
    ]
