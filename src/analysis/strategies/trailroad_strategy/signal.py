#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""量化火车轨（顺向火车轨）策略信号检测。

陶博士 SXHCG 公式拆解（天数=交易日）:
    SXHCG1: RPS120 + RPS250 > rps_sum_min
            RPS = 全市场横截面 N 日回报百分位(0~100)，见 rps.py。
            旧 _rps_approximate(sigmoid) 已废弃为无截面数据时的兜底，不用于正式扫描。
    SXHCG2: 均线多头排列
            收盘>MA20；近30日收盘>MA250≥25天；近30日>MA200≥25天；
            (近10日>MA20≥9天) 或 (近4日>MA10且>MA20各≥3天)
    SXHCG3: 20日最大回撤 ≤ max_drawdown_20d；收盘/250日最高收盘 ≥ close_to_250d_high_min
            （SXHCG32 用 HHV(C,250)=最高**收盘**，非最高价；修正点见 review）
    SXHCG4: MA20近N日上升 且 MA10≥MA20近N日  (或 当日MA10/MA20上升 且 MA10≥MA20)
    SXHCG5: (v3.0) 日换手率<10%（需股本数据，默认关）
    去重(BARSSINCEN): 信号**事件**后 signal_dedup_bars 日内不重复（仅回测枚举事件用）

接口:
    find_signals(...)  - 回测: 在整段历史上枚举全部信号事件(带去重)
    check_latest(...)  - 实盘选股: 判定**最新日**是否满足 SXHCG(无去重)，
                         对齐陶博士每日选股公式(条件选股公式末句即 SXHCG;，每日现判)。

