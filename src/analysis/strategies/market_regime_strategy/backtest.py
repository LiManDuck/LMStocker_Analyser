#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""大盘阶段分析策略（market_regime_strategy）回测计算类。

信号："首次进入强势区"（find_entry_signals 枚举，稀疏化）。
回测：
  - 买入: 信号日 B+1 开盘价（A股 T+1）
  - 卖出: 当天盘中跌破「昨收 x (1 - drop_exit_pct/100)」即按该价卖出；
          买入当天触发则次日开盘卖；未止损则持有到期(max_hold_days)按收盘价卖。
  - 同时统计各观察期(horizon)收盘涨幅，供对比与展示。
"""
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any
import numpy as np

from .config import MarketRegimeConfig
from .signal import find_entry_signals


@dataclass
class RegimeTrade:
    code: str
    name: str
    signal_date: str          # 触发日
    signal_index: int
    score: float              # 综合得分(%)
    avg_excess_pct: float
    avg_stock_ret_pct: float
    avg_market_ret_pct: float
    resist: bool
    attack: bool
    resonate: bool
    buy_date: str
    buy_idx: int
    buy_price: float
    exit_date: str = ""
    exit_idx: int = -1
    exit_price: float = 0.0
    exit_reason: str = ""     # stop / max_hold / still_holding
    holding_days: int = 0
    ret_pct: float = 0.0
    max_gain_pct: float = 0.0
    max_dd_pct: float = 0.0
    forward: Dict[int, Optional[float]] = field(default_factory=dict)


@dataclass
class RegimeStats:
    horizons: List[int]
    total_signals: int
    entered: int
    closed: int
    still_holding: int
    per_horizon: Dict[int, Dict[str, float]] = field(default_factory=dict)
    realized: Dict[str, float] = field(default_factory=dict)


DEFAULT_HORIZONS = [5, 10, 20, 40, 60]


class MarketRegimeBacktester:
    def __init__(self, config=None, horizons=None):
        self.config = config or MarketRegimeConfig()
        self.horizons = list(horizons or DEFAULT_HORIZONS)

    def _entries(self, code, hist, bench):
        sigs = find_entry_signals(code, hist, self.config, benchmark_closes=bench)
        if not sigs:
            return []
        closes = np.asarray(hist.closes, dtype=float)
        opens = np.asarray(hist.opens, dtype=float) if getattr(hist, "opens", None) is not None else closes.copy()
        dates = list(getattr(hist, "dates", None) or [])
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
                "sig": sig, "buy_idx": buy_idx, "buy_price": buy,
                "buy_date": (dates[buy_idx] if buy_idx < len(dates) else str(buy_idx)),
            })
        return out

    def _run_exit(self, closes, opens, highs, lows, buy_idx, buy_price, max_hold):
        """卖出：stop 模式=盘中跌-8%止损 + 最大持有期；fixed_hold 模式=固定持有到期。"""
        n = len(closes)
        if getattr(self.config, "exit_mode", "stop") == "fixed_hold":
            exit_idx = min(buy_idx + max_hold, n - 1)
            return exit_idx, float(closes[exit_idx]), "max_hold" if buy_idx + max_hold < n else "still_holding"
        stop = self.config.drop_exit_pct / 100.0
        exit_idx = -1
        exit_price = 0.0
        reason = ""
        for t in range(buy_idx, min(buy_idx + max_hold + 1, n)):
            if t > 0 and closes[t - 1] > 0:
                stop_level = closes[t - 1] * (1.0 - stop)
                if float(lows[t]) <= stop_level:
                    if t == buy_idx and t + 1 < n:
                        exit_idx = t + 1
                        exit_price = float(opens[t + 1]) if opens[t + 1] > 0 else float(closes[t + 1])
                    elif t > buy_idx:
                        exit_idx = t
                        exit_price = min(float(opens[t]), stop_level)
                    else:
                        break
                    reason = "stop"
                    break
        if exit_idx < 0:
            exit_idx = min(buy_idx + max_hold, n - 1)
            exit_price = float(closes[exit_idx])
            reason = "max_hold" if buy_idx + max_hold < n else "still_holding"
        return exit_idx, exit_price, reason

    def run(self, history_map, code2name=None, bench=None):
        code2name = code2name or {}
        if bench is None:
            raise ValueError("market_regime 回测需要基准指数收盘价 bench")
        trades: List[RegimeTrade] = []
        for code, hist in history_map.items():
            from src.data.history_fetcher import align_benchmark
            aligned = align_benchmark(hist, bench) if isinstance(bench, dict) else bench
            entries = self._entries(code, hist, aligned)
            if not entries:
                continue
            closes = np.asarray(hist.closes, dtype=float)
            opens = np.asarray(hist.opens, dtype=float) if getattr(hist, "opens", None) is not None else closes.copy()
            highs = np.asarray(hist.highs, dtype=float) if getattr(hist, "highs", None) is not None else closes.copy()
            lows = np.asarray(hist.lows, dtype=float) if getattr(hist, "lows", None) is not None else closes.copy()
            dates = list(getattr(hist, "dates", None) or [])
            n = len(closes)
            for e in entries:
                sig = e["sig"]
                v = sig.values
                t = RegimeTrade(
                    code=code, name=code2name.get(code, ""),
                    signal_date=sig.signal_date, signal_index=sig.signal_index,
                    score=round(sig.score, 2),
                    avg_excess_pct=float(v.get("avg_excess_pct", 0.0)),
                    avg_stock_ret_pct=float(v.get("avg_stock_ret_pct", 0.0)),
                    avg_market_ret_pct=float(v.get("avg_market_ret_pct", 0.0)),
                    resist=bool(v.get("resist", False)),
                    attack=bool(v.get("attack", False)),
                    resonate=bool(v.get("resonate", False)),
                    buy_date=e["buy_date"], buy_idx=e["buy_idx"], buy_price=e["buy_price"],
                )
                exit_idx, exit_price, reason = self._run_exit(
                    closes, opens, highs, lows, e["buy_idx"], e["buy_price"], self.config.max_hold_days)
                t.exit_idx = exit_idx
                t.exit_price = round(float(exit_price), 4)
                t.exit_reason = reason
                t.holding_days = exit_idx - e["buy_idx"]
                t.ret_pct = round((exit_price / e["buy_price"] - 1.0) * 100.0, 2)
                seg_h = highs[e["buy_idx"]:exit_idx + 1]
                seg_l = lows[e["buy_idx"]:exit_idx + 1]
                t.max_gain_pct = round((float(np.max(seg_h)) / e["buy_price"] - 1.0) * 100.0, 2) if len(seg_h) else 0.0
                t.max_dd_pct = round((float(np.min(seg_l)) / e["buy_price"] - 1.0) * 100.0, 2) if len(seg_l) else 0.0
                t.exit_date = (dates[exit_idx] if exit_idx < len(dates) else str(exit_idx))
                for T in self.horizons:
                    ei = e["buy_idx"] + T
                    if ei >= n or closes[ei] <= 0:
                        t.forward[T] = None
                    else:
                        t.forward[T] = round((closes[ei] / e["buy_price"] - 1.0) * 100.0, 2)
                trades.append(t)
        stats = self._stats(trades)
        return trades, stats

    def _stats(self, trades):
        entered = len(trades)
        complete = [t for t in trades if t.exit_reason != 'still_holding']
        closed = len(complete)
        still = entered - closed
        rets = [t.ret_pct for t in complete]
        realized = {}
        if rets:
            arr = np.array(rets, dtype=float)
            std = float(np.std(arr, ddof=1)) if len(arr) > 1 else 0.0
            holdings = [t.holding_days for t in complete]
            realized = {
                "valid": int(len(rets)),
                "win_rate": round(float(np.mean(arr > 0)), 4),
                "avg_return_pct": round(float(np.mean(arr)), 2),
                "median_return_pct": round(float(np.median(arr)), 2),
                "max_return_pct": round(float(np.max(arr)), 2),
                "min_return_pct": round(float(np.min(arr)), 2),
                "gt20_pct": round(float(np.mean(arr > 20.0)), 4),
                "gt50_pct": round(float(np.mean(arr > 50.0)), 4),
                "avg_holding_days": round(float(np.mean(holdings)), 1),
                "median_holding_days": round(float(np.median(holdings)), 1),
                "sharpe": round(float(np.mean(arr) / std), 3) if std > 0 else 0.0,
            }
        per_horizon = {}
        for T in self.horizons:
            hs = [t.forward[T] for t in trades if t.forward.get(T) is not None]
            if hs:
                a2 = np.array(hs, dtype=float)
                per_horizon[T] = {
                    "valid": int(len(hs)),
                    "win_rate": round(float(np.mean(a2 > 0)), 4),
                    "avg_return_pct": round(float(np.mean(a2)), 2),
                    "median_return_pct": round(float(np.median(a2)), 2),
                    "gt20_pct": round(float(np.mean(a2 > 20.0)), 4),
                    "gt50_pct": round(float(np.mean(a2 > 50.0)), 4),
                }
            else:
                per_horizon[T] = {"valid": 0, "win_rate": 0.0, "avg_return_pct": 0.0,
                                  "median_return_pct": 0.0, "gt20_pct": 0.0, "gt50_pct": 0.0}
        return RegimeStats(
            horizons=list(self.horizons), total_signals=entered, entered=entered,
            closed=closed, still_holding=still, per_horizon=per_horizon, realized=realized,
        )
