#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""tiger_capture 策略 —— Strategy 接口适配层。

将 signal.find_signals 包装为 base.Strategy 子类，供 registry 实时选股、邮件报告
与通用回测 pipeline 复用。无成交量要求，仅依据"底部两次涨停"形态。
"""
from typing import Optional, List
import numpy as np

from ..base import Strategy, StrategyResult, StrategySignal
from .config import TigerCaptureConfig
from .signal import find_signals


class TigerCaptureStrategy(Strategy):
    name = 'tiger_capture'
    display_name = 'tiger_capture(底部两次涨停)'
    description = ('底部两次涨停：A、B 各一次涨停，间隔10~90交易日，'
                   'A→B 洗盘最低价不破 A 开盘价超过5个点(允许5个点破位)')
    lookback_days = 90

    def __init__(self):
        super().__init__()
        self.config: TigerCaptureConfig = self._build_config()

    def _build_config(self) -> TigerCaptureConfig:
        return TigerCaptureConfig.from_dict(self.params or {})

    def compute(self, code: str, history,
                benchmark_closes: Optional[np.ndarray] = None) -> Optional[StrategyResult]:
        signals = find_signals(code, history, self.config, restrict_recent=True)
        if not signals:
            return None
        best = max(signals, key=lambda s: s.score)
        v = best.values
        return StrategyResult(
            code=code,
            score=best.score,
            values=v,
            detail=("tiger_capture: B日%s(涨停%+.2f%%) A日%s(涨停%+.2f%%) 间隔%d日 "
                    "破位%.2f%%" % (
                        best.signal_date, v.get('b_change', 0.0),
                        v.get('a_date'), v.get('a_change', 0.0),
                        int(v.get('interval', 0)), v.get('break_pct', 0.0),
                    ))
        )

    def generate_signals(self, code: str, history,
                         benchmark_closes: Optional[np.ndarray] = None) -> List[StrategySignal]:
        return find_signals(code, history, self.config, restrict_recent=False)
