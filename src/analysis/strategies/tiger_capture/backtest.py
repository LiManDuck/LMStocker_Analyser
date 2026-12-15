#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""tiger_capture 回测计算类（v2：单日跌超，让利润奔跑）。

用户要求（v2）：
  - 买入点 = B+1 开盘（B 日涨停封死无法买入，次日开盘为自然入场）
  - 卖出：一直持有，直到某一天单日跌幅超过 drop_exit_pct 个点（默认 8 个点），
    当日收盘价卖出（让利润奔跑）
  - 若数据窗口内未触发卖出，标记为"仍持有"并按最后一日收盘价计

同时保留各观察期(horizon)收盘涨幅，用于与 v1（固定观察期、无卖出）做对比。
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
    mid_high_pct: float
    vol_ratio: float
    b_change: float
    buy_date: str
    buy_idx: int              # B+1 下标
    buy_price: float
    # 单日跌超卖出
    exit_date: str = ''
    exit_idx: int = -1
    exit_price: float = 0.0
    exit_reason: str = ''     # 'stop' / 'green' / 'still_holding'
    holding_days: int = 0
    ret_pct: float = 0.0      # 实现收益率(%）
    max_gain_pct: float = 0.0
    max_dd_pct: float = 0.0
    # 各观察期涨幅（对比 v1 用）
    forward: Dict[int, Optional[float]] = field(default_factory=dict)
    a_index: int = -1
    b_index: int = -1


@dataclass
class CaptureStats:
    horizons: List[int]
    total_signals: int
    entered: int
    closed: int               # 已触发卖出
    still_holding: int        # 数据窗口内未触发卖出
    excluded_yiziban: int = 0        # 剔除 B+1 一字板
    per_horizon: Dict[int, Dict[str, float]] = field(default_factory=dict)
    realized: Dict[str, float] = field(default_factory=dict)


DEFAULT_HORIZONS = [5, 10, 20, 40, 60, 120, 250]


