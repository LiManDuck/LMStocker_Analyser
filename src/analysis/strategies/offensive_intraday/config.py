#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""进攻型分时策略（offensive_intraday）配置类 —— v2（按用户意见整改）。

v2 要点：
  - 脉冲定义对齐同花顺：3 分钟内急拉 > pulse_min_pct(1.5%) 且 量 > MA(VOL,20)*pulse_vol_mult(2.5)。
  - 强弱分 = 5 维归一化求和（次数/最大脉冲幅度/平均量比/回落抗跌/窗口涨幅），满分 100。
  - 信号日的下一交易日开盘买入，另做触板或跌破买价 95% 的对照。独立实验统计买入后 1/2 日收益率
    与 1/2 日内出现涨停的概率；并可只取强弱分前几名比较。
  - 过滤：3 日窗口内已涨停的票不算（涨停即到达目标）；仅选 50 元以下的票。
"""
from dataclasses import dataclass, field, asdict
from typing import Dict, List, Optional, Any


@dataclass
class OffensiveIntradayConfig:
    # === 数据 ===
    period: str = '1'               # 分钟周期
    window_days: int = 3            # 观测窗口(交易日)

    # === 脉冲（同花顺口径）===
    pulse_min_pct: float = 1.5      # 3 分钟内急拉超过该点(%)
    pulse_lookback: int = 3         # 脉冲回看分钟数(3分钟)
    pulse_vol_mult: float = 2.5     # 脉冲量 > MA(VOL,20) x 该倍

    # === 5 维强弱分权重/封顶 ===
    score_cnt_mult: float = 3.0     # 出现次数得分：min(次数*该值, 封顶)
    score_cnt_cap: float = 15.0
    score_zf_mult: float = 6.0      # 最大脉冲幅度得分
    score_zf_cap: float = 25.0
    score_vol_mult: float = 4.0     # 平均量比得分
    score_vol_cap: float = 20.0
    score_hold_base: float = 25.0   # 回落抗跌得分：max(base - 回撤%*10, 0)
    score_lead_mult: float = 1.0    # 3日窗口涨幅得分：min(max(涨幅,0)*该值, 封顶)
    score_lead_cap: float = 15.0

    # === 进攻型过滤 ===
    min_pulses: int = 2             # 窗口内至少 2 次脉冲
    require_trend_up: bool = True   # 窗口末价 > 窗口首价

    min_last_pulses: int = 0        # 信号日独立脉冲数
    min_active_days: int = 1         # 至少几个交易日有脉冲
    last_weight: float = 0.0         # 末日强度权重
    close_retention: float = 0.0     # 收盘相对末日脉冲起点保留涨幅的下限
    strict_clock: bool = False       # 跨缺失分钟重置

    # === 选股过滤 ===
    price_max: float = 50.0         # 信号日收盘价上限，不能预读买入价
    exclude_limitup_in_window: bool = True  # 窗口内已涨停的票不算

    # === 涨停判定 ===
    limit_up_pct_main: float = 9.5
    limit_up_pct_gem: float = 19.5

    # === 回测：分数阈值 / 前 N ===
    score_threshold: float = 0.0    # 分数 >= 该值才视为买入
    top_n: int = 0                  # 只买前 N 名(0=全部)

    # 仅独立回测入口使用，研究报告同时统计固定期限和动态退出。
    max_hold_days: int = 5
    exit_mode: str = 'board_stop_5'

    # === 实时扫描 ===
    recent_days: int = 1

    @classmethod
    def from_dict(cls, d):
        d = d or {}
        fields = cls.__dataclass_fields__
        kwargs = dict((k, v) for k, v in d.items() if k in fields)
        return cls(**kwargs)

    def to_dict(self):
        return asdict(self)
