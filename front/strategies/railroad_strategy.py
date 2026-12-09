#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""量化火车轨 —— 前端页面生成器。"""
from .base import BaseGenerator


class RailroadGenerator(BaseGenerator):
    name = 'railroad_strategy'
    display = '量化火车轨'
    strategy_name = 'railroad_strategy'
    backtest_candidates = [
        'src/analysis/strategies/trailroad_strategy/recall_answer/a_share_etf__railroad_rps185_dd0.25_h0.8_dedup8_tooff_buy-b1_open_sell-open',
        'src/analysis/strategies/trailroad_strategy/recall_answer/csi300__railroad_rps185_dd0.25_h0.8_dedup8_tooff_buy-b1_open_sell-open',
    ]

