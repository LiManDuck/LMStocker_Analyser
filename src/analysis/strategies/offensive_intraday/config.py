#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""进攻型分时策略（offensive_intraday）配置类。

策略：用 1 分钟级别数据，在 3 日窗口内统计「进攻型分时」的次数与上涨幅度，
      并按强弱分排序；信号日次日开盘买入，短线持有。

核心公式见 formula.py：
  - 一次进攻型分时脉冲 = 1分钟低点->高点拉升 >= pulse_min_pct（默认2个点）
  - 窗口进攻型结构 = 逐波抬高（高点更高 + 回落低点更高）
  - 强弱分 = weight_n*脉冲数 + weight_amp*总拉升% + weight_struct*抬高比例
"""
from dataclasses import dataclass, field, asdict
from typing import Dict, List, Optional, Any


@dataclass
class OffensiveIntradayConfig:
    # === 数据 ===
    period: str = '1'               # 分钟周期
    window_days: int = 3            # 观测窗口(交易日)

    # === 脉冲公式 ===
    pulse_min_pct: float = 2.0      # 单次脉冲最小涨幅(个点)
    reversal_pct: float = 2.0       # ZigZag 反转阈值(回调多深才切分两次脉冲)

    # === 进攻型门槛（用户要求：逐波抬高为必需）===
    min_pulses: int = 2             # 窗口内最少脉冲数(至少2次才能"下一次比上一次高")
    min_raise_ratio: float = 1.0    # 逐波抬高比例下限(1.0=每次都必须抬高)

    # === 强弱分权重 ===
    weight_n: float = 2.0
    weight_amp: float = 1.0
    weight_struct: float = 10.0

    # === 回测卖出 ===
    exit_mode: str = 'fixed_hold'   # fixed_hold / stop
    max_hold_days: int = 1          # 固定持有 / 最大持有期(交易日)
    drop_exit_pct: float = 8.0      # stop 模式：盘中跌破昨收 x (1-X%) 卖出

    # === 实时扫描 ===
    recent_days: int = 1            # compute 要求信号日落在最近 N 个交易日内

    @classmethod
    def from_dict(cls, d):
        d = d or {}
        fields = cls.__dataclass_fields__
        kwargs = dict((k, v) for k, v in d.items() if k in fields)
        return cls(**kwargs)

    def to_dict(self):
        return asdict(self)
