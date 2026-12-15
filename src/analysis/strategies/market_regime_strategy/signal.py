#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""大盘阶段分析策略信号检测。

对某一日 i，在 windows(如 [5,10,15,30]) 每个观察窗口上计算：
  - 大盘收益 market_ret = bench[i]/bench[i-W]-1
  - 个股收益 stock_ret = close[i]/close[i-W]-1
  - 超额收益 excess = stock_ret - market_ret
再按大盘收益划分阶段(regime)：下跌/震荡/上升。

三种能力的贡献(contribution)：
  - 下跌(调整) -> excess   (抗跌：跌得比大盘少，超额为正即好)
  - 震荡       -> stock_ret(进攻：震荡中自身仍上涨为正即好)
  - 上升       -> excess   (共振：涨得不少于大盘，超额非负即好)

综合得分 score = 加权平均贡献 × 100(百分比)，越高越强。
同时给出三种能力是否达标的布尔判定(抗跌/进攻/共振)用于识别"强势票"。
"""
from typing import List, Optional
import numpy as np

from ..base import StrategySignal
from .config import MarketRegimeConfig


def _series(history, attr):
    if history is None:
        return None
    return getattr(history, attr, None) if hasattr(history, attr) else None


def classify_regime(market_ret_pct, threshold_pct):
    """按大盘收益(%)划分阶段：'down'(下跌/调整) / 'sideways'(震荡) / 'up'(上升)。"""
    if market_ret_pct <= -threshold_pct:
        return 'down'
    if market_ret_pct >= threshold_pct:
        return 'up'
    return 'sideways'


_REGIME_LABEL = {'down': '下跌', 'sideways': '震荡', 'up': '上升'}


def evaluate_day(stock_closes, bench_closes, i, config):
    """评估第 i 日。返回 (score, values) 或 (None, None)（数据不足/无基准）。"""
    windows = config.windows or [5, 10, 15, 30]
    max_w = max(windows)
    if i < max_w or i >= len(stock_closes):
        return None, None
    if bench_closes is None or i >= len(bench_closes):
        return None, None

    if not np.isfinite(bench_closes[i]) or bench_closes[i] <= 0:
        return None, None
    rows = []
    wsum = 0.0
    csum = 0.0
    for w in windows:
        base_s = stock_closes[i - w]
        base_b = bench_closes[i - w]
        if base_s <= 0 or not np.isfinite(base_b) or base_b <= 0:
            return None, None
        sr = stock_closes[i] / base_s - 1.0
        mr = bench_closes[i] / base_b - 1.0
        ex = sr - mr
        regime = classify_regime(mr * 100.0, config.regime_threshold_pct)
        if regime == 'down':
            c = ex
            wgt = config.down_weight
        elif regime == 'up':
            c = ex
            wgt = config.up_weight
        else:
            c = sr
            wgt = config.sideways_weight
        wsum += wgt
        csum += c * wgt
        rows.append({
            'window': int(w),
            'market_ret_pct': round(mr * 100.0, 2),
            'stock_ret_pct': round(sr * 100.0, 2),
            'excess_pct': round(ex * 100.0, 2),
            'contribution_pct': round(c * 100.0, 2),
            'regime': regime,
        })

    if wsum <= 0 or not rows:
        return None, None

    score = csum / wsum * 100.0

    down_rows = [r for r in rows if r['regime'] == 'down']
    side_rows = [r for r in rows if r['regime'] == 'sideways']
    up_rows = [r for r in rows if r['regime'] == 'up']

    resist = bool(down_rows) and all(r['excess_pct'] > 0 for r in down_rows)
    attack = bool(side_rows) and all(r['stock_ret_pct'] > 0 for r in side_rows)
    resonate = bool(up_rows) and all(r['excess_pct'] >= 0 for r in up_rows)
    is_strong = bool(resist or not down_rows) and bool(attack or not side_rows) and bool(resonate or not up_rows)

    values = {
        'score_pct': round(score, 2),
        'n_windows': len(rows),
        'n_down': len(down_rows),
        'n_sideways': len(side_rows),
        'n_up': len(up_rows),
        'avg_excess_pct': round(float(np.mean([r['excess_pct'] for r in rows])), 2),
        'avg_stock_ret_pct': round(float(np.mean([r['stock_ret_pct'] for r in rows])), 2),
        'avg_market_ret_pct': round(float(np.mean([r['market_ret_pct'] for r in rows])), 2),
        'resist': resist,
        'attack': attack,
        'resonate': resonate,
        'is_strong': is_strong,
        'detail': _fmt_rows(rows),
    }
    return score, values


def _fmt_rows(rows):
    """把各窗口明细格式化为可读串（用于报告/邮件）。"""
    parts = []
    for r in rows:
        parts.append(
            "%d日:%s(大盘%+.1f%% 个股%+.1f%% 超额%+.1f%%)" % (
                r['window'], _REGIME_LABEL.get(r['regime'], r['regime']),
                r['market_ret_pct'], r['stock_ret_pct'], r['excess_pct'],
            )
        )
    return " | ".join(parts)


def find_signals(code, history, config, restrict_recent=False, benchmark_closes=None):
    """回测：在整段历史上枚举所有 score > signal_threshold 的"强势日"。"""
    closes = _series(history, 'closes')
    if closes is None:
        return []
    closes = np.asarray(closes, dtype=float)
    dates = list(_series(history, 'dates') or [])
    n = len(closes)
    if benchmark_closes is None:
        return []
    nb = len(benchmark_closes)
    if n <= config.min_history_days or nb <= config.min_history_days:
        return []


    if n != nb:
        return []
    m = n
    stock = closes[-m:]
    bench = benchmark_closes[-m:]
    offset = n - m

    signals = []
    for i in range(config.min_history_days, m):
        score, values = evaluate_day(stock, bench, i, config)
        if score is None:
            continue
        if score <= config.signal_threshold:
            continue
        orig_i = i + offset
        signals.append(StrategySignal(
            code=code,
            signal_date=(dates[orig_i] if orig_i < len(dates) else str(orig_i)),
            signal_index=orig_i,
            score=float(score),
            values=values,
        ))

    if restrict_recent and signals:
        signals = [s for s in signals if (n - 1 - s.signal_index) < config.recent_days]
    return signals


def find_entry_signals(code, history, config, benchmark_closes=None):
    """回测专用：枚举"首次进入强势区"的事件信号（稀疏化）。

    信号触发条件（同日全部满足）：
      1. score > signal_threshold
      2. (require_strong) is_strong 为真（三能力兼备）
      3. (entry_mode='cross') 前一日非强势（首次进入强势区，避免密集重复信号）
      4. 距同股上一信号 >= dedup_days

    返回 signal_index 为 trigger 日的 StrategySignal 列表。
    """
    closes = _series(history, 'closes')
    if closes is None:
        return []
    closes = np.asarray(closes, dtype=float)
    dates = list(_series(history, 'dates') or [])
    n = len(closes)
    if benchmark_closes is None:
        return []
    nb = len(benchmark_closes)
    if n <= config.min_history_days or nb <= config.min_history_days:
        return []

    if n != nb:
        return []
    m = n
    stock = closes[-m:]
    bench = benchmark_closes[-m:]
    offset = n - m

    signals = []
    last_sig = -9999
    prev_strong = False
    for i in range(config.min_history_days, m):
        score, values = evaluate_day(stock, bench, i, config)
        if score is None:
            prev_strong = False
            continue
        strong = bool(values.get('is_strong', False))
        qualifies = score > config.signal_threshold
        if config.require_strong:
            qualifies = qualifies and strong
        cur_strong = qualifies

        if cur_strong:
            # 首次进入：entry_mode='cross' 时要求前一日非强势
            if config.entry_mode == 'cross' and prev_strong:
                pass
            elif config.entry_mode == 'any' and (i - last_sig) < config.dedup_days:
                pass
            else:
                if (i - last_sig) >= config.dedup_days:
                    orig_i = i + offset
                    signals.append(StrategySignal(
                        code=code,
                        signal_date=(dates[orig_i] if orig_i < len(dates) else str(orig_i)),
                        signal_index=orig_i,
                        score=float(score),
                        values=values,
                    ))
                    last_sig = i
        prev_strong = cur_strong
    return signals


def check_latest(code, history, config, benchmark_closes=None):
    """实时选股：判定最新日(n-1)的得分与能力，返回 values 或 None。"""
    closes = _series(history, 'closes')
    if closes is None:
        return None
    closes = np.asarray(closes, dtype=float)
    n = len(closes)
    if benchmark_closes is None:
        return None
    nb = len(benchmark_closes)
    if n <= config.min_history_days or nb <= config.min_history_days:
        return None
    if n != nb:
        return None
    m = n
    stock = closes[-m:]
    bench = benchmark_closes[-m:]
    score, values = evaluate_day(stock, bench, m - 1, config)
    if score is None:
        return None
    return values
