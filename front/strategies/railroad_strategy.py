#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""量化火车轨 —— 前端页面生成器（多版本/多参数回测）。"""
from .base import BaseGenerator


_R = 'src/analysis/strategies/trailroad_strategy/recall_answer/'


class RailroadGenerator(BaseGenerator):
    name = 'railroad_strategy'
    display = '量化火车轨'
    strategy_name = 'railroad_strategy'
    backtest_candidates = [
        _R + 'a_share_etf__railroad_rps185_dd0.25_h0.8_dedup8_tooff_buy-b1_open_sell-open',
        _R + 'a_share_etf__railroad_rps185_dd0.15_h0.8_dedup8_tooff_buy-b1_open_sell-open',
        _R + 'a_share_etf__railroad_rps185_dd0.25_h0.9_dedup8_tooff_buy-b1_open_sell-open',
        _R + 'a_share_etf__railroad_rps190_dd0.2_h0.85_dedup10_tooff_buy-b1_open_sell-open',
        _R + 'csi300__railroad_rps185_dd0.25_h0.8_dedup8_tooff_buy-b1_open_sell-open',
        _R + 'csi300__railroad_rps185_dd0.15_h0.8_dedup8_tooff_buy-b1_open_sell-open',
    ]
