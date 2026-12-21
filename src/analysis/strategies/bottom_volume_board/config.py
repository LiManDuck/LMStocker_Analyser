#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""底部爆量涨停首板 + 量能不萎缩 + 震荡（bottom_volume_board）配置。

形态（用户定性，参考 峨眉山A/圣阳股份）：
  1. 底部出现「首板」涨停（当日涨停、前一日不涨停），成交量爆量（>= 前60日均量的 N 倍）。
  2. 首板之后：平均成交量不萎缩（>= 首板前60日均量的 sustain 倍）。
  3. 首板之后：股价不破「首板当日开盘价」。
  4. 首板之后：震荡向上但涨幅不大，且**没有走加速（无连板）**。
  5. 选股时过滤股价 > 50 元。

说明：这是**短线埋伏**策略（买在震荡期，等后续启动连板），不做常规回测；
       用 scripts/recall/run_bottom_volume_recall.py 做「后续是否启动连板」的事后分析来迭代。
"""
from dataclasses import dataclass, field, asdict
from typing import Dict, List, Optional, Any


@dataclass
class BottomVolumeConfig:
    # === 涨停判定 ===
    limit_up_pct_main: float = 9.5
    limit_up_pct_gem: float = 19.5

    # === 首板与爆量 ===
    board_lookback: int = 30        # 在最近 N 个交易日内找首板
    vol_avg_days: int = 60          # 爆量基准：首板前 N 日均量
    vol_mult: float = 3.0           # 首板量 >= 前N日均量 x 该倍（爆量；v2 迭代：2.0->3.0 连板率14.6%->15.2%）
    vol_sustain: float = 1.0        # 首板后平均量 >= 前N日均量 x 该倍（不萎缩）

    # === 底部 ===
    # 用 120 日区间：峨眉山首板前 120 日分位 0.13、圣阳 0.86，阈值 0.9 可同时覆盖
    bottom_lookback: int = 120      # 首板前 N 日区间
    bottom_pos_max: float = 0.9     # 首板前收盘处于该区间的位置 <= 该值（非高位=相对底部/平台）

    # === 震荡 / 不加速 ===
    min_days_after: int = 2         # 首板后至少 N 日（进入震荡期）
    max_days_after: int = 30        # 首板后最多 N 日（超过视为震荡太久/已错过）
    no_break_open: bool = True      # 首板后最低价不破首板开盘价
    break_tolerance_pct: float = 0.5  # 允许破位容忍（%）
    no_lianban: bool = True         # 首板后不得出现连板（连续两日涨停）
    max_gain_pct: float = 15.0      # 首板后最大涨幅上限（超过视为加速；v2 迭代 30->15 收益略优）
    min_gain_pct: float = -8.0      # 首板后最小涨幅下限

    # === 选股过滤 ===
    price_max: float = 50.0

    # === 实时扫描 ===
    recent_days: int = 3

    # === 数据需求 ===
    min_history_days: int = 130     # 60日均量 + 60日底部 + 30日首板窗口

    @classmethod
    def from_dict(cls, d):
        d = d or {}
        fields = cls.__dataclass_fields__
        kwargs = dict((k, v) for k, v in d.items() if k in fields)
        return cls(**kwargs)

    def to_dict(self):
        return asdict(self)
