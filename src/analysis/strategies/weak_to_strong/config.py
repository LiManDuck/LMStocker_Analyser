#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""弱转强策略（weak_to_strong）配置类。

策略思路：捕捉热门短线票的「弱转强」。应用场景为 9:25-9:30 竞价阶段。

量化逻辑拆解（三段）：
  1. 前期强（候选池）：近 win1_days 日内涨停 >= win1_min 次，
     或近 win2_days 日内涨停 >= win2_min 次。涨停次数用于排名（越多越强）。
  2. 已走弱（昨日状态）：昨日收绿线（阴线，close < open）。走弱 1 天或多天都覆盖。
  3. 转强触发（今日竞价）：高开 >= open_up_pct 个百分点，且放量（量比 >= vol_ratio）。

数据说明（重要，用户确认）：
  - "爆量"指的是 **9:25 集合竞价结束后的竞价成交量放大**（竞价量 / 前 N 日竞价均量 >= vol_ratio），
    **不是全天成交量**。
  - "高开"用 open > 昨收 x (1 + open_up_pct/100) 精确捕捉（open 即 9:25 竞价结果价）。
  - 数据限制：3 年历史日K（腾讯 fqkline）无竞价量字段；9:25 竞价量仅能取到近期
    （东财盘前分时 stock_zh_a_hist_pre_min_em 只提供当日/近期）。故：
      * 实盘/当日选股：应取 9:25 竞价量（见 minute_fetcher 预留 fetch_auction_volume）。
      * 回测：暂用「当日成交量 / 前 vol_avg_days 日均量」作为竞价量的近似代理，
        并在报告里明确标注该近似（非全天量语义，是数据源缺失的替代）。

注："天数"均指交易日。
"""
from dataclasses import dataclass, field, asdict
from typing import Dict, List, Optional, Any


@dataclass
class WeakToStrongConfig:
    """弱转强策略信号检测配置。"""

    # === 涨停判定（近似阈值，用涨幅；qfq 数据下相对涨跌幅近似保留）===
    limit_up_pct_main: float = 9.5    # 主板(60/00)涨停近似阈值(%)
    limit_up_pct_gem: float = 19.5    # 创业板(30)/科创板(68)涨停近似阈值(%)

    # === 前期强（候选池）：近期涨停次数 ===
    win1_days: int = 5               # 窗口1：近 N 个交易日内
    win1_min: int = 1                # 至少 1 次涨停
    win2_days: int = 10              # 窗口2：近 N 个交易日内
    win2_min: int = 2                # 至少 2 次涨停（两个窗口满足其一即可）

    # === 已走弱（昨日状态）===
    require_green_y: bool = True     # 昨日收绿线（阴线 close < open）

    # === 转强触发（今日竞价）===
    open_up_pct: float = 1.0         # 高开阈值(%)，高开 >= 1 个点就算
    vol_ratio: float = 1.5           # 爆量：竞价量(9:25) / 前N日竞价均量 >= 该倍（回测用全天量代理）
    vol_avg_days: int = 5            # 爆量统计均量窗口(交易日)
    exclude_yiziban: bool = True     # 剔除高开即涨停(一字/开盘涨停, 买不进)

    # === 回测卖出 ===
    exit_mode: str = 'fixed_hold'    # 'fixed_hold'=固定持有 / 'stop'=盘中跌X%止损
    drop_exit_pct: float = 8.0       # stop 模式：盘中跌破昨收 x (1-X%) 卖出
    max_hold_days: int = 1           # 固定持有期 / 最大持有期(交易日, 超短线, 回测最优为1日)

    # === 实时扫描窗口 ===
    recent_days: int = 1             # compute() 要求信号落在最近 N 个交易日内(竞价=当日)

    # === 数据需求 ===
    min_history_days: int = 30

    @classmethod
    def from_dict(cls, d):
        d = d or {}
        fields = cls.__dataclass_fields__
        kwargs = dict((k, v) for k, v in d.items() if k in fields)
        return cls(**kwargs)

    def to_dict(self):
        return asdict(self)
