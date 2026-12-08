#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""tiger_capture 策略配置类。

策略形态（用户需求，取消量的要求，改为"底部两次涨停"）：
  - A = 第一次涨停日（涨幅达到涨停阈值，主板 ~10%、创业板/科创板 ~20%）
  - B = 第二次涨停日（同上）
  - 间隔: 10 <= (B - A) <= 90 个交易日
  - 洗盘: A→B 间任一日最低价不得低于 A 当日开盘价 × (1 - break_tolerance_pct/100)，
    即允许最多 break_tolerance_pct 个点的破位（默认 5 个点）。
  - 信号日 = B（第二次涨停）。

注："天数"均指交易日。
"""
from dataclasses import dataclass, field, asdict
from typing import Dict, List, Optional, Any


@dataclass
class TigerCaptureConfig:
    """tiger_capture 信号检测配置。"""

    # === 涨停判定（近似阈值，用涨幅；qfq 数据下相对涨跌幅近似保留）===
    limit_up_pct_main: float = 9.5    # 主板(60/00)涨停近似阈值(%)
    limit_up_pct_gem: float = 19.5    # 创业板(30)/科创板(68)涨停近似阈值(%)
    limit_up_pct_bj: float = 29.5     # 北交所涨停近似阈值(%)

    # === A→B 间隔（交易日）===
    min_interval_days: int = 10       # 两次涨停不少于 10 个交易日
    max_interval_days: int = 90       # 两次涨停不超过 90 个交易日

    # === 洗盘约束：A→B 间最低价 >= A开盘价 × (1 - break_tolerance_pct/100) ===
    break_tolerance_pct: float = 5.0  # 允许最多 5 个点的破位

    # === 实时扫描窗口 ===
    recent_days: int = 3              # compute() 要求 B 落在最近 N 个交易日内

    # === 数据需求 ===
    min_history_days: int = 90

    @classmethod
    def from_dict(cls, d):
        d = d or {}
        fields = cls.__dataclass_fields__
        kwargs = dict((k, v) for k, v in d.items() if k in fields)
        return cls(**kwargs)

    def to_dict(self):
        return asdict(self)
