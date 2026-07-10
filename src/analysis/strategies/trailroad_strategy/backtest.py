#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""量化火车轨策略回测计算类。

按 RailroadConfig + ReturnConfig，计算买卖收益。
"""
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any
import numpy as np

from .config import RailroadConfig, ReturnConfig
from .signal import find_signals


@dataclass
class Trade:
    code: str
    signal_date: str
    signal_index: int                # 信号日在 history 中的下标
    buy_date: str
    buy_idx: int
    buy_price: float
    score: float
    rps120: float
    rps250: float
    close: float
    close_to_250d_high: float
    max_drawdown_20d: float
    name: str = ''
    forward: Dict[int, Dict[str, float]] = field(default_factory=dict)


@dataclass
class BacktestStats:
    forward_days: List[int]
    total_signals: int
    signal_days: int
    total_days: int
    per_forward: Dict[int, Dict[str, float]] = field(default_factory=dict)


class RailroadBacktester:
    """量化火车轨策略回测器。

    Args:
        config: RailroadConfig
        return_config: ReturnConfig
        rps_lookup: 横截面 RPS 查找函数 (code, date_str)->(rps120,rps250)；
                    None=单股近似兜底（正式回测应注入，由 recall.generate_recall 预算）。
    """

    def __init__(self, config: Optional[RailroadConfig] = None,
                 return_config: Optional[ReturnConfig] = None,
                 rps_lookup=None):
        self.cfg = config or RailroadConfig()
        self.ret_cfg = return_config or ReturnConfig()
        self.rps_lookup = rps_lookup

    def _entries(self, code: str, hist) -> List[Dict[str, Any]]:
        sigs = find_signals(code, hist, self.cfg, restrict_recent=False,
                            rps_lookup=self.rps_lookup)
        if not sigs:
            return []
        closes = np.asarray(hist.closes, dtype=float)
        opens = np.asarray(hist.opens, dtype=float) if getattr(hist, 'opens', None) is not None else closes.copy()
        dates = getattr(hist, 'dates', None) or []
        n = len(closes)
        bm = self.ret_cfg.buy_mode
        out = []
        for sig in sigs:
            b = sig.signal_index
            if bm == 'b1_open':
                buy_idx = b + 1
                if buy_idx >= n:
                    continue
                buy = float(opens[buy_idx]) if opens[buy_idx] > 0 else float(closes[buy_idx])
            elif bm == 'b1_close':
                buy_idx = b + 1
                if buy_idx >= n:
                    continue
                buy = float(closes[buy_idx])
            else:
                buy_idx = b
                buy = float(closes[b])
            if buy <= 0:
                continue
            out.append({
                'sig': sig, 'buy_idx': buy_idx, 'buy_price': buy,
                'buy_date': (dates[buy_idx] if buy_idx < len(dates) else str(buy_idx)),
            })
        return out

    def _sell_price(self, arr_closes, arr_opens, sell_idx: int):
        if sell_idx >= len(arr_closes):
            return None
        if self.ret_cfg.sell_mode == 'open':
            if arr_opens is not None and sell_idx < len(arr_opens) and arr_opens[sell_idx] > 0:
                return float(arr_opens[sell_idx])
        return float(arr_closes[sell_idx])

    def run(self, history_map: Dict[str, Any], code2name: Optional[Dict[str, str]] = None,
            total_days: int = 320) -> tuple:
        cost = self.ret_cfg.cost_bps / 1e4
        fwds = list(self.ret_cfg.forward_days)
        code2name = code2name or {}
        trades: List[Trade] = []
        sig_dates = set()

        for code, hist in history_map.items():
            entries = self._entries(code, hist)
            if not entries:
                continue
            closes = np.asarray(hist.closes, dtype=float)
            opens = np.asarray(hist.opens, dtype=float) if getattr(hist, 'opens', None) is not None else closes.copy()
            dates = getattr(hist, 'dates', None) or []
            for e in entries:
                sig = e['sig']
                v = sig.values
                sig_dates.add(sig.signal_date)
                t = Trade(
                    code=code, name=code2name.get(code, ''),
                    signal_date=sig.signal_date,
                    signal_index=sig.signal_index,
                    buy_date=e['buy_date'],
                    buy_idx=e['buy_idx'], buy_price=e['buy_price'],
                    score=sig.score,
                    rps120=v.get('rps120', 0),
                    rps250=v.get('rps250', 0),
                    close=v.get('close', 0),
                    close_to_250d_high=v.get('close_to_250d_high', 0),
                    max_drawdown_20d=v.get('max_drawdown_20d', 0),
                )
                for fwd in fwds:
                    sell_idx = e['buy_idx'] + fwd
                    sell = self._sell_price(closes, opens, sell_idx)
                    if sell is None:
                        continue
                    net = sell / e['buy_price'] - 1.0 - 2 * cost
                    t.forward[fwd] = {
                        'sell_date': (dates[sell_idx] if sell_idx < len(dates) else str(sell_idx)),
                        'sell_price': round(sell, 4),
                        'ret_pct': round(net * 100, 2),
                    }
                trades.append(t)

        stats = self._stats(trades, fwds, total_days, len(sig_dates))
        return trades, stats

    def _stats(self, trades: List[Trade], fwds: List[int], total_days: int, signal_days: int) -> BacktestStats:
        per_fwd: Dict[int, Dict[str, float]] = {}
        for fwd in fwds:
            rets = [t.forward[fwd]['ret_pct'] for t in trades if fwd in t.forward]
            if rets:
                arr = np.array(rets, dtype=float)
                std = float(np.std(arr, ddof=1)) if len(arr) > 1 else 0.0
                per_fwd[fwd] = {
                    'valid': len(rets),
                    'win_rate': round(float(np.mean(arr > 0)), 4),
                    'avg_return_pct': round(float(np.mean(arr)), 2),
                    'median_return_pct': round(float(np.median(arr)), 2),
                    'max_return_pct': round(float(np.max(arr)), 2),
                    'min_return_pct': round(float(np.min(arr)), 2),
                    'sharpe': round(float(np.mean(arr) / std), 3) if std > 0 else 0.0,
                }
            else:
                per_fwd[fwd] = {'valid': 0, 'win_rate': 0.0, 'avg_return_pct': 0.0,
                                'median_return_pct': 0.0, 'max_return_pct': 0.0,
                                'min_return_pct': 0.0, 'sharpe': 0.0}
        return BacktestStats(
            forward_days=fwds, total_signals=len(trades),
            signal_days=signal_days, total_days=total_days,
            per_forward=per_fwd,
        )
