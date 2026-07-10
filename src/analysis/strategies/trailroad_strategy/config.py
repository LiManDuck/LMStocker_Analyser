#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""量化火车轨（顺向火车轨）策略配置类。

基于陶博士"顺向火车轨"技术指标公式（2.0/3.0版本），拆解为四个条件组 + 可选换手率过滤:

  SXHCG1 (RPS条件): RPS120 + RPS250 > rps_sum_min (默认185)
  SXHCG2 (均线条件): 收盘站在MA20上方 + 长期均线(250/200MA)持续站上 + 短期均线(20/10MA)紧贴
  SXHCG3 (回撤条件): 20日内最大回撤≤25% + 收盘距250日高点≥80%
  SXHCG4 (趋势条件): 均线上升 + MA10≥MA20 (或近期持续)，保证右侧趋势
  SXHCG5 (换手率v3.0): 日换手率<10%

信号去重: BARSSINCEN(SXHCG, signal_dedup_bars)=0，即信号出现后在 N 日内不再重复。

注: RPS(股价相对强度) 为截面对比指标，需对全市场股票在同一交易日排名;
    本策略提供两种模式:
    - 截面RPS: 全市场按120/250日回报排序取百分位(回测可用，但耗时)
    - 近似RPS: 用股票自身回报与基准(沪深300)对比的简化版(实时选股用)

天数均指交易日。
"""

from dataclasses import dataclass, field, asdict
from typing import Dict, Optional, Any, List


@dataclass
class RailroadConfig:
    """量化火车轨策略信号检测配置。

    默认值对齐陶博士2.0/3.0 公式。
    """

    # === SXHCG1: RPS条件 ===
    rps_sum_min: float = 185.0           # RPS120 + RPS250 最低和 (陶博士: 185，可调 180~185)
    rps_mode: str = 'cross_sectional'    # 'cross_sectional'(截面排名) / 'approximate'(相对基准近似)
    rps_120_days: int = 120
    rps_250_days: int = 250

    # === SXHCG2: 均线条件 ===
    # SXHCG20: 收盘站上20日线
    c_above_ma20: bool = True
    # SXHCG21: 过去N天收盘高于250日线的天数 ≥ M
    c_above_ma250_lookback: int = 30
    c_above_ma250_min_days: int = 25      # 可调 25~30
    # SXHCG22: 过去N天收盘高于200日线的天数 ≥ M
    c_above_ma200_lookback: int = 30
    c_above_ma200_min_days: int = 25      # 可调 25~30
    # SXHCG23: 过去N天收盘高于20日线的天数 ≥ M
    c_above_ma20_lookback: int = 10
    c_above_ma20_min_days: int = 9
    # SXHCG24: 过去N天收盘高于10日线和20日线的天数都 ≥ M
    c_above_ma10_short_lookback: int = 4
    c_above_ma10_short_min_days: int = 3
    c_above_ma20_short_lookback: int = 4
    c_above_ma20_short_min_days: int = 3

    # === SXHCG3: 回撤条件 ===
    # SXHCG31: 过去20天内的最大回撤不超过 max_drawdown_20d
    max_drawdown_20d: float = 0.25        # 可调: 宽松0.25~严格0.15
    # SXHCG32: 收盘价 / 250日最高价 > close_to_250d_high_min
    close_to_250d_high_min: float = 0.80  # 可调: 0.75~0.85

    # === SXHCG4: 趋势条件 ===
    # SXHCG41: 过去N天20日线一直上升 且 MA10 ≥ MA20
    ma20_rising_lookback: int = 5         # 可调 5~15
    ma10_above_ma20_lookback: int = 5     # 可调 5~15
    # SXHCG42 (可选替代): MA10上升 + MA20上升 + MA10≥MA20
    ma10_rising: bool = True
    ma20_rising: bool = True
    ma10_above_ma20: bool = True
    # SXHCG4 = SXHCG41 OR SXHCG42
    use_sxhc42: bool = True               # True=OR模式(更宽松)，False=只用SXHCG41

    # === SXHCG5: 换手率限制(v3.0) ===
    enable_turnover_filter: bool = False  # 默认关(对齐2.0)；开启=3.0
    max_turnover_rate: float = 10.0       # 日换手率<10%

    # === 信号去重 (BARSSINCEN 模拟) ===
    signal_dedup_bars: int = 8            # 信号出现后 N 日内不再重复触发 (陶博士: 8~15)

    # === 实时扫描 ===
    recent_days: int = 3                  # compute() 要求信号落在最近 N 个交易日内

    # === 流动性过滤(可选) ===
    min_avg_turnover: float = 0.0         # B前20日平均日成交额下限(元)；0=不过滤
    turnover_lookback: int = 20

    # === 数据需求（此策略需要~270日K线：250MA + 250日最高 + lookback缓冲）===
    min_history_days: int = 270

    @classmethod
    def from_dict(cls, d: Optional[Dict[str, Any]]) -> 'RailroadConfig':
        d = d or {}
        fields = cls.__dataclass_fields__
        kwargs = {k: v for k, v in d.items() if k in fields}
        return cls(**kwargs)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ReturnConfig:
    """收益计算配置（与 tiger_strategy 共享相同结构）。

    买入/卖出时机 + 持有天数。
    """
    buy_mode: str = 'b1_open'             # 'b1_open'(信号日次日开盘) / 'b1_close'(次日收盘) / 'b_close'(当日收盘)
    sell_mode: str = 'open'               # 'open'(卖出日开盘) / 'close'(卖出日收盘)
    forward_days: List[int] = field(default_factory=lambda: [1, 2, 3, 5, 10])
    cost_bps: float = 5.0                 # 单边交易成本(bps)，往返扣 2×cost

    @classmethod
    def from_dict(cls, d: Optional[Dict[str, Any]]) -> 'ReturnConfig':
        d = d or {}
        fields = cls.__dataclass_fields__
        kwargs = {k: v for k, v in d.items() if k in fields}
        return cls(**kwargs)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
