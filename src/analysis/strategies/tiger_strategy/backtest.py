#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""tiger 策略回测计算类（开发任务2 阶段2 子任务1）。

与策略无关的 backtest.py 不同，本类专门服务 tiger 策略，接受 TigerConfig + ReturnConfig，
按"买入时机/卖出时机/持有天数"计算收益。卖出价取卖出日的开盘或收盘（ReturnConfig.sell_mode），
持有 N 天 = sell_idx = buy_idx + N（相对买入日）。
"""
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any
import numpy as np

from .config import TigerConfig, ReturnConfig
from .signal import find_signals


@dataclass
class Trade:
    code: str
    signal_date: str
    a_date: str
    a_idx: int                        # A(首次放量大涨)在 history 中的下标，供复盘画图定位
    b_idx: int                        # B(二次放量突破=信号日)下标
    buy_date: str
    buy_idx: int
    buy_price: float
    score: float
    vol_ratio: float
    a_close: float
    b_close: float
    name: str = ''
    forward: Dict[int, Dict[str, float]] = field(default_factory=dict)  # fwd -> {sell_date, sell_price, ret_pct}


@dataclass
class BacktestStats:
    forward_days: List[int]
    total_signals: int
    signal_days: int
    total_days: int
    per_forward: Dict[int, Dict[str, float]] = field(default_factory=dict)


class TigerBacktester:
    """tiger 策略回测器。

    用法：
        bt = TigerBacktester(tiger_cfg, ret_cfg)
        trades, stats = bt.run(history_map, code2name={}, total_days=320)
    """

    def __init__(self, tiger_config: Optional[TigerConfig] = None,
                 return_config: Optional[ReturnConfig] = None):
        self.tiger_cfg = tiger_config or TigerConfig()
        self.ret_cfg = return_config or ReturnConfig()

    # ---------- 单股：信号 → 买入/卖出价 ----------
    def _entries(self, code: str, hist) -> List[Dict[str, Any]]:
        sigs = find_signals(code, hist, self.tiger_cfg, restrict_recent=False)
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
            else:  # b_close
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
        """返回 (sell_price or None) 依 sell_mode。"""
        if sell_idx >= len(arr_closes):
            return None
        if self.ret_cfg.sell_mode == 'open':
            if arr_opens is not None and sell_idx < len(arr_opens) and arr_opens[sell_idx] > 0:
                return float(arr_opens[sell_idx])
        return float(arr_closes[sell_idx])

    # ---------- 全量回测 ----------
    def run(self, history_map: Dict[str, Any], code2name: Optional[Dict[str, str]] = None,
            total_days: int = 320) -> (List[Trade], BacktestStats):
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
                    a_date=v.get('a_date', ''),
                    a_idx=int(v.get('a_index', -1)),
                    b_idx=sig.signal_index,
                    buy_date=e['buy_date'],
                    buy_idx=e['buy_idx'], buy_price=e['buy_price'],
                    score=sig.score, vol_ratio=v.get('vol_ratio', sig.score),
                    a_close=v.get('a_close', 0.0), b_close=v.get('b_close', 0.0),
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
        total_signals = len(trades)
        days_per = round(total_days / signal_days, 2) if signal_days else 9999.0
        return BacktestStats(
            forward_days=fwds, total_signals=total_signals,
            signal_days=signal_days, total_days=total_days,
            per_forward=per_fwd,
        )
