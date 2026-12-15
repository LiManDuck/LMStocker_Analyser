#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""进攻型分时策略回测计算类。

信号来自分钟数据（signal.find_signals），买入/卖出价格来自日线数据。

买入：信号日 t 的下一交易日 t+1 开盘价。
卖出：
  - fixed_hold: 持有 max_hold_days 个交易日后按当日收盘价卖出（exit_idx = buy_idx + max_hold）；
  - stop: 盘中跌破昨收 x (1-drop_exit_pct/100) 即卖出 + 最大持有期。
"""
from dataclasses import dataclass, field
from typing import Dict, List, Optional
import numpy as np

from .config import OffensiveIntradayConfig
from .signal import find_signals


@dataclass
class OiTrade:
    code: str
    name: str
    signal_date: str
    score: float
    n_pulses: int
    total_amp_pct: float
    raise_ratio: float
    window_ret_pct: float
    window_dates: str
    buy_date: str = ''
    buy_idx: int = -1
    buy_price: float = 0.0
    exit_date: str = ''
    exit_idx: int = -1
    exit_price: float = 0.0
    exit_reason: str = ''
    holding_days: int = 0
    ret_pct: float = 0.0
    max_gain_pct: float = 0.0
    max_dd_pct: float = 0.0
    forward: Dict[int, Optional[float]] = field(default_factory=dict)


@dataclass
class OiStats:
    horizons: List[int]
    total_signals: int
    entered: int
    closed: int
    still_holding: int
    per_horizon: Dict[int, Dict[str, float]] = field(default_factory=dict)
    realized: Dict[str, float] = field(default_factory=dict)


DEFAULT_HORIZONS = [1, 2, 3, 5]


class _DailyFromMinute:
    """把分钟数据聚合成日线（当无日线缓存时用作买卖价来源）。"""
    def __init__(self, minute_days):
        dates, opens, closes, highs, lows, vols = [], [], [], [], [], []
        for d in sorted(minute_days.keys()):
            day = minute_days[d]
            c = [float(x) for x in (day.get('close') or []) if x and float(x) > 0]
            if not c:
                continue
            o = [float(x) for x in (day.get('open') or []) if x and float(x) > 0]
            h = [float(x) for x in (day.get('high') or []) if x and float(x) > 0]
            l = [float(x) for x in (day.get('low') or []) if x and float(x) > 0]
            v = [float(x) for x in (day.get('volume') or [])]
            dates.append(d)
            opens.append(o[0] if o else c[0])
            closes.append(c[-1])
            highs.append(max(h) if h else max(c))
            lows.append(min(l) if l else min(c))
            vols.append(sum(v) if v else 0.0)
        self.dates = dates
        self.opens = np.array(opens, dtype=float) if opens else np.array([])
        self.closes = np.array(closes, dtype=float) if closes else np.array([])
        self.highs = np.array(highs, dtype=float) if highs else np.array([])
        self.lows = np.array(lows, dtype=float) if lows else np.array([])
        self.volumes = np.array(vols, dtype=float) if vols else np.array([])


class OffensiveIntradayBacktester:
    def __init__(self, config=None, horizons=None):
        self.config = config or OffensiveIntradayConfig()
        self.horizons = list(horizons or DEFAULT_HORIZONS)

    def _run_exit(self, closes, opens, highs, lows, buy_idx, buy_price, max_hold):
        n = len(closes)
        if getattr(self.config, 'exit_mode', 'fixed_hold') == 'fixed_hold':
            exit_idx = min(buy_idx + max_hold, n - 1)
            return exit_idx, float(closes[exit_idx]), ('max_hold' if buy_idx + max_hold < n else 'still_holding')
        stop = self.config.drop_exit_pct / 100.0
        exit_idx = -1
        exit_price = 0.0
        reason = ''
        for t in range(buy_idx, min(buy_idx + max_hold + 1, n)):
            if t > 0 and closes[t - 1] > 0:
                level = closes[t - 1] * (1.0 - stop)
                if float(lows[t]) <= level:
                    if t == buy_idx and t + 1 < n:
                        exit_idx = t + 1
                        exit_price = float(opens[t + 1]) if opens[t + 1] > 0 else float(closes[t + 1])
                    elif t > buy_idx:
                        exit_idx = t
                        exit_price = min(level, float(opens[t]))
                    else:
                        break
                    reason = 'stop'
                    break
        if exit_idx < 0:
            exit_idx = min(buy_idx + max_hold, n - 1)
            exit_price = float(closes[exit_idx])
            reason = 'max_hold' if buy_idx + max_hold < n else 'still_holding'
        return exit_idx, exit_price, reason

    def run(self, minute_map: Dict[str, Dict], daily_map: Dict[str, object], code2name=None):
        code2name = code2name or {}
        trades: List[OiTrade] = []
        for code, minute_days in minute_map.items():
            daily = daily_map.get(code)
            if daily is None:
                continue
            d_dates = list(getattr(daily, 'dates', None) or [])
            d_close = np.asarray(daily.closes, dtype=float)
            d_open = np.asarray(daily.opens, dtype=float) if getattr(daily, 'opens', None) is not None else d_close.copy()
            d_high = np.asarray(daily.highs, dtype=float) if getattr(daily, 'highs', None) is not None else d_close.copy()
            d_low = np.asarray(daily.lows, dtype=float) if getattr(daily, 'lows', None) is not None else d_close.copy()
            dn = len(d_close)
            if dn < 3:
                continue
            date2idx = {d: i for i, d in enumerate(d_dates)}
            from ...research_signals import intraday_events
            sigs = intraday_events(code, daily, minute_days, self.config)
            for sig in sigs:
                si = date2idx.get(sig.signal_date)
                if si is None:
                    continue
                buy_idx = si + 1
                if buy_idx >= dn:
                    continue
                buy_price = float(d_open[buy_idx]) if d_open[buy_idx] > 0 else float(d_close[buy_idx])
                if buy_price <= 0:
                    continue
                exit_idx, exit_price, reason = self._run_exit(
                    d_close, d_open, d_high, d_low, buy_idx, buy_price, self.config.max_hold_days)
                v = sig.values
                t = OiTrade(
                    code=code, name=code2name.get(code, ''),
                    signal_date=sig.signal_date, score=round(float(sig.score), 2),
                    n_pulses=int(v.get('cnt', 0)),
                    total_amp_pct=float(v.get('total_amp_pct', 0.0)),
                    raise_ratio=float(v.get('raise_ratio', 0.0)),
                    window_ret_pct=float(v.get('zf_3d', 0.0)),
                    window_dates=str(v.get('window_dates', '')),
                    buy_date=d_dates[buy_idx], buy_idx=buy_idx, buy_price=round(buy_price, 4),
                    exit_date=d_dates[exit_idx], exit_idx=exit_idx, exit_price=round(float(exit_price), 4),
                    exit_reason=reason, holding_days=exit_idx - buy_idx,
                    ret_pct=round((exit_price / buy_price - 1.0) * 100.0, 2),
                )
                seg_h = d_high[buy_idx:exit_idx + 1]
                seg_l = d_low[buy_idx:exit_idx + 1]
                t.max_gain_pct = round((float(np.max(seg_h)) / buy_price - 1.0) * 100.0, 2) if len(seg_h) else 0.0
                t.max_dd_pct = round((float(np.min(seg_l)) / buy_price - 1.0) * 100.0, 2) if len(seg_l) else 0.0
                for T in self.horizons:
                    ei = buy_idx + T
                    if ei >= dn or d_close[ei] <= 0:
                        t.forward[T] = None
                    else:
                        t.forward[T] = round((d_close[ei] / buy_price - 1.0) * 100.0, 2)
                trades.append(t)
        stats = self._stats(trades)
        return trades, stats

    def _stats(self, trades):
        entered = len(trades)
        completed = [t for t in trades if t.exit_reason != 'still_holding']
        closed = len(completed)
        still = sum(1 for t in trades if t.exit_reason == 'still_holding')
        rets = [t.ret_pct for t in completed]
        realized = {}
        if rets:
            arr = np.array(rets, dtype=float)
            std = float(np.std(arr, ddof=1)) if len(arr) > 1 else 0.0
            holdings = [t.holding_days for t in completed]
            realized = {
                'valid': int(len(rets)),
                'win_rate': round(float(np.mean(arr > 0)), 4),
                'avg_return_pct': round(float(np.mean(arr)), 2),
                'median_return_pct': round(float(np.median(arr)), 2),
                'max_return_pct': round(float(np.max(arr)), 2),
                'min_return_pct': round(float(np.min(arr)), 2),
                'gt10_pct': round(float(np.mean(arr > 10.0)), 4),
                'gt20_pct': round(float(np.mean(arr > 20.0)), 4),
                'avg_holding_days': round(float(np.mean(holdings)), 1),
                'median_holding_days': round(float(np.median(holdings)), 1),
                'sharpe': round(float(np.mean(arr) / std), 3) if std > 0 else 0.0,
            }
        per_horizon = {}
        for T in self.horizons:
            hs = [t.forward[T] for t in trades if t.forward.get(T) is not None]
            if hs:
                a2 = np.array(hs, dtype=float)
                per_horizon[T] = {
                    'valid': int(len(hs)),
                    'win_rate': round(float(np.mean(a2 > 0)), 4),
                    'avg_return_pct': round(float(np.mean(a2)), 2),
                    'median_return_pct': round(float(np.median(a2)), 2),
                    'gt10_pct': round(float(np.mean(a2 > 10.0)), 4),
                }
            else:
                per_horizon[T] = {'valid': 0, 'win_rate': 0.0, 'avg_return_pct': 0.0,
                                  'median_return_pct': 0.0, 'gt10_pct': 0.0}
        return OiStats(horizons=list(self.horizons), total_signals=entered, entered=entered,
                       closed=closed, still_holding=still, per_horizon=per_horizon, realized=realized)
