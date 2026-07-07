#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
策略与回测的可配置常量 —— 覆盖层（override）。

设计（开发任务1-2："上述的常量需要可配置 包括回测"）：
    - 各策略的默认常量定义在对应策略文件顶部（方便直接修改），见：
        src/analysis/strategies/momentum_12_1.py
        src/analysis/strategies/momentum_12_1_weekly.py
        src/analysis/strategies/fifty_two_week_high.py
        src/analysis/strategies/taiger_strategy.py
    - 回测的默认常量定义在 src/analysis/strategies/backtest.py 顶部。
    - 本文件提供"覆盖层"：如需不改策略/回测源文件地调参，可在此处为对应键填入覆盖值；
      留空 {} 则使用各文件内的默认常量。
"""

# === 各策略参数覆盖层（默认空；各策略默认值见其源文件顶部）===
STRATEGY_PARAMS = {
    'momentum_12_1': {
        # 可覆盖键: signal_threshold, lookback_days, entry_from_end, entry_len, exit_from_end, exit_len
    },
    'momentum_12_1_weekly': {
        # 可覆盖键: signal_threshold, lookback_days, entry_from_end, entry_len, exit_from_end, exit_len
    },
    'fifty_two_week_high': {
        # 可覆盖键: signal_threshold, lookback_days, window
    },
    'taiger_strategy': {
        # 可覆盖键: lookback_days, volume_avg_days, volume_mult, price_change_pct, retest_volume_mult, recent_days
    },
}

# === 回测参数覆盖层（默认空；默认值见 backtest.py 顶部）===
BACKTEST_PARAMS = {
    # 可覆盖键: forward_days, history_count, benchmark, max_concurrent, cost_bps
}

# === 默认收件邮箱（开发任务1-3：默认 1771366102@qq.com） ===
DEFAULT_TO_EMAIL = '1771366102@qq.com'
