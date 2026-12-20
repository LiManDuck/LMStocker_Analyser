#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
动量/突破策略 —— 策略无关的插件化基类与公共工具。

设计要点（满足"所有策略都要有回测接口与 pipeline"的要求）：
- 每个策略同时提供两条入口：
    * compute(code, history)              → 实时打分：用"截至今天"的历史给出一个分值，用于选股/邮件报告。
    * generate_signals(code, history)     → 回测入口：在整段历史上枚举每一个"信号触发日"，用于回测 pipeline。
- 参数全部从 config/strategy_config.py 注入，不在代码里写死常量。
- 统一返回 StrategyResult / StrategySignal，保证 registry 和 backtest 可以"策略无关"地复用。
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any

import numpy as np

import sys
import os
sys.path.append(os.path.join(os.path.dirname(__file__), '..', '..', '..'))
from config.strategy_config import STRATEGY_PARAMS


# ----------------------------- 公共工具函数 -----------------------------

def slice_mean(arr: np.ndarray, start_from_end: int, length: int) -> Optional[float]:
    """从数组末尾向前取长度为 length 的窗口（起点距末尾 start_from_end），求均值。

    例：slice_mean(closes, 11, 20) → closes[-31:-11] 的均值（用于12-1月动量起点）。
    """
    if arr is None:
        return None
    n = len(arr)
    end = n - start_from_end
    start = end - length
    if start < 0 or end <= start or end <= 0:
        return None
    seg = arr[start:end]
    return float(np.mean(seg)) if len(seg) else None


def pct_change(arr: np.ndarray, back: int, from_end: int = 0) -> Optional[float]:
    """(arr[end-1] / arr[end-1-back] - 1)，带边界保护。from_end=0 取最末元素。"""
    if arr is None:
        return None
    n = len(arr)
    i = n - 1 - from_end
    j = i - back
    if j < 0 or arr[j] == 0:
        return None
    return float(arr[i] / arr[j] - 1.0)


# ----------------------------- 数据结构 -----------------------------

@dataclass
class StrategyResult:
    """单只股票的实时打分结果。"""
    code: str
    score: float                                  # 综合得分，越高越优（无信号时为 -inf）
    values: Dict[str, float] = field(default_factory=dict)  # 展示用明细
    detail: str = ''


@dataclass
class StrategySignal:
    """单只股票在某历史时刻的"信号触发"（用于回测）。"""
    code: str
    signal_date: str                              # 触发日（K线日期）
    signal_index: int                             # 触发日在 history 中的下标（0-based）
    score: float
    values: Dict[str, float] = field(default_factory=dict)


# ----------------------------- 基类 -----------------------------

class Strategy(ABC):
    """所有策略的抽象基类。

    子类必须实现：
      - compute()           实时打分
      - generate_signals()  历史信号枚举（回测用）
    并在类属性里声明 name / display_name / description / lookback_days。
    """

    # 子类覆盖
    name: str = 'base'
    display_name: str = '基类策略'
    description: str = ''
    lookback_days: int = 60
    defaults: Dict[str, Any] = {}

    def __init__(self):
        # 注入可配置参数；子类可读取 self.params
        self.params: Dict[str, Any] = {**self.defaults, **STRATEGY_PARAMS.get(self.name, {})}

    def _p(self, key: str, default):
        """取可配置参数：优先 config/strategy_config.STRATEGY_PARAMS 覆盖，
        否则用策略文件内定义的常量默认值（方便直接在策略文件顶部修改）。"""
        return self.params.get(key, default)

    # 实时打分 ----------------------------------------------------------
    @abstractmethod
    def compute(self, code: str, history, benchmark_closes: Optional[np.ndarray] = None) -> Optional[StrategyResult]:
        """用"截至最新"的历史给出分值。无信号/数据不足返回 None。

        history 为 StockHistory 对象（含 closes/volumes/highs/lows/dates），
        或向后兼容地接收裸 closes ndarray。
        """

    # 回测信号枚举 ------------------------------------------------------
    def generate_signals(self, code: str, history, benchmark_closes: Optional[np.ndarray] = None) -> List[StrategySignal]:
        """在整段历史上枚举所有信号触发日。

        默认实现：把 history 逐日截断，对每个截断点调用 compute()，
        若分值越过 signal_threshold 则记为一个信号。
        子类若能用更高效的方式直接定位触发日（如放量突破），应覆盖本方法。
        """
        threshold = float(getattr(self, 'signal_threshold', self.params.get('signal_threshold', 0.0)))
        signals: List[StrategySignal] = []
        if history is None:
            return signals
        closes = history.closes if hasattr(history, 'closes') else history
        if closes is None or len(closes) < self.lookback_days:
            return signals
        n = len(closes)

        for end in range(self.lookback_days, n + 1):
            sliced = _HistorySlice(history, end)
            # 基准也按"截至 end"对齐：已按个股日期对齐，禁止用尾段未来基准
            bench_slice = None
            if benchmark_closes is not None and len(benchmark_closes) >= end:
                bench_slice = benchmark_closes[:end]
            res = self.compute(code, sliced, bench_slice)
            if res is None or res.score is None:
                continue
            if res.score > threshold:
                idx = end - 1
                date = history.dates[idx] if hasattr(history, 'dates') and idx < len(history.dates) else str(idx)
                signals.append(StrategySignal(
                    code=code, signal_date=date, signal_index=idx,
                    score=res.score, values=dict(res.values),
                ))
        return signals

    # 辅助 --------------------------------------------------------------
    def _check_lookback(self, history) -> bool:
        if history is None:
            return False
        closes = history.closes if hasattr(history, 'closes') else history
        return closes is not None and len(closes) >= self.lookback_days

    def __repr__(self):
        return f"<Strategy {self.name} params={self.params}>"


class _HistorySlice:
    """轻量代理：让逐日截断后的对象仍拥有 closes/volumes/highs/lows/dates。"""
    __slots__ = ('closes', 'volumes', 'highs', 'lows', 'opens', 'dates')

    def __init__(self, full, end: int):
        def _take(attr):
            arr = getattr(full, attr, None)
            return arr[:end] if arr is not None else None
        self.closes = _take('closes')
        self.volumes = _take('volumes')
        self.highs = _take('highs')
        self.lows = _take('lows')
        self.opens = _take('opens')
        dates = getattr(full, 'dates', None)
        self.dates = dates[:end] if dates else []

    def __len__(self):
        return len(self.closes) if self.closes is not None else 0
