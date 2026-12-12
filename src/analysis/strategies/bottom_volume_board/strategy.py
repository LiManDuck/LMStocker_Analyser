#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""底部爆量涨停首板 + 量能不萎缩 + 震荡 —— Strategy 接口适配。"""
from typing import Optional, List
import numpy as np

from ..base import Strategy, StrategyResult, StrategySignal
from .config import BottomVolumeConfig
from .signal import find_signals, evaluate_day, _prepare


class BottomVolumeBoardStrategy(Strategy):
    name = 'bottom_volume_board'
    display_name = '底部爆量首板(震荡埋伏)'
    description = '底部爆量涨停首板后量能不萎缩、不破首板开盘价、震荡未加速，埋伏后续连板'
    lookback_days = 90

    def __init__(self):
        super().__init__()
        self.config: BottomVolumeConfig = self._build_config()

    def _build_config(self) -> BottomVolumeConfig:
        return BottomVolumeConfig.from_dict(self.params or {})

    def compute(self, code, history, benchmark_closes=None):
        p = _prepare(code, history, self.config)
        if p is None:
            return None
        n = p['n']
        v = None
        for i in range(n - 1, max(self.config.min_history_days, n - self.config.recent_days) - 1, -1):
            v = evaluate_day(code, i, p, self.config)
            if v is not None:
                break
        if v is None:
            return None
        detail = ('首板 %s(开%.2f) 量比%.1f 维持%.1f 底部位%.2f 后%d日 涨%.1f%% 最高%.1f%%' % (
            v['board_date'], v['board_open'], v['vol_ratio'], v['sustain_ratio'],
            v['bottom_pos'], v['days_after'], v['gain_since_board'], v['max_gain']))
        return StrategyResult(code=code, score=float(v['vol_ratio']), values=v, detail=detail)

    def generate_signals(self, code, history, benchmark_closes=None):
        return find_signals(code, history, self.config, restrict_recent=False)

    @property
    def signal_threshold(self):
        return float(self.config.vol_mult)
