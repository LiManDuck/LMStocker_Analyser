#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""tiger 策略配置类（开发任务2 阶段2 子任务1）。

一个策略存在多个变体（常量变化），故抽出配置类：
- TigerConfig:   信号检测参数（第一次/第二次大涨的涨幅、量比、间隔、洗盘约束等）
- ReturnConfig:  收益计算参数（买入时机、卖出时机、持有天数、交易成本）

注：以下"天数"均指交易日（周五→下周一算连续 1 天）。
"""
from dataclasses import dataclass, field, asdict
from typing import Optional, List, Dict, Any


@dataclass
class TigerConfig:
    """tiger 策略信号检测配置。

    默认值对齐开发任务2 阶段2 spec：
      第一次大涨 A: 涨幅>7%、量≥过去60日均量×2、且收盘>过去60日平均收盘(突破近期均值)
      第二次大涨 B: 在 A 后50个交易日内、量≥A量×1.5、(收盘>A最高=突破)
      洗盘期: A→B 间任一日最低价不低于 A 开盘价（跌破A开盘=破位失败）
    """
    # --- 第一次大涨 A ---
    first_change_pct: float = 7.0           # A 当日涨幅 > 该值(%)
    volume_avg_days: int = 60               # A 量对比过去 N 个交易日均量
    volume_mult: float = 2.0                # A 量 ≥ 过去 N 日均量 × 该倍数
    breakout_above_avg: bool = True         # A 收盘须 > 过去 N 日平均收盘价（阶段2默认条件）

    # --- A→B 间隔与第二次大涨 B ---
    max_interval_days: int = 50             # B 须在 A 后 N 个交易日内
    retest_volume_mult: float = 1.5         # B 量 ≥ A 量 × 该倍数
    second_change_pct: Optional[float] = None  # B 涨幅阈值；None=沿用 first_change_pct
    b_volume_breakout: bool = True          # B 须自身也是放量大涨日(vol≥volume_mult×过去N日均量)。
                                            # 阶段2 spec "新的放量大涨" + 旧 taiger 行为；True=忠实spec且提质
    breakout_high: bool = True              # B 收盘须 > A 最高（突破 A 高点；策略名"突破"语义）

    # --- 洗盘期约束 ---
    # 核心约束（用户 review 点1 / 阶段2 spec 默认）：A→B 洗盘期任一日最低价不得低于 A 当日开盘价。
    # 始终生效(不受 washout_enabled 影响)，比"不破A低点"更严(open≥low，已含后者)。
    no_break_a_open: bool = True
    washout_enabled: bool = True
    washout_mode: str = 'a_open'            # 'a_open': 已被核心 no_break_a_open 覆盖(冗余)
                                            # 'depth' : 在核心之上叠加"A→B最低 ≤ A收盘×(1+depth/100)"
    washout_min_drawdown_pct: float = -3.0  # washout_mode='depth' 时的回撤阈值(%)

    # --- 底部前提（阶段1标定用；阶段2 spec 未要求，默认关）---
    bottom_enabled: bool = False
    bottom_lookback: int = 60
    bottom_quantile: float = 0.6

    # --- 实时扫描窗口 ---
    recent_days: int = 3                    # compute() 要求 B 落在最近 N 个交易日内

    # --- 流动性过滤（过滤小盘股，用户阶段2 review 建议；经全池回测验证显著提质）---
    # min_avg_turnover: B 前 turnover_lookback 个交易日的"平均日成交额(元)"下限；0=不过滤。
    # 成交额 = volume×100×close（腾讯 fqkline volume 单位为"手"，×100 得股数）。
    # 全池回测(va=40/60, 成交额≥5亿)：f2 胜率 46.5%→52-53%，均收 +0.23%→+1.27~1.37%。
    min_avg_turnover: float = 0.0
    turnover_lookback: int = 20

    @classmethod
    def from_dict(cls, d: Optional[Dict[str, Any]]) -> 'TigerConfig':
        """从字典构造，仅取本类定义的字段，忽略未知键。"""
        d = d or {}
        fields = cls.__dataclass_fields__
        kwargs = {k: v for k, v in d.items() if k in fields}
        return cls(**kwargs)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ReturnConfig:
    """收益计算配置（开发任务2 阶段2 子任务1）。

    买入/卖出时机 + 持有天数。阶段2 spec：
      "出现信号后第二天开盘买入，第三天开盘卖出还是第四天开盘卖出（持有两天）"
    → 默认 buy_mode='b1_open'(B+1开盘买)、sell_mode='open'(卖出日开盘卖) = 开盘到开盘。
    forward_days=[1,2,3] 分别对应持有 1/2/3 个交易日后卖出。
    """
    buy_mode: str = 'b1_open'               # 'b1_open'(B+1开盘) / 'b1_close'(B+1收盘) / 'b_close'(B收盘)
    sell_mode: str = 'open'                 # 'open'(卖出日开盘) / 'close'(卖出日收盘)
    forward_days: List[int] = field(default_factory=lambda: [1, 2, 3])
    cost_bps: float = 5.0                   # 单边交易成本(bps)，往返扣 2×cost

    @classmethod
    def from_dict(cls, d: Optional[Dict[str, Any]]) -> 'ReturnConfig':
        d = d or {}
        fields = cls.__dataclass_fields__
        kwargs = {k: v for k, v in d.items() if k in fields}
        return cls(**kwargs)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
