"""Tiger 的两个主板形态。信号只使用截至触发日的报价，入场另由研究层决定。"""
from dataclasses import dataclass
from functools import lru_cache
import sqlite3
import zlib

import numpy as np

from config.stock_universe import is_main_board_code
from src.analysis.strategies.base import StrategySignal
from src.data.minute_archive import DAILY_SOURCE, DB


JIUYANG = "tiger_capture"
EMEI = "tiger_strategy"
VERSIONS = {JIUYANG: "J1", EMEI: "E1"}
LOOKBACK = 60
MIN_VOLUME = 1.5
LOW_CEILING = 1.20
MIN_GAP, MAX_GAP = 10, 100
EPS = 1e-9
COMMON = ("A 为前一日未封板的收盘涨停，A 前收不高于前 60 日最低价的 120%，"
          "A 量严格大于前 60 日均量 1.5 倍，超过前 60 日所有成交量加分。")
NOTES = {
    JIUYANG: COMMON + "A、B 两次收盘涨停之间有 10–100 个完整交易日，期间无涨停，"
             "各日低点不低于 A 低点的 96%，高点不高于 A 高点的 104%。以 B 日为信号。",
    EMEI: COMMON + "A 后至少隔一日，全程含触发日守住 A 低点，"
          "首次盘中到达 A 高点的 110% 发出信号。采用简化规则，不另判上影线。",
}
SCORES = {
    JIUYANG: "0.8 × 中间日数 + 10 × 天量 + 5 × 量能分 + 5 × 低位分",
    EMEI: "40 × 天量 + 30 × 量能分 + 20 × 低位分 + 10 × min(中间日数 / 20, 1)",
}
SCORE_NOTE = ("天量为 A 量严格大于前 60 日最大量时取 1，否则取 0。"
              "量能分 = min(A 量 / 前 60 日均量 / 5, 1)。"
              "低位分 = 1 − (A 前收 / 前 60 日最低价 − 1) / 0.2。")


@dataclass(frozen=True)
class Limits:
    sealed: np.ndarray
    blocked: np.ndarray
    normal: np.ndarray
    exact: np.ndarray


def _limit_cents(previous):
    # 先将昨收参考价转为分，再对 110% 四舍五入，避免二进制末位误差。
    cents = np.floor(previous * 100 + .5 + EPS)
    return np.floor((11 * cents + 5) / 10)


@lru_cache(maxsize=16)
def _snapshot(code):
    """只读已冻结的未复权日线，不在日更时联网或写入档案。"""
    if not DB.is_file():
        return None
    db = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=10)
    try:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='daily_float'").fetchone():
            return None
        row = db.execute("SELECT body FROM daily_float WHERE symbol=? AND source=?",
                         (code, DAILY_SOURCE)).fetchone()
    finally:
        db.close()
    if row is None:
        return None
    return np.frombuffer(zlib.decompress(row[0]), dtype="<f8").reshape(-1, 11)


def limit_flags(code, h, *, snapshot=True):
    """原价可用时用原始昨收参考价判板。其余日期采用同一复权序列近似。"""
    close = np.asarray(h.closes, dtype=float)
    prev = np.r_[np.nan, close[:-1]] if len(close) else close
    cap = _limit_cents(prev)
    sealed = ((np.rint(close * 100) == cap) &
              (np.rint(np.asarray(h.highs) * 100) == cap) & (prev > 0))
    blocked = (np.rint(np.asarray(h.opens) * 100) >= cap) & (prev > 0)
    normal = np.ones(len(close), dtype=bool)
    exact = np.zeros(len(close), dtype=bool)
    raw = _snapshot(code) if snapshot else None
    if raw is not None and len(raw):
        days = np.asarray([int(d.replace("-", "")) for d in h.dates])
        j = np.searchsorted(raw[:, 0], days).clip(max=len(raw) - 1)
        known = raw[j, 0] == days
        # daily_float 列为日期、开高低收、成交股数、昨收、换手、ST、交易状态、复权标志。
        data = raw[j[known]]
        valid = ((data[:, 8] == 0) & (data[:, 9] == 1) & (data[:, 10] == 3)
                 & (data[:, 5] > 0) & (data[:, 6] > 0))
        cap = _limit_cents(data[:, 6])
        normal[known] = valid
        exact[known] = True
        sealed[known] = valid & (np.rint(data[:, 4] * 100) == cap) & (np.rint(data[:, 2] * 100) == cap)
        blocked[known] = ~valid | (np.rint(data[:, 1] * 100) >= cap)
    return Limits(sealed, blocked, normal, exact)


