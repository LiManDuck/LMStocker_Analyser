#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""大盘阶段分析策略 —— Strategy 接口适配层。

将 signal.check_latest / find_signals 包装为 base.Strategy 子类，供 registry 实时选股、
邮件报告与通用回测 pipeline 复用。需要 benchmark_closes（大盘指数收盘价序列）。
"""
from typing import Optional, List
import numpy as np

from ..base import Strategy, StrategyResult, StrategySignal
from .config import MarketRegimeConfig
from .signal import check_latest, find_signals, find_entry_signals


class MarketRegimeStrategy(Strategy):
    name = 'market_regime_strategy'
    display_name = '大盘阶段分析(抗跌/进攻/共振)'
    description = ('按5/10/15/30日窗口划分大盘(下跌/震荡/上升)，选出大盘跌时抗跌、'
                   '震荡时进攻、上升时共振的强势票')
    lookback_days = 30

    def __init__(self):
        super().__init__()
        self.config: MarketRegimeConfig = self._build_config()

    def _build_config(self) -> MarketRegimeConfig:
        return MarketRegimeConfig.from_dict(self.params or {})

    def compute(self, code: str, history,
                benchmark_closes: Optional[np.ndarray] = None) -> Optional[StrategyResult]:
        values = check_latest(code, history, self.config, benchmark_closes=benchmark_closes)
        if values is None:
            return None
        # 与回测信号门槛对齐：score > threshold 且(require_strong)三能力兼备
        if values.get('score_pct', 0.0) <= self.config.signal_threshold:
            return None
        if self.config.require_strong and not values.get('is_strong', False):
            return None
        return StrategyResult(
            code=code,
            score=float(values.get('score_pct', 0.0)),
            values=values,
            detail=("大盘阶段: 平均超额%+.2f%% 个股%+.2f%% 大盘%+.2f%% | 抗跌=%s 进攻=%s 共振=%s | %s" % (
                values.get('avg_excess_pct', 0.0),
                values.get('avg_stock_ret_pct', 0.0),
                values.get('avg_market_ret_pct', 0.0),
                '是' if values.get('resist') else '否',
                '是' if values.get('attack') else '否',
                '是' if values.get('resonate') else '否',
                values.get('detail', ''),
            ))
        )

    def generate_signals(self, code: str, history,
                         benchmark_closes: Optional[np.ndarray] = None) -> List[StrategySignal]:
        return find_entry_signals(code, history, self.config,
                                  benchmark_closes=benchmark_closes)

    @property
    def signal_threshold(self) -> float:
        return self.config.signal_threshold