RPS 通过 rps_lookup(code, date_str)->(rps120,rps250) 注入（横截面，由 rps.py 预算）；
未提供时用单股近似兜底(仅供单股测试，正式扫描必须提供 rps_lookup)。
"""
from typing import List, Optional, Dict, Any, Callable
import numpy as np

from ..base import StrategySignal
from .config import RailroadConfig

try:
    from numpy.lib.stride_tricks import sliding_window_view
except ImportError:  # numpy<1.20 兜底
    sliding_window_view = None


def _series(history, attr: str) -> Optional[np.ndarray]:
    if history is None:
        return None
    return getattr(history, attr, None) if hasattr(history, attr) else None


def _ma(arr: np.ndarray, period: int) -> np.ndarray:
    """简单移动平均，前 period-1 个位置填 nan。"""
    n = len(arr) if arr is not None else 0
    if n < period:
        return np.full(n, np.nan)
    out = np.full(n, np.nan)
    cumsum = np.cumsum(np.insert(arr, 0, 0.0))
    out[period - 1:] = (cumsum[period:] - cumsum[:-period]) / period
    return out


def _above_ma_count(closes: np.ndarray, ma: np.ndarray, lookback: int, i: int) -> int:
    """[i-lookback+1, i] 内收盘>MA 的天数（MA 为 nan 处跳过）。"""
    start = max(0, i - lookback + 1)
    seg_c = closes[start:i + 1]
    seg_m = ma[start:i + 1]
    valid = ~np.isnan(seg_m)
    return int(np.sum(seg_c[valid] > seg_m[valid]))


def _rps_approximate(closes: np.ndarray, i: int, period: int,
                     bench_closes: Optional[np.ndarray] = None) -> float:
    """单股近似 RPS（兜底，仅供无截面数据时测试，不用于正式扫描）。"""
    if i < period or closes[i - period] <= 0:
        return 0.0
    stock_ret = closes[i] / closes[i - period] - 1.0
    if bench_closes is not None and len(bench_closes) > i and bench_closes[i - period] > 0:
        bench_ret = bench_closes[i] / bench_closes[i - period] - 1.0
        return float(np.clip((stock_ret - bench_ret) * 50 + 50, 0, 100))
    return float(np.clip((stock_ret + 0.30) / 0.60 * 100, 0, 100))


def _rolling_max(arr: np.ndarray, period: int) -> np.ndarray:
    """长度 period（含当日）的滚动最大值；前 period-1 个为 nan。"""
    n = len(arr)
    out = np.full(n, np.nan)
    if n < period:
        return out
    if sliding_window_view is not None:
        win = sliding_window_view(arr, period)  # (n-period+1, period)
        out[period - 1:] = win.max(axis=1)
    else:
        for i in range(period - 1, n):
            out[i] = float(np.max(arr[i - period + 1:i + 1]))
    return out


def _prepare(code: str, history, config: RailroadConfig) -> Optional[Dict[str, Any]]:
    """预计算单股均线/最高收盘等，供逐日评估复用。"""
    closes = _series(history, 'closes')
    if closes is None:
        return None
    n = len(closes)
    if n < config.min_history_days:
        return None
    closes = np.asarray(closes, dtype=float)
    highs = np.asarray(_series(history, 'highs'), dtype=float)
    if highs.size == 0 or highs.shape != closes.shape:
        highs = closes.copy()
    lows = np.asarray(_series(history, 'lows'), dtype=float)
    if lows.size == 0 or lows.shape != closes.shape:
        lows = closes.copy()
    vols_raw = _series(history, 'volumes')
    volumes = np.asarray(vols_raw, dtype=float) if (vols_raw is not None and len(vols_raw) == len(closes)) else np.ones_like(closes)
    ma10 = _ma(closes, 10)
    ma20 = _ma(closes, 20)
    ma200 = _ma(closes, 200)
    ma250 = _ma(closes, 250)
    # SXHCG32: HHV(C,250) = 过去250日(含当日)最高**收盘**
    hhv_250c = _rolling_max(closes, 250)
    dates = list(_series(history, 'dates') or [])
    return dict(closes=closes, highs=highs, lows=lows, volumes=volumes,
                ma10=ma10, ma20=ma20, ma200=ma200, ma250=ma250, hhv_250c=hhv_250c,
                n=n, dates=dates)


def _min_start(config: RailroadConfig) -> int:
    """各技术条件所需的最小起始下标（保证 MA/lookback/250日高点均有效）。"""
    return max(
        config.c_above_ma250_lookback + 249,   # MA250 valid@249 + 30日lookback
        config.c_above_ma200_lookback + 199,
        config.c_above_ma20_lookback + 19,
        config.ma20_rising_lookback + 20,
        config.ma10_above_ma20_lookback + 20,
        19 + config.signal_dedup_bars,         # 20日回撤窗口
        249,                                    # HHV(C,250)
    )


def _resolve_rps(code: str, i: int, dates: List[str], config: RailroadConfig,
                 rps_lookup: Optional[Callable], bench_closes: Optional[np.ndarray],
                 closes: np.ndarray):
    """解析第 i 日的 (rps120, rps250)。截面模式无数据返回 None(跳过该日)。"""
    if config.rps_mode == 'approximate':
        r1 = _rps_approximate(closes, i, config.rps_120_days, bench_closes)
        r2 = _rps_approximate(closes, i, config.rps_250_days, bench_closes)
        return r1, r2
    # cross_sectional：优先用预算的横截面 RPS
    if rps_lookup is not None and i < len(dates):
        vals = rps_lookup(code, dates[i])
        if vals is not None:
            return float(vals[0]), float(vals[1])
        return None  # 截面数据不可用（历史不足/停牌）-> 跳过
    # 无 rps_lookup（单股测试）-> 近似兜底
    r1 = _rps_approximate(closes, i, config.rps_120_days, bench_closes)
    r2 = _rps_approximate(closes, i, config.rps_250_days, bench_closes)
    return r1, r2


def _eval_day(i: int, p: Dict[str, Any], config: RailroadConfig,
              rps120: float, rps250: float):
    """评估第 i 日是否满足全部 SXHCG 条件（不含去重）。返回 (bool, values)。"""
    closes = p['closes']; highs = p['highs']; lows = p['lows']; volumes = p['volumes']
    ma10 = p['ma10']; ma20 = p['ma20']; ma200 = p['ma200']; ma250 = p['ma250']
    hhv_250c = p['hhv_250c']
    close_i = closes[i]

    # === SXHCG1: RPS 条件 ===
    if rps120 + rps250 <= config.rps_sum_min:
        return False, None

    # === SXHCG2: 均线多头排列 ===
    if config.c_above_ma20 and not (not np.isnan(ma20[i]) and close_i > ma20[i]):
        return False, None
    if _above_ma_count(closes, ma250, config.c_above_ma250_lookback, i) < config.c_above_ma250_min_days:
        return False, None
    if _above_ma_count(closes, ma200, config.c_above_ma200_lookback, i) < config.c_above_ma200_min_days:
        return False, None
    c23 = _above_ma_count(closes, ma20, config.c_above_ma20_lookback, i) >= config.c_above_ma20_min_days
    c10 = _above_ma_count(closes, ma10, config.c_above_ma10_short_lookback, i) >= config.c_above_ma10_short_min_days
    c20 = _above_ma_count(closes, ma20, config.c_above_ma20_short_lookback, i) >= config.c_above_ma20_short_min_days
    if not (c23 or (c10 and c20)):
        return False, None

    # === SXHCG3: 回撤 + 距250日高点 ===
    # SXHCG31: 过去20日(含当日)最大回撤 ≤ 阈值
    if i < 19:
        return False, None
    h_20 = highs[i - 19:i + 1]          # 20 根（HHVBARS(H,20) 含当日）
    hh_pos = int(np.argmax(h_20))
    新高天数 = 19 - hh_pos               # 距最高点多少根
    新高价 = float(h_20[hh_pos])
    l_seg = lows[i - 19 + hh_pos:i + 1]  # 自最高点至当日
    新低价 = float(np.min(l_seg)) if len(l_seg) else 0.0
    if 新高价 <= 0:
        return False, None
    drawdown_20 = (新高价 - 新低价) / 新高价
    if drawdown_20 > config.max_drawdown_20d:
        return False, None
    # SXHCG32: 收盘 / 250日最高收盘 > 阈值  （HHV(C,250)，修正：用 closes 非 highs）
    if np.isnan(hhv_250c[i]) or hhv_250c[i] <= 0:
        return False, None
    if close_i / hhv_250c[i] <= config.close_to_250d_high_min:
        return False, None

    # === SXHCG4: 趋势 ===
    # SXHCG41: 近N日 MA20 上升 且 MA10≥MA20
    c411 = False
    if i >= config.ma20_rising_lookback:
        seg = ma20[i - config.ma20_rising_lookback + 1:i + 1]
        v = ~np.isnan(seg)
        c411 = bool(v.sum() >= 2 and np.all(np.diff(seg[v]) >= 0))
    c412 = False
    if i >= config.ma10_above_ma20_lookback:
        s10 = ma10[i - config.ma10_above_ma20_lookback + 1:i + 1]
        s20 = ma20[i - config.ma10_above_ma20_lookback + 1:i + 1]
        v = ~np.isnan(s10) & ~np.isnan(s20)
        c412 = bool(v.any() and np.all(s10[v] >= s20[v]))
    c41 = c411 and c412
    # SXHCG42: 当日 MA10/MA20 上升 且 MA10≥MA20
    c42 = False
    if config.use_sxhc42:
        c421 = ((not np.isnan(ma10[i]) and not np.isnan(ma10[i - 1]) and ma10[i] >= ma10[i - 1])
                if (config.ma10_rising and i >= 1) else True)
        c422 = ((not np.isnan(ma20[i]) and not np.isnan(ma20[i - 1]) and ma20[i] >= ma20[i - 1])
                if (config.ma20_rising and i >= 1) else True)
        c423 = ((not np.isnan(ma10[i]) and not np.isnan(ma20[i]) and ma10[i] >= ma20[i])
                if config.ma10_above_ma20 else True)
        c42 = c421 and c422 and c423
    if not (c41 or c42):
        return False, None

    # === SXHCG5: 换手率(v3.0) === （需股本数据，当前无法从日K获取，留扩展点）

    # === 流动性过滤(可选) ===
    if config.min_avg_turnover > 0:
        tl = config.turnover_lookback
        lo = max(0, i - tl)
        seg_t = volumes[lo:i] * 100.0 * closes[lo:i]
        avg_turn = float(seg_t.mean()) if (i - lo) > 0 else 0.0
        if avg_turn < config.min_avg_turnover:
            return False, None

    values = {
        'rps120': round(rps120, 1),
        'rps250': round(rps250, 1),
        'rps_sum': round(rps120 + rps250, 1),
        'close': float(close_i),
        'ma20': float(ma20[i]) if not np.isnan(ma20[i]) else 0.0,
        'ma250': float(ma250[i]) if not np.isnan(ma250[i]) else 0.0,
        'max_drawdown_20d': round(drawdown_20 * 100, 1),
        'close_to_250d_high': round(close_i / hhv_250c[i] * 100, 1),
        'signal_index': float(i),
    }
    return True, values


def find_signals(code: str, history, config: RailroadConfig,
                 restrict_recent: bool = False,
                 rps_lookup: Optional[Callable] = None,
                 benchmark_closes: Optional[np.ndarray] = None) -> List[StrategySignal]:
    """回测：在整段历史上枚举所有信号事件（带 BARSSINCEN 去重）。"""
    p = _prepare(code, history, config)
    if p is None:
        return []
    dates = p['dates']; n = p['n']; closes = p['closes']
    min_i = _min_start(config)
    if n <= min_i:
        return []

    signals: List[StrategySignal] = []
    last_sig = -9999
    for i in range(min_i, n):
        rps = _resolve_rps(code, i, dates, config, rps_lookup, benchmark_closes, closes)
        if rps is None:
            continue
        ok, values = _eval_day(i, p, config, rps[0], rps[1])
        if not ok:
            continue
        # 信号去重（BARSSINCEN）：事件后 dedup_bars 日内不重复
        if i - last_sig < config.signal_dedup_bars:
            continue
        last_sig = i
        signals.append(StrategySignal(
            code=code, signal_date=(dates[i] if i < len(dates) else str(i)),
            signal_index=i, score=float(rps[0] + rps[1]), values=values,
        ))

    if restrict_recent and signals:
        signals = [s for s in signals if (n - 1 - s.signal_index) < config.recent_days]
    return signals


def check_latest(code: str, history, config: RailroadConfig,
                 rps_lookup: Optional[Callable] = None,
                 benchmark_closes: Optional[np.ndarray] = None) -> Optional[Dict[str, float]]:
    """实盘选股：判定**最新日**(n-1)是否满足 SXHCG（无去重）。

    对齐陶博士每日选股：条件选股公式末句即 `SXHCG;`，每日现判当日是否满足，
    非依赖历史事件。故实盘扫描应用本函数，而非 find_signals(restrict_recent)。
    """
    p = _prepare(code, history, config)
    if p is None:
        return None
    dates = p['dates']; n = p['n']; closes = p['closes']
    min_i = _min_start(config)
    if n <= min_i:
        return None
    i = n - 1
    rps = _resolve_rps(code, i, dates, config, rps_lookup, benchmark_closes, closes)
    if rps is None:
        return None
    ok, values = _eval_day(i, p, config, rps[0], rps[1])
    if not ok:
        return None
    return values
