#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""tiger_capture 回测计算类（不按固定卖出，而是观测未来若干交易日的涨幅分布）。

用户要求：过去三年内满足"底部两次涨停"形态的股票，观察其后续是否"基本都是涨幅很高"。
因此回测不用固定的 1/2/3 日卖出，而是对每个信号（B=第二次涨停）：
  - 买入点 = B+1 开盘（B 日涨停封死无法买入，次日开盘为自然入场）
  - 观测未来 T 个交易日的收盘涨幅（T = horizons，默认 [5,10,20,40,60,120,250]）
  - 同时统计 120 个交易日内的最大涨幅/最大回撤

汇总各 horizon 的：信号数/胜率/均值/中位/最大/最小，以及涨幅超过 +20%/+50%/+100% 的占比，
用于回答"是否基本都是涨幅很高"。
"""
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any
import numpy as np

from .config import TigerCaptureConfig
from .signal import find_signals


@dataclass
class CaptureTrade:
    code: str
    name: str
    signal_date: str          # B 日（第二次涨停）
    a_date: str
    interval: int
    break_pct: float
    b_change: float
    buy_date: str
    buy_idx: int              # B+1 下标
    buy_price: float
    forward: Dict[int, Optional[float]] = field(default_factory=dict)  # horizon -> 涨幅(%)
    max_gain_pct_120: Optional[float] = None
    max_dd_pct_120: Optional[float] = None


@dataclass
class CaptureStats:
    horizons: List[int]
    total_signals: int
    entered: int                       # 能算出 B+1 开盘买入价的信号数
    per_horizon: Dict[int, Dict[str, float]] = field(default_factory=dict)
    max_gain_stats: Dict[str, float] = field(default_factory=dict)


DEFAULT_HORIZONS = [5, 10, 20, 40, 60, 120, 250]
MAX_GAIN_WINDOW = 120
GAIN_BUCKETS = [20.0, 50.0, 100.0]


class TigerCaptureBacktester:
    def __init__(self, config=None, horizons=None, max_gain_window=MAX_GAIN_WINDOW):
        self.config = config or TigerCaptureConfig()
        self.horizons = list(horizons or DEFAULT_HORIZONS)
        self.max_gain_window = max_gain_window

    def _entries(self, code, hist):
        sigs = find_signals(code, hist, self.config, restrict_recent=False)
        if not sigs:
            return []
        closes = np.asarray(hist.closes, dtype=float)
        opens = np.asarray(hist.opens, dtype=float) if getattr(hist, 'opens', None) is not None else closes.copy()
        dates = list(getattr(hist, 'dates', None) or [])
        n = len(closes)
        out = []
        for sig in sigs:
            b = sig.signal_index
            buy_idx = b + 1
            if buy_idx >= n:
                continue
            buy = float(opens[buy_idx]) if opens[buy_idx] > 0 else float(closes[buy_idx])
            if buy <= 0:
                continue
            v = sig.values
            out.append({
                'sig': sig, 'buy_idx': buy_idx, 'buy_price': buy,
                'buy_date': (dates[buy_idx] if buy_idx < len(dates) else str(buy_idx)),
            })
        return out

    def run(self, history_map, code2name=None):
        code2name = code2name or {}
        trades: List[CaptureTrade] = []
        for code, hist in history_map.items():
            entries = self._entries(code, hist)
            if not entries:
                continue
            closes = np.asarray(hist.closes, dtype=float)
            highs = np.asarray(hist.highs, dtype=float) if getattr(hist, 'highs', None) is not None else closes.copy()
            lows = np.asarray(hist.lows, dtype=float) if getattr(hist, 'lows', None) is not None else closes.copy()
            n = len(closes)
            for e in entries:
                sig = e['sig']
                v = sig.values
                t = CaptureTrade(
                    code=code, name=code2name.get(code, ''),
                    signal_date=sig.signal_date, a_date=v.get('a_date', ''),
                    interval=int(v.get('interval', 0)),
                    break_pct=float(v.get('break_pct', 0.0)),
                    b_change=float(v.get('b_change', 0.0)),
                    buy_date=e['buy_date'], buy_idx=e['buy_idx'], buy_price=e['buy_price'],
                )
                for T in self.horizons:
                    exit_idx = e['buy_idx'] + T
                    if exit_idx >= n or closes[exit_idx] <= 0:
                        t.forward[T] = None
                    else:
                        t.forward[T] = round((closes[exit_idx] / e['buy_price'] - 1.0) * 100.0, 2)
                # 120 日最大涨幅/最大回撤
                end = min(n, e['buy_idx'] + self.max_gain_window + 1)
                seg_h = highs[e['buy_idx']:end]
                seg_l = lows[e['buy_idx']:end]
                if len(seg_h) and e['buy_price'] > 0:
                    t.max_gain_pct_120 = round((float(np.max(seg_h)) / e['buy_price'] - 1.0) * 100.0, 2)
                    t.max_dd_pct_120 = round((float(np.min(seg_l)) / e['buy_price'] - 1.0) * 100.0, 2)
                trades.append(t)

        stats = self._stats(trades)
        return trades, stats

    def _stats(self, trades):
        entered = len(trades)
        per_horizon = {}
        for T in self.horizons:
            rets = [t.forward[T] for t in trades if t.forward.get(T) is not None]
            if rets:
                arr = np.array(rets, dtype=float)
                per_horizon[T] = {
                    'valid': int(len(rets)),
                    'win_rate': round(float(np.mean(arr > 0)), 4),
                    'avg_return_pct': round(float(np.mean(arr)), 2),
                    'median_return_pct': round(float(np.median(arr)), 2),
                    'max_return_pct': round(float(np.max(arr)), 2),
                    'min_return_pct': round(float(np.min(arr)), 2),
                    'gt20_pct': round(float(np.mean(arr > 20.0)), 4),
                    'gt50_pct': round(float(np.mean(arr > 50.0)), 4),
                    'gt100_pct': round(float(np.mean(arr > 100.0)), 4),
                }
            else:
                per_horizon[T] = {
                    'valid': 0, 'win_rate': 0.0, 'avg_return_pct': 0.0,
                    'median_return_pct': 0.0, 'max_return_pct': 0.0,
                    'min_return_pct': 0.0, 'gt20_pct': 0.0, 'gt50_pct': 0.0, 'gt100_pct': 0.0,
                }
        gains = [t.max_gain_pct_120 for t in trades if t.max_gain_pct_120 is not None]
        dds = [t.max_dd_pct_120 for t in trades if t.max_dd_pct_120 is not None]
        max_gain_stats = {
            'valid': int(len(gains)),
            'avg_max_gain_pct': round(float(np.mean(gains)), 2) if gains else 0.0,
            'median_max_gain_pct': round(float(np.median(gains)), 2) if gains else 0.0,
            'gt20_pct': round(float(np.mean(np.array(gains) > 20.0)), 4) if gains else 0.0,
            'gt50_pct': round(float(np.mean(np.array(gains) > 50.0)), 4) if gains else 0.0,
            'gt100_pct': round(float(np.mean(np.array(gains) > 100.0)), 4) if gains else 0.0,
            'avg_max_dd_pct': round(float(np.mean(dds)), 2) if dds else 0.0,
        }
        return CaptureStats(
            horizons=list(self.horizons), total_signals=entered, entered=entered,
            per_horizon=per_horizon, max_gain_stats=max_gain_stats,
        )
