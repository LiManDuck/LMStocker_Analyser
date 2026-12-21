#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
策略与回测的可配置常量 —— 覆盖层（override）。

设计（开发任务1-2："上述的常量需要可配置 包括回测"）：
    - 各策略的默认常量定义在对应策略文件顶部（方便直接修改），见：
        src/analysis/strategies/momentum_12_1.py
        src/analysis/strategies/momentum_12_1_weekly.py
        src/analysis/strategies/fifty_two_week_high.py
        src/analysis/strategies/tiger_strategy/ (包：config.py 顶部 TigerConfig 默认值)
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
    'tiger_strategy': {
        # 阶段2：TigerConfig 默认值=spec(7%/60/2/50/1.5/a_open洗盘)，严格但实盘命中少。
        # 实盘(邮件/选股)覆盖为"全池回测最优"配置(2026-07-09 超参实验)：
        #   pc6/va40/vm1.2/lb20/rvm1.0 + 底部(q0.6/bl60) + 真实洗盘(depth -3%) + 成交额过滤(≥3亿)。
        # 全池(4594只)回测(sell-close, 扣双边5bps)：f2 胜率49.6%/均收+1.06%/夏普0.120，f3 52.4%/+1.11%，
        #   273信号/每2.86天1个；显著优于旧 va5 无过滤(46.5%/+0.23%)。
        # 关键改进：volume_avg_days 5->40(用户默认60亦佳,f3+1.68%最佳)；新增 min_avg_turnover 过滤小盘股。
        # TigerConfig 默认仍 spec(回测/文档)，live 走本覆盖(req5:邮件接口须返回内容)。
        # 如需切回 spec/旧calibrated 实盘，清空本 dict 或改 volume_avg_days/min_avg_turnover 即可。
        'first_change_pct': 6.0,
        'volume_avg_days': 40,
        'volume_mult': 1.2,
        'breakout_above_avg': False,
        'max_interval_days': 20,
        'retest_volume_mult': 1.0,
        'washout_enabled': True,
        'washout_mode': 'depth',
        'washout_min_drawdown_pct': -3.0,
        'bottom_enabled': True,
        'bottom_lookback': 60,
        'bottom_quantile': 0.6,
        'recent_days': 3,
        'min_avg_turnover': 300000000.0,   # B前20日平均日成交额≥3亿元(过滤小盘股,用户定3亿)
        'turnover_lookback': 20,
        # 可覆盖键(阶段2): first_change_pct, volume_avg_days, volume_mult, breakout_above_avg,
        #   max_interval_days, retest_volume_mult, second_change_pct, breakout_high,
        #   washout_enabled, washout_mode('a_open'/'depth'), washout_min_drawdown_pct,
        #   bottom_enabled, bottom_lookback, bottom_quantile, recent_days
        # 阶段1 legacy 键(供 scripts/backtest/tune_taiger.py 沿用): price_change_pct, lookback_days, ...
    },
    'tiger_capture': {
        # tiger_capture(底部两次涨停 v2)：默认用 TigerCaptureConfig 内置默认值
        # (主板涨停9.5%/创业板19.5%，间隔10~90交易日，允许5个点破位；
        #  防二波中间高点<=A最高5个点；量要求 B量>=1.5xA量；单日跌超8个点卖出)。
        # 可覆盖键: limit_up_pct_main, limit_up_pct_gem, limit_up_pct_bj,
        #   min_interval_days, max_interval_days, break_tolerance_pct,
        #   mid_high_tolerance_pct, retest_volume_mult, drop_exit_pct, recent_days
    },
    'market_regime_strategy': {
        # 大盘阶段分析(抗跌/进攻/共振)：默认 windows=[5,10,15,30]，阶段阈值2%。
        # 默认值已对齐 v2 优化配置(见 src/analysis/strategies/market_regime_strategy/config.py)：
        #   signal_threshold=25、require_strong=True、entry_mode='cross'、dedup_days=20、
        #   exit_mode='fixed_hold'、max_hold_days=20。
        # 注：该策略在沪深300(大盘股)有效，全A(小盘股)失效，建议限定 csi300 池使用。
        # 可覆盖键: windows, regime_threshold_pct, down_weight, sideways_weight, up_weight,
        #   signal_threshold, require_strong, entry_mode, dedup_days, exit_mode,
        #   drop_exit_pct, max_hold_days, recent_days, min_history_days
    },
    'weak_to_strong': {
        # 弱转强(竞价爆量高开)：昨日绿线 + 今日高开>=1点且放量 + 近期涨停(5日>=1或10日>=2)。
        # 面向全A热门短线票，默认 universe=a_share。
        # 可覆盖键: limit_up_pct_main, limit_up_pct_gem, win1_days, win1_min,
        #   win2_days, win2_min, require_green_y, open_up_pct, vol_ratio, vol_avg_days,
        #   exclude_yiziban, exit_mode, drop_exit_pct, max_hold_days, recent_days
    },
    'railroad_strategy': {
        # 量化火车轨：陶博士 SXHCG 公式默认参数(2.0)
        # 可覆盖键: rps_sum_min, max_drawdown_20d, close_to_250d_high_min,
        #   signal_dedup_bars, enable_turnover_filter, min_avg_turnover, recent_days
    },
}

# === 回测参数覆盖层（默认空；默认值见 backtest.py 顶部）===
BACKTEST_PARAMS = {
    # 可覆盖键: forward_days, history_count, benchmark, max_concurrent, cost_bps
}

# === 默认收件邮箱（开发任务1-3：默认 1771366102@qq.com） ===
DEFAULT_TO_EMAIL = '1771366102@qq.com'
