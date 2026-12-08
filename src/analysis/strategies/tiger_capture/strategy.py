#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""tiger_capture 策略 —— Strategy 接口适配层。

将 signal.find_signals 包装为 base.Strategy 子类，供 registry 实时选股、邮件报告
与通用回测 pipeline 复用。底部两次涨停（含防二波 + 量要求，v2）。
"""
from typing import Optional, List
import numpy as np

from ..base import Strategy, StrategyResult, StrategySignal
from .config import TigerCaptureConfig
from .signal import find_signals


class TigerCaptureStrategy(Strategy):
    name = 'tiger_capture'
    display_name = 'tiger_capture(底部两次涨停)'
    description = ('底部两次涨停(v2)：A、B 各一次涨停，间隔10~90交易日，洗盘不破A开盘5个点，'
                   '防二波(中间高点不高于A最高5个点) + 量要求(B量>=1.5xA量)')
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
            detail=("tiger_capture: B日%s(涨停%+.2f%%) A日%s 间隔%d日 "
                    "破位%.2f%% 中间高点%.2f%% 量比%.2fx" % (
                        best.signal_date, v.get('b_change', 0.0),
                        v.get('a_date'), int(v.get('interval', 0)),
                        v.get('break_pct', 0.0), v.get('mid_high_pct', 0.0),
                        v.get('vol_ratio', 0.0),
                    ))
        )

    def generate_signals(self, code: str, history,
                         benchmark_closes: Optional[np.ndarray] = None) -> List[StrategySignal]:
        return find_signals(code, history, self.config, restrict_recent=False)
