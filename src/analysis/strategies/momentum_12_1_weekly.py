#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
12-1 周动量策略（平均价 + 市场基线调整）。

与 momentum_12_1 相同的思路，时间尺度改为周：
    12 周 ≈ 60 个交易日，1 周 ≈ 5 个交易日，端点用 ENTRY_LEN(5) 日均价平滑。
    entry = mean(closes 距末尾 ENTRY_FROM_END 起、长 ENTRY_LEN 的窗口)  # 约12周前
    exit  = mean(closes 距末尾 EXIT_FROM_END 起、长 EXIT_LEN 的窗口)    # 约1周前(跳过最近5日)
    raw_mom = exit / entry - 1
    excess_mom = raw_mom - 基准同窗口动量

回测：沿用基类 generate_signals() —— 当 excess_mom > SIGNAL_THRESHOLD(默认3%) 时触发信号。
"""
from typing import Optional
import numpy as np

from .base import Strategy, StrategyResult, slice_mean


# === 可配置常量（默认值；可在 config/strategy_config.py 的 STRATEGY_PARAMS['momentum_12_1_weekly'] 中同名键覆盖）===
SIGNAL_THRESHOLD = 0.03      # 超额动量>3% 视为回测买入信号
LOOKBACK_DAYS = 70           # 所需最小历史日数
ENTRY_FROM_END = 60          # entry 区间终点距末端的偏移
ENTRY_LEN = 5                # entry 区间长度(5日均价平滑)
EXIT_FROM_END = 5            # exit 区间终点距末端偏移(跳过最近5日)
EXIT_LEN = 5                 # exit 区间长度


class Momentum12_1Weekly(Strategy):
    name = 'momentum_12_1_weekly'
    display_name = '12-1周动量'
    description = '过去12周(剔除最近1周)平均价动量，相对沪深300基线调整'

    def __init__(self):
        super().__init__()
        self.signal_threshold: float = float(self._p('signal_threshold', SIGNAL_THRESHOLD))
        self.lookback_days: int = int(self._p('lookback_days', LOOKBACK_DAYS))
        self.entry_from_end: int = int(self._p('entry_from_end', ENTRY_FROM_END))
        self.entry_len: int = int(self._p('entry_len', ENTRY_LEN))
        self.exit_from_end: int = int(self._p('exit_from_end', EXIT_FROM_END))
        self.exit_len: int = int(self._p('exit_len', EXIT_LEN))

    def compute(self, code: str, history,
                benchmark_closes: Optional[np.ndarray] = None) -> Optional[StrategyResult]:
        closes = history.closes if hasattr(history, 'closes') else history
        if not self._check_lookback(closes):
            return None

        entry = slice_mean(closes, self.entry_from_end, self.entry_len)
        exit_ = slice_mean(closes, self.exit_from_end, self.exit_len)
        if entry is None or exit_ is None or entry <= 0:
            return None
        raw_mom = exit_ / entry - 1

        mkt_mom = None
        excess_mom = raw_mom
        if benchmark_closes is not None and len(benchmark_closes) >= self.lookback_days:
            m_entry = slice_mean(benchmark_closes, self.entry_from_end, self.entry_len)
            m_exit = slice_mean(benchmark_closes, self.exit_from_end, self.exit_len)
            if m_entry and m_exit and m_entry > 0:
                mkt_mom = m_exit / m_entry - 1
                excess_mom = raw_mom - mkt_mom

        return StrategyResult(
            code=code,
            score=excess_mom,
            values={
                'raw_momentum': raw_mom * 100,
                'market_momentum': (mkt_mom * 100) if mkt_mom is not None else 0.0,
                'excess_momentum': excess_mom * 100,
            },
            detail=f"12-1周动量: 原始{raw_mom*100:+.2f}% 基线{(mkt_mom*100) if mkt_mom is not None else 0:+.2f}% 超额{excess_mom*100:+.2f}%"
        )
