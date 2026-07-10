#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""量化火车轨策略 -- Strategy 接口适配层。

将 signal.find_signals / check_latest 包装为 base.Strategy 子类，供 registry 实时选股/
邮件报告与回测 pipeline 复用。

横截面 RPS 注入：
  实盘扫描前，由 registry 预算全市场 RPS 矩阵，把查找函数挂到 self._rps_lookup。
  compute()/generate_signals() 读取之；未挂载时用单股近似兜底（仅供单股测试）。
"""

from typing import Optional, List, Callable
import numpy as np

from ..base import Strategy, StrategyResult, StrategySignal
from .config import RailroadConfig
from .signal import find_signals, check_latest


class RailroadStrategy(Strategy):
    name = 'railroad_strategy'
    display_name = '量化火车轨(顺向火车轨)'
    description = ('陶博士SXHCG公式: RPS120+RPS250>185(全市场横截面) + 均线多头排列'
                   ' + 小回撤 + 右侧趋势 + 信号去重')
    lookback_days = 270

    def __init__(self):
        super().__init__()
        self.config: RailroadConfig = self._build_config()
        # 横截面 RPS 查找函数（由 registry 在全市场扫描前注入；None=单股近似兜底）
        self._rps_lookup: Optional[Callable] = None

    def _build_config(self) -> RailroadConfig:
        p = self.params or {}
        return RailroadConfig.from_dict(p)

    # ---------- 实时打分（最新日是否满足 SXHCG，无去重，对齐陶博士每日选股）----------
    def compute(self, code: str, history,
                benchmark_closes: Optional[np.ndarray] = None) -> Optional[StrategyResult]:
        values = check_latest(code, history, self.config,
                              rps_lookup=self._rps_lookup,
                              benchmark_closes=benchmark_closes)
        if values is None:
            return None
        return StrategyResult(
            code=code,
            score=float(values.get('rps_sum', 0.0)),
            values=values,
            detail=(f"火车轨: RPS120={values.get('rps120'):.0f} "
                    f"RPS250={values.get('rps250'):.0f} (和={values.get('rps_sum'):.0f}) "
                    f"收={values.get('close'):.2f} 距250高={values.get('close_to_250d_high'):.1f}%")
        )

    # ---------- 回测信号枚举（带去重）----------
    def generate_signals(self, code: str, history,
                         benchmark_closes: Optional[np.ndarray] = None) -> List[StrategySignal]:
        return find_signals(code, history, self.config, restrict_recent=False,
                            rps_lookup=self._rps_lookup,
                            benchmark_closes=benchmark_closes)

    @property
    def signal_threshold(self) -> float:
        return self.config.rps_sum_min
