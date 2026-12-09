#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""大盘阶段分析策略（market_regime_strategy）配置类。

策略思路：直接基于"股票点数"与"大盘点数"的波动，在 5/10/15/30 个交易日等多个
观察窗口上，把大盘划分为三个阶段，找出三种能力兼备的"强势票"：
  - 大盘下跌(调整)时能"抗跌"：股票跌幅小于大盘(超额收益 > 0)
  - 大盘震荡时能"进攻"：股票自身仍上涨(绝对收益 > 0)
  - 大盘上升时能"主动共振"：股票涨幅不低于大盘(超额收益 >= 0)

注："天数"均指交易日。
"""
from dataclasses import dataclass, field, asdict
from typing import Dict, List, Optional, Any


@dataclass
class MarketRegimeConfig:
    """大盘阶段分析策略配置。

    windows: 观察窗口(交易日)，暂定 [5, 10, 15, 30]。
    regime_threshold_pct: 大盘阶段划分阈值(%)，|大盘涨跌幅|<=阈值=震荡，>阈值=上升，<-阈值=下跌。
    """

    windows: List[int] = field(default_factory=lambda: [5, 10, 15, 30])
    regime_threshold_pct: float = 2.0

    # 三种能力权重(默认等权)
    down_weight: float = 1.0        # 抗跌(大盘下跌时)
    sideways_weight: float = 1.0    # 进攻(大盘震荡时)
    up_weight: float = 1.0          # 共振(大盘上升时)

    # 回测信号阈值: score(%) 高于该值即视为一个"强势信号日"
    signal_threshold: float = 25.0

    # 信号须三能力兼备(抗跌+进攻+共振，无对应窗口则跳过该能力)
    require_strong: bool = True

    # 入场模式: 'cross' = 首次进入强势区(前一日非强势)才会触发，'any' = 任意强势日
    entry_mode: str = 'cross'

    # 信号去重: 同一股票两次信号之间至少间隔 N 个交易日
    dedup_days: int = 20

    # 回测卖出模式: 'stop' = 盘中跌-8%止损 + 最大持有期;
    #   'fixed_hold' = 固定持有 max_hold_days 个交易日（无止损）
    exit_mode: str = 'fixed_hold'
    # 回测卖出(stop 模式): 当天盘中跌破昨收 x (1 - drop_exit_pct/100) 即按该价卖出
    drop_exit_pct: float = 8.0
    # 最大持有期(交易日): stop 模式未触发止损则持有到期；fixed_hold 模式即固定持有期
    max_hold_days: int = 20

    # 实时扫描窗口
    recent_days: int = 1

    # 数据需求
    min_history_days: int = 30

    @classmethod
    def from_dict(cls, d):
        d = d or {}
        fields = cls.__dataclass_fields__
        kwargs = dict((k, v) for k, v in d.items() if k in fields)
        return cls(**kwargs)

    def to_dict(self):
        return asdict(self)
