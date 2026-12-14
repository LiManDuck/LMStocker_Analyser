#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""量化火车轨 —— 前端页面生成器（多版本/多参数回测）。"""
from .base import BaseGenerator


_R = 'src/analysis/strategies/trailroad_strategy/recall_answer/'


class RailroadGenerator(BaseGenerator):
    name = 'railroad_strategy'
    display = '较顺向火车轨'
    strategy_name = 'railroad_strategy'
    # K线叠加「轨」：MA10/MA20/MA250（基于完整历史计算后再切片）
    ma_periods = (10, 20, 250)
    backtest_candidates = [
        _R + 'a_share_etf__railroad_rps185_dd0.25_h0.8_dedup8_tooff_buy-b1_open_sell-open',
        _R + 'a_share_etf__railroad_rps185_dd0.15_h0.8_dedup8_tooff_buy-b1_open_sell-open',
        _R + 'a_share_etf__railroad_rps185_dd0.25_h0.9_dedup8_tooff_buy-b1_open_sell-open',
        _R + 'a_share_etf__railroad_rps185_dd0.25_h0.8_dedup8_tooff_buy-b1_open_sell-close',
        _R + 'a_share_etf__railroad_rps190_dd0.2_h0.85_dedup10_tooff_buy-b1_open_sell-open',
        _R + 'csi300__railroad_rps185_dd0.25_h0.8_dedup8_tooff_buy-b1_open_sell-open',
        _R + 'csi300__railroad_rps185_dd0.15_h0.8_dedup8_tooff_buy-b1_open_sell-open',
        _R + 'csi300__railroad_rps185_dd0.25_h0.9_dedup8_tooff_buy-b1_open_sell-open',
    ]
