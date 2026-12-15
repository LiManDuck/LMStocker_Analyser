#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""进攻型分时策略 —— v2 实验回测（不机械持有，统计 1/2 日收益 + 涨停率）。

指标（相对买入价 = 信号日次日开盘价）：
  - ret1: 次日收盘 / 次日开盘 - 1
  - ret2: 第三日收盘 / 次日开盘 - 1
  - limit1 / limit2: 买入后第 1 / 2 日是否涨停
"""
from dataclasses import dataclass, field
from typing import Dict, List, Optional
import numpy as np

from .config import OffensiveIntradayConfig
from .signal import find_signals


def limit_up_thr(code: str, cfg: OffensiveIntradayConfig) -> float:
    code = str(code).zfill(6)
    return cfg.limit_up_pct_gem if code.startswith(('30', '68')) else cfg.limit_up_pct_main


def _is_limit_up(code, prev_close, close, cfg):
    if prev_close is None or prev_close <= 0 or close is None or close <= 0:
        return False
    return (close / prev_close - 1.0) * 100.0 >= limit_up_thr(code, cfg)


@dataclass
class SignalRecord:
    code: str
    name: str
    signal_date: str
    window_dates: str
    score: float
    cnt: int
    max_zf: float
    avg_vol: float
    pullback: float
    zf_3d: float
    buy_date: str = ''
    buy_price: float = 0.0
    ret1: Optional[float] = None
    ret2: Optional[float] = None
    limit1: bool = False
    limit2: bool = False
    excluded_limitup: bool = False
    excluded_price: bool = False


def build_records(minute_map: Dict, daily_map: Dict, cfg: OffensiveIntradayConfig,
                  code2name: Optional[Dict] = None) -> List[SignalRecord]:
    code2name = code2name or {}
    records: List[SignalRecord] = []
    for code, minute_days in minute_map.items():
        daily = daily_map.get(code)
        if daily is None:
            continue
        d_dates = list(getattr(daily, 'dates', None) or [])
        d_close = np.asarray(daily.closes, dtype=float)
        d_open = np.asarray(daily.opens, dtype=float) if getattr(daily, 'opens', None) is not None else d_close.copy()
        dn = len(d_close)
        if dn < 5:
            continue
        date2idx = {d: i for i, d in enumerate(d_dates)}
        for sig in find_signals(code, minute_days, cfg):
            ti = date2idx.get(sig.signal_date)
            if ti is None or ti + 2 >= dn:
                continue
            v = sig.values
            wd = str(v.get('window_dates', '')).split(',')
            if wd != d_dates[ti-cfg.window_days+1:ti+1]:
                continue
            rec = SignalRecord(
                code=code, name=code2name.get(code, ''),
                signal_date=sig.signal_date, window_dates=v.get('window_dates', ''),
                score=float(v.get('score', 0.0)), cnt=int(v.get('cnt', 0)),
                max_zf=float(v.get('max_zf', 0.0)), avg_vol=float(v.get('avg_vol', 0.0)),
                pullback=float(v.get('pullback', 0.0)), zf_3d=float(v.get('zf_3d', 0.0)),
            )
            # 涨停过滤：窗口内任意一天涨停则不算
            if cfg.exclude_limitup_in_window:
                has_lu = False
                for d in wd:
                    di = date2idx.get(d)
                    if di is None or di <= 0:
                        continue
                    if _is_limit_up(code, d_close[di - 1], d_close[di], cfg):
                        has_lu = True
                        break
                if has_lu:
                    rec.excluded_limitup = True
                    records.append(rec)
                    continue
            # 买入价 = 次日开盘
            buy_idx = ti + 1
            buy_price = float(d_open[buy_idx]) if d_open[buy_idx] > 0 else float(d_close[buy_idx])
            if buy_price <= 0:
                continue
            if cfg.price_max > 0 and d_close[ti] >= cfg.price_max:
                rec.excluded_price = True
                records.append(rec)
                continue
            rec.buy_date = d_dates[buy_idx]
            rec.buy_price = round(buy_price, 3)
            if d_open[buy_idx] > 0:
                rec.ret1 = round((d_close[buy_idx] / d_open[buy_idx] - 1.0) * 100.0, 2)
                if buy_idx + 1 < dn and d_open[buy_idx] > 0:
                    rec.ret2 = round((d_close[buy_idx + 1] / d_open[buy_idx] - 1.0) * 100.0, 2)
                rec.limit1 = _is_limit_up(code, d_close[buy_idx - 1], d_close[buy_idx], cfg)
                if buy_idx + 1 < dn:
                    rec.limit2 = _is_limit_up(code, d_close[buy_idx], d_close[buy_idx + 1], cfg)
            records.append(rec)
    return records


def summarize(records: List[SignalRecord], cfg: OffensiveIntradayConfig, top_n: int = 0) -> Dict:
    """对满足分数阈值 + 前 N 的信号做统计。"""
    cand = [r for r in records if not r.excluded_limitup and not r.excluded_price
            and r.score >= cfg.score_threshold and r.ret1 is not None]
    if top_n and top_n > 0:
        # 每个信号日按分数取前 N
        from collections import defaultdict
        by_date = defaultdict(list)
        for r in cand:
            by_date[r.signal_date].append(r)
        picked = []
        for d, lst in by_date.items():
            lst.sort(key=lambda x: x.score, reverse=True)
            picked += lst[:top_n]
        cand = picked

    ret1 = [r.ret1 for r in cand if r.ret1 is not None]
    ret2 = [r.ret2 for r in cand if r.ret2 is not None]
    def stat(arr):
        if not arr:
            return {'n': 0, 'win': 0.0, 'avg': 0.0, 'med': 0.0, 'gt20': 0.0}
        a = np.array(arr, dtype=float)
        return {'n': len(a), 'win': round(float(np.mean(a > 0)) * 100, 1),
                'avg': round(float(np.mean(a)), 2), 'med': round(float(np.median(a)), 2),
                'gt20': round(float(np.mean(a > 20)) * 100, 1)}
    n1 = len([r for r in cand if r.ret1 is not None])
    n2 = len([r for r in cand if r.ret2 is not None])
    lim1 = sum(1 for r in cand if r.limit1)
    lim2 = sum(1 for r in cand if r.limit2)
    return {
        'threshold': cfg.score_threshold, 'top_n': top_n,
        'n_signals': len(cand),
        'ret1': stat(ret1),
        'ret2': stat(ret2),
        'limit1_rate': round(lim1 / n1 * 100, 1) if n1 else 0.0,
        'limit2_rate': round(lim2 / n2 * 100, 1) if n2 else 0.0,
        'excluded_limitup': sum(1 for r in records if r.excluded_limitup),
        'excluded_price': sum(1 for r in records if r.excluded_price),
    }