class TigerCaptureBacktester:
    def __init__(self, config=None, horizons=None):
        self.config = config or TigerCaptureConfig()
        self.horizons = list(horizons or DEFAULT_HORIZONS)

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
            out.append({
                'sig': sig, 'buy_idx': buy_idx, 'buy_price': buy,
                'buy_date': (dates[buy_idx] if buy_idx < len(dates) else str(buy_idx)),
            })
        return out

    @staticmethod
    def _is_yiziban(opens, highs, lows, closes, idx):
        """一字板：当日开=高=低=收（封死，无法买入）。"""
        if idx < 0 or idx >= len(closes):
            return False
        o, h, l, c = opens[idx], highs[idx], lows[idx], closes[idx]
        return abs(o - h) < 1e-6 and abs(h - l) < 1e-6 and abs(l - c) < 1e-6

    def _run_exit(self, closes, opens, highs, lows, buy_idx, buy_price):
        """每天挂条件单：当天盘中跌破「昨收 x (1 - drop_exit_pct/100)」即按该价卖出。

        T+1：买入当天若触发，无法当日卖出，改为下一交易日开盘价卖出。

        Returns (exit_idx, exit_price, exit_reason, holding_days, ret_pct, max_gain, max_dd).
        """
        n = len(closes)
        stop = self.config.drop_exit_pct / 100.0
        green = getattr(self.config, 'drop_green_exit_pct', 5.0) / 100.0
        exit_idx = -1
        exit_price = 0.0
        reason = 'still_holding'
        for t in range(buy_idx, n):
            if t == 0:
                continue
            prev_close = float(closes[t - 1])
            if prev_close <= 0:
                continue
            # 条件1：盘中跌破昨收 -8%（条件单，立即按该价卖出）
            stop_level = prev_close * (1.0 - stop)
            if float(lows[t]) <= stop_level:
                if t == buy_idx and t + 1 < n:
                    # T+1：买入当天触发，次日开盘价卖出
                    exit_idx = t + 1
                    exit_price = float(opens[t + 1]) if opens[t + 1] > 0 else float(closes[t + 1])
                elif t > buy_idx:
                    # 当日盘中触发，按 -8% 价格卖出
                    exit_idx = t
                    exit_price = min(float(opens[t]), stop_level)
                else:
                    break  # 买入当天触发且无次日数据，视为仍持有
                reason = 'stop'
                break
            # 条件2（v4）：日线绿线 -5%（收盘较昨收跌超 drop_green_exit_pct 个点，收盘走人）
            if t > buy_idx and float(closes[t]) <= prev_close * (1.0 - green):
                exit_idx = t
                exit_price = float(closes[t])
                reason = 'green'
                break
        if exit_idx < 0:
            exit_idx = n - 1
            reason = 'still_holding'
            exit_price = float(closes[exit_idx])
        holding_days = exit_idx - buy_idx
        ret = (exit_price / buy_price - 1.0) * 100.0
        seg_h = highs[buy_idx:exit_idx + 1]
        seg_l = lows[buy_idx:exit_idx + 1]
        max_gain = (float(np.max(seg_h)) / buy_price - 1.0) * 100.0 if len(seg_h) else 0.0
        max_dd = (float(np.min(seg_l)) / buy_price - 1.0) * 100.0 if len(seg_l) else 0.0
        return exit_idx, exit_price, reason, holding_days, ret, max_gain, max_dd

    def run(self, history_map, code2name=None):
        code2name = code2name or {}
        trades: List[CaptureTrade] = []
        raw_total = 0
        excl_yizi = 0
        for code, hist in history_map.items():
            entries = self._entries(code, hist)
            if not entries:
                continue
            closes = np.asarray(hist.closes, dtype=float)
            opens = np.asarray(hist.opens, dtype=float) if getattr(hist, 'opens', None) is not None else closes.copy()
            highs = np.asarray(hist.highs, dtype=float) if getattr(hist, 'highs', None) is not None else closes.copy()
            lows = np.asarray(hist.lows, dtype=float) if getattr(hist, 'lows', None) is not None else closes.copy()
            dates = list(getattr(hist, 'dates', None) or [])
            n = len(closes)
            raw_total += len(entries)
            for e in entries:
                sig = e['sig']
                v = sig.values
                # 剔除 B+1 一字板（买不进去）
                if self.config.exclude_yiziban and self._is_yiziban(opens, highs, lows, closes, e['buy_idx']):
                    excl_yizi += 1
                    continue
                # 单日跌超卖出
                exit_idx, exit_price, reason, holding, ret, mg, md = self._run_exit(
                    closes, opens, highs, lows, e['buy_idx'], e['buy_price'])
                t = CaptureTrade(
                    code=code, name=code2name.get(code, ''),
                    signal_date=sig.signal_date, a_date=v.get('a_date', ''),
                    a_index=int(v.get('a_index', -1)), b_index=int(sig.signal_index),
                    interval=int(v.get('interval', 0)),
                    break_pct=float(v.get('break_pct', 0.0)),
                    mid_high_pct=float(v.get('mid_high_pct', 0.0)),
                    vol_ratio=float(v.get('vol_ratio', 0.0)),
                    b_change=float(v.get('b_change', 0.0)),
                    buy_date=e['buy_date'], buy_idx=e['buy_idx'], buy_price=e['buy_price'],
                )
                t.exit_idx = exit_idx
                t.exit_price = round(float(exit_price), 4)
                t.exit_reason = reason
                t.holding_days = int(holding)
                t.ret_pct = round(ret, 2)
                t.max_gain_pct = round(mg, 2)
                t.max_dd_pct = round(md, 2)
                t.exit_date = (dates[exit_idx] if exit_idx < len(dates) else str(exit_idx))
                # 观察期涨幅（对比 v1）
                for T in self.horizons:
                    ei = e['buy_idx'] + T
                    if ei >= n or closes[ei] <= 0:
                        t.forward[T] = None
                    else:
                        t.forward[T] = round((closes[ei] / e['buy_price'] - 1.0) * 100.0, 2)
                trades.append(t)

        stats = self._stats(trades, raw_total, excl_yizi)
        return trades, stats

    def _stats(self, trades, raw_total=0, excl_yizi=0):
        entered = len(trades)
        closed = sum(1 for t in trades if t.exit_reason in ('stop', 'green'))
        still = sum(1 for t in trades if t.exit_reason == 'still_holding')
        rets = [t.ret_pct for t in trades if t.exit_reason != 'still_holding']
        holdings = [t.holding_days for t in trades if t.exit_reason != 'still_holding']
        realized = {}
        if rets:
            arr = np.array(rets, dtype=float)
            std = float(np.std(arr, ddof=1)) if len(arr) > 1 else 0.0
            realized = {
                'valid': int(len(rets)),
                'win_rate': round(float(np.mean(arr > 0)), 4),
                'avg_return_pct': round(float(np.mean(arr)), 2),
                'median_return_pct': round(float(np.median(arr)), 2),
                'max_return_pct': round(float(np.max(arr)), 2),
                'min_return_pct': round(float(np.min(arr)), 2),
                'gt20_pct': round(float(np.mean(arr > 20.0)), 4),
                'gt50_pct': round(float(np.mean(arr > 50.0)), 4),
                'gt100_pct': round(float(np.mean(arr > 100.0)), 4),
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
                    'gt50_pct': round(float(np.mean(a2 > 50.0)), 4),
                    'gt100_pct': round(float(np.mean(a2 > 100.0)), 4),
                }
            else:
                per_horizon[T] = {'valid': 0, 'win_rate': 0.0, 'avg_return_pct': 0.0,
                                  'median_return_pct': 0.0, 'gt50_pct': 0.0, 'gt100_pct': 0.0}
        return CaptureStats(
            horizons=list(self.horizons), total_signals=raw_total, entered=entered,
            closed=closed, still_holding=still,
            excluded_yiziban=excl_yizi,
            per_horizon=per_horizon, realized=realized,
        )

