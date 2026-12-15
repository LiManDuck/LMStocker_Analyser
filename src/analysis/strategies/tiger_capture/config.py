#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""tiger_capture 策略配置类。

策略形态（底部两次涨停，v3 修订版）：
  - A = 第一次涨停日（涨幅达到涨停阈值，主板 ~10%、创业板/科创板 ~20%）
  - B = 第二次涨停日（同上）
  - 间隔: 10 <= (B - A) <= 90 个交易日
  - 洗盘: A->B 间任一日最低价 >= A 当日开盘价 x (1 - break_tolerance_pct/100)，
    即允许最多 break_tolerance_pct 个点的破位（默认 5 个点）
  - 防二波: A->B 间最高价 <= A 当日最高价 x (1 + mid_high_tolerance_pct/100)，
    即中间最高点不得高于第一次涨停最高价超过 mid_high_tolerance_pct 个点（默认 9.9 个点）
  - 量要求: B 当日成交量 >= A 当日成交量 x retest_volume_mult（默认 1.5 倍）
  - 横盘前提: A 之前 sideways_lookback 个交易日波动不超过 sideways_range_pct（默认 20 日/12%）
  - 信号日 = B（第二次涨停）

回测卖出（每天挂条件单，让利润奔跑）：
  - 买入: B+1 开盘价（A股 T+1，买入当天不能卖）
  - 卖出: 当天盘中跌破「昨收 x (1 - drop_exit_pct/100)」（默认 8 个点）即按该价卖出；
    买入当天触发则下一交易日开盘价卖出；若数据窗口内从未触发，按最后一日收盘价计（仍持有）。

注："天数"均指交易日。
"""
from dataclasses import dataclass, field, asdict
from typing import Dict, List, Optional, Any


@dataclass
class TigerCaptureConfig:
    """tiger_capture 信号检测配置（v2 修正版）。"""

    # === 涨停判定（近似阈值，用涨幅；qfq 数据下相对涨跌幅近似保留）===
    limit_up_pct_main: float = 9.5    # 主板(60/00)涨停近似阈值(%)
    limit_up_pct_gem: float = 19.5    # 创业板(30)/科创板(68)涨停近似阈值(%)
    limit_up_pct_bj: float = 29.5     # 北交所涨停近似阈值(%)

    # === A->B 间隔（交易日）===
    min_interval_days: int = 10       # 两次涨停不少于 10 个交易日
    max_interval_days: int = 90       # 两次涨停不超过 90 个交易日

    # === 洗盘约束：A->B 间最低价 >= A开盘价 x (1 - break_tolerance_pct/100) ===
    break_tolerance_pct: float = 2.0  # 允许最多 2 个点的破位（v4 收紧：不破第一次涨停价 2%）

    # === 防二波约束（v2 新增）：A->B 间最高价 <= A最高价 x (1 + mid_high_tolerance_pct/100) ===
    mid_high_tolerance_pct: float = 9.9  # 中间最高点不得高于第一次涨停最高价超过 9.9 个点

    # === 中间破首板次数（v4 新增）：A->B 间收盘价/最高价超过 A 最高价的天数不得太多 ===
    # 规则：超过 A 最高价的天数 <= max(3, 中间期天数/4)，否则视为非吸筹（放量出货）

    # === 量要求（v2 新增）：B 量 >= A 量 x retest_volume_mult ===
    retest_volume_mult: float = 1.5   # 第二次涨停量 >= 第一次涨停量 x 1.5

    # === 回测卖出（v4 修订）：双重卖出条件叠加 ===
    drop_exit_pct: float = 8.0        # 条件单：当天盘中跌破昨收 -8 个点即按该价卖出
    drop_green_exit_pct: float = 5.0   # 日线绿线：收盘价较昨收跌 >= 5 个点即收盘走人（二次涨停视为走加速，见绿线离场）

    # === 横盘前提（v3 新增）：第一次涨停 A 之前的 sideways_lookback 个交易日处于横盘状态 ===
    sideways_lookback: int = 20       # A 前多少个交易日考察横盘
    sideways_range_pct: float = 12.0  # 该窗口内最高/最低收盘价波动不超过该百分比即视为横盘

    # === 异常过滤（v3 新增）===
    exclude_yiziban: bool = True      # 剔除 B+1 一字板（买不进去）

    # === 实时扫描窗口 ===
    recent_days: int = 3              # compute() 要求 B 落在最近 N 个交易日内

    # === 数据需求 ===
    min_history_days: int = 90
    count_close_only: bool = False   # 整理期仅统计收盘站上 A 高点的交易日
    confirm_breakout: bool = False   # B 收盘须越过 A 高，且整理期平均量低于 A

    @classmethod
    def from_dict(cls, d):
        d = d or {}
        fields = cls.__dataclass_fields__
        kwargs = dict((k, v) for k, v in d.items() if k in fields)
        return cls(**kwargs)

    def to_dict(self):
        return asdict(self)

