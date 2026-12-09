#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""弱转强策略 —— Strategy 接口适配层。

将 signal.find_signals 包装为 base.Strategy 子类，供 registry 实时选股、邮箱报告
与通用回测 pipeline 复用。
"""
from typing import Optional, List
import numpy as np

from ..base import Strategy, StrategyResult, StrategySignal
from .config import WeakToStrongConfig
from .signal import find_signals


class WeakToStrongStrategy(Strategy):
    name = 'weak_to_strong'
    display_name = '弱转强(竞价爆量高开)'
    description = '昨日收绿线的近期涨停热门票，今日竞价高开大于等于1个点且放量，弱转强短线'
    lookback_days = 10

    def __init__(self):
        super().__init__()
        self.config: WeakToStrongConfig = self._build_config()

    def _build_config(self) -> WeakToStrongConfig:
        return WeakToStrongConfig.from_dict(self.params or {})

    def compute(self, code, history, benchmark_closes=None):
        signals = find_signals(code, history, self.config, restrict_recent=True)
        if not signals:
            return None
        best = max(signals, key=lambda s: s.score)
        v = best.values
        detail = '弱转强: %s 高开%+.2f%% 量比%.2fx 近5日涨停%d次/近10日%d次' % (
            best.signal_date, v.get('open_up_pct', 0.0), v.get('vol_ratio', 0.0),
            int(v.get('limit_up_5d', 0)), int(v.get('limit_up_10d', 0)))
        return StrategyResult(
            code=code,
            score=best.score,
            values=v,
            detail=detail,
        )

    def generate_signals(self, code, history, benchmark_closes=None):
        return find_signals(code, history, self.config, restrict_recent=False)

    @property
    def signal_threshold(self):
        return float(self.config.win1_min)