def _continuous(h, calendar):
    """连续性断点前缀和，缺价、零量或缺少市场交易日均中止当前形态。"""
    fields = np.asarray([h.opens, h.highs, h.lows, h.closes, h.volumes], dtype=float)
    bad = ~np.all(np.isfinite(fields) & (fields > 0), axis=0)
    if calendar is not None:
        pos = calendar if isinstance(calendar, dict) else {d: i for i, d in enumerate(calendar)}
        indices = np.asarray([pos.get(d, -2) for d in h.dates])
        bad |= indices < 0
        jumps = np.r_[0, np.cumsum(np.diff(indices) != 1)]
    else:
        jumps = np.zeros(len(h.dates), dtype=int)
    return np.r_[0, np.cumsum(bad)], jumps


def _anchor(h, a):
    s = slice(a - LOOKBACK, a)
    avg = float(np.mean(h.volumes[s]))
    vol = float(h.volumes[a])
    ratio = vol / avg
    record = vol > float(np.max(h.volumes[s]))
    low = float(np.min(h.lows[s]))
    distance = float(h.closes[a - 1]) / low - 1
    return {
        "a_date": h.dates[a], "a_open": float(h.opens[a]), "a_close": float(h.closes[a]),
        "a_high": float(h.highs[a]), "a_low": float(h.lows[a]),
        "a_change": round(100 * (float(h.closes[a]) / h.closes[a - 1] - 1), 4),
        "vol_ratio": round(ratio, 6), "volume_record": record, "low60": low,
        "bottom_pos": round(distance / (LOW_CEILING - 1), 6),
        "target": round(2 * float(h.closes[a]), 6),
    }, ratio, distance


def _features(h, a, b, values, exact):
    mid = slice(a + 1, b)
    return dict(values, b_date=h.dates[b], b_close=float(h.closes[b]),
                b_high=float(h.highs[b]), b_low=float(h.lows[b]),
                interval=b - a - 1, max_high=float(np.max(h.highs[mid])),
                min_low=float(np.min(h.lows[mid])), exact_a=bool(exact[a]),
                exact_b=bool(exact[b]))


def _score(key, values):
    days = values["interval"]
    high = int(values["volume_record"])
    volume = min(values["vol_ratio"] / 5, 1.)
    low = max(0., min(1., 1 - values["bottom_pos"]))
    if key == JIUYANG:
        return round(.8 * days + 10 * high + 5 * volume + 5 * low, 4)
    return round(40 * high + 30 * volume + 20 * low + 10 * min(days / 20, 1.), 4)


def find_signals(key, code, h, calendar=None, *, limits=None):
    """一个形态在同股同日只保留一个信号，峨眉山同日多锚取最近的合格 A。"""
    if key not in VERSIONS:
        raise ValueError(key)
    if not is_main_board_code(code) or len(h.dates) < LOOKBACK + 3:
        return []
    flags = limits if limits is not None else limit_flags(code, h)
    boards = np.flatnonzero(flags.sealed)
    if not len(boards):
        return []
    bad, jumps = _continuous(h, calendar)
    risk = np.r_[0, np.cumsum(~flags.normal)]
    found = {}
    for ordinal, a in enumerate(boards.tolist()):
        if a < LOOKBACK or flags.sealed[a - 1] or not flags.normal[a]:
            continue
        lo = a - LOOKBACK
        if bad[a + 1] != bad[lo] or jumps[a] != jumps[lo]:
            continue
        values, ratio, distance = _anchor(h, a)
        if ratio <= MIN_VOLUME or distance > LOW_CEILING - 1 + EPS:
            continue
        if key == JIUYANG:
            if ordinal + 1 == len(boards):
                continue
            b = int(boards[ordinal + 1])
            if not MIN_GAP <= b - a - 1 <= MAX_GAP:
                continue
            trigger = float(h.closes[b])
        else:
            trigger = round(float(h.highs[a]) * 1.10, 8)
            reached = np.flatnonzero(np.asarray(h.highs[a + 1:]) >= trigger - EPS)
            if not len(reached):
                continue
            b = a + 1 + int(reached[0])
            if b <= a + 1 or np.min(h.lows[a + 1:b + 1]) < h.lows[a] - EPS:
                continue
        if bad[b + 1] != bad[lo] or jumps[b] != jumps[lo] or risk[b + 1] != risk[a]:
            continue
        v = _features(h, a, b, values, flags.exact)
        if key == JIUYANG and (v["min_low"] < v["a_low"] * .96 - EPS
                              or v["max_high"] > v["a_high"] * 1.04 + EPS):
            continue
        v["trigger_price"] = trigger
        found[b] = StrategySignal(code, h.dates[b], b, _score(key, v), v)
    return [found[b] for b in sorted(found)]

