#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""进攻型分时 —— 前端页面生成器（分钟数据选股 + 每日分时图）。"""
import os
from typing import Dict, List

import numpy as np

from .base import BaseGenerator, jsonable
from front.charts import render_kline, render_intraday
from src.analysis.strategies.offensive_intraday.config import OffensiveIntradayConfig
from src.analysis.strategies.offensive_intraday.signal import find_signals
from src.analysis.strategies.offensive_intraday.formula import extract_pulses, day_offensive


class OffensiveIntradayGenerator(BaseGenerator):
    name = 'offensive_intraday'
    display = '进攻型分时'
    strategy_name = 'offensive_intraday'
    backtest_candidates = [
        'src/analysis/strategies/offensive_intraday/recall_answer/a_share__offensive_intraday_v1',
    ]

    def __init__(self, ctx):
        super().__init__(ctx)
        self.cfg = OffensiveIntradayConfig()
        self.intraday_top_days = 5

    def compute_selection(self) -> List:
        """返回 [(code, StrategySignal)]，按强弱分降序，只保留最近一天的信号。"""
        items = []
        uni = set(self.ctx.universe_codes)
        for code, days in (self.ctx.minute_map or {}).items():
            if code not in uni:
                continue
            try:
                sigs = find_signals(code, days, self.cfg, restrict_recent=False)
            except Exception:
                continue
            if not sigs:
                continue
            last = max(sigs, key=lambda s: s.signal_date)
            items.append((code, last))
        if not items:
            return []
        latest_date = max(s.signal_date for _, s in items)
        items = [(c, s) for c, s in items if s.signal_date == latest_date]
        items.sort(key=lambda x: x[1].score, reverse=True)
        return items

    def build_selection(self) -> Dict:
        items = self.compute_selection()
        if not items:
            return {'strategy': self.name, 'display': self.display, 'scan_date': None,
                    'count': 0, 'stocks': [], 'kind': 'selection',
                    'note': '当前无分钟数据或无进攻型信号'}
        latest_date = max(s.signal_date for _, s in items)
        cdir = self.ctx.asset_dir(self.name, 'charts')
        idir = self.ctx.asset_dir(self.name, 'intraday')
        stocks = []
        for i, (code, sig) in enumerate(items[:self.ctx.chart_top]):
            days = self.ctx.minute_map.get(code, {})
            hist = self.ctx.history_map.get(code)
            name = self.ctx.code2name.get(code, '')
            v = sig.values
            win_dates = [d for d in str(v.get('window_dates', '')).split(',') if d]
            all_dates = sorted(days.keys())
            # 每日分时图：窗口日 + 最近若干日（去重，升序）
            show_dates = sorted(set(win_dates) | set(all_dates[-self.intraday_top_days:]))
            intra = []
            for d in show_dates:
                png = os.path.join(idir, '%s_%s.png' % (code, d.replace('-', '')))
                if render_intraday(code, name, d, days.get(d), png):
                    intra.append({'date': d, 'chart': 'assets/intraday/%s/%s_%s.png' % (
                        self.name, code, d.replace('-', ''))})
            # 日K线
            kpng = os.path.join(cdir, '%s.png' % code)
            ok = render_kline(code, name, hist, kpng, days=self.ctx.kline_days,
                              title_suffix='强弱分 %.1f' % sig.score)
            stocks.append({
                'rank': i + 1,
                'code': code,
                'name': name,
                'price': round(float(np.asarray(hist.closes)[-1]), 2) if hist is not None and len(hist.closes) else 0.0,
                'score': round(float(sig.score), 3),
                'detail': '窗口 %s：脉冲 %d 次、总拉升 %.1f%%、抬高比 %.2f' % (
                    v.get('window_dates', ''), int(v.get('n_pulses', 0)),
                    float(v.get('total_amp_pct', 0.0)), float(v.get('raise_ratio', 0.0))),
                'values': {k: jsonable(val) for k, val in v.items() if k != 'window_dates'},
                'window_dates': v.get('window_dates', ''),
                'chart': 'assets/charts/%s/%s.png' % (self.name, code) if ok else '',
                'intraday': intra,
            })
        return {
            'strategy': self.name,
            'display': self.display,
            'scan_date': latest_date,
            'count': len(stocks),
            'stocks': stocks,
            'kind': 'selection',
        }
