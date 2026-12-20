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
ORIGINAL_VERSIONS = {JIUYANG: "J1", EMEI: "E1"}
BASE_VERSIONS = {JIUYANG: "J2", EMEI: "E2"}
VERSIONS = {JIUYANG: "J3", EMEI: "E2"}
VERSION_KEYS = {v: k for versions in (VERSIONS, BASE_VERSIONS, ORIGINAL_VERSIONS) for k, v in versions.items()}
EPS = 1e-9

# 每份快照互不共享可变子字典。筛选阈值为 None 时关闭对应条件。
def _parameters(j, new):
    anchor = dict(lookback=60, close_rule="涨停", first_only=True,
                  low_max_pct=20., mean_volume_gt=1.5, record_gt=1. if new else None)
    box = dict(min_days=10 if j or new else 1, max_days=90 if new else 100 if j else None,
               low_slack_pct=4. if j else 0., high_slack_pct=4. if j else None,
               intraday_lt_pct=7. if j and new else None,
               amplitude_min_pct=3. if new and not j else None,
               shadow_min_pct=.8 if new and not j else None,
               upper_min_pct=25. if new and not j else None,
               lower_min_pct=25. if new and not j else None)
    trigger = dict(b_volume_min=1.5 if j and new else None, breakout_pct=None if j else 10.)
    # 评分归一化基准固定。单独调整入选阈值不会隐式改变其他因子的权重。
    strength = dict(minimum=None, volume_scale=5., low_scale_pct=20., b_volume_scale=3.,
                    amplitude_scale_pct=6., shadow_scale_pct=50.)
    if new:
        strength.update(days_weight=70 if j else 20, days_scale=90, record_weight=0,
                        volume_weight=10 if j else 20, low_weight=10, b_volume_weight=10 if j else 0,
                        amplitude_weight=0 if j else 20, shadow_weight=0 if j else 30)
    else:
        strength.update(days_weight=80 if j else 10, days_scale=100 if j else 20,
                        record_weight=10 if j else 40, volume_weight=5 if j else 30,
                        low_weight=5 if j else 20, b_volume_weight=0, amplitude_weight=0, shadow_weight=0)
    return dict(anchor=anchor, box=box, trigger=trigger, strength=strength)


PARAMS = {tag: _parameters(key == JIUYANG, not tag.endswith("1")) for tag, key in VERSION_KEYS.items()}
# J3 仅去掉二板量能的入选限制，评分仍按连续量比计分。
PARAMS["J3"]["trigger"]["b_volume_min"] = None
LABELS = {
    "anchor": "起点 A", "box": "整理区间", "trigger": "触发日 B", "strength": "强度评分",
    "lookback": "A 前回看日数", "close_rule": "A 收盘涨停或严格收涨超过（%）", "first_only": "A 前一日未封板",
    "low_max_pct": "A 前收距区间低点 ≤（%）", "mean_volume_gt": "A 量 / 前期均量 >", "record_gt": "A 量 / 前期最大量 >",
    "min_days": "中间日数 ≥", "max_days": "中间日数 ≤", "low_slack_pct": "A 低点下浮上限（%）",
    "high_slack_pct": "A 高点上浮上限（%）", "intraday_lt_pct": "中间最高涨幅 <（%）",
    "amplitude_min_pct": "中间日均振幅 ≥（%）", "shadow_min_pct": "单边影线长度 ≥ 昨收（%）",
    "upper_min_pct": "长上影日占比 ≥（%）", "lower_min_pct": "长下影日占比 ≥（%）",
    "b_volume_min": "B 量 / A 量 ≥", "breakout_pct": "首次触及 A 高点上方（%）", "minimum": "强度最低分",
    "days_weight": "时间权重", "days_scale": "时间满分日数", "volume_weight": "A 量比权重",
    "record_weight": "天量权重", "volume_scale": "A 量比满分倍数", "low_weight": "低位权重",
    "low_scale_pct": "低位分归零距离（%）", "b_volume_scale": "B/A 量比满分倍数",
    "b_volume_weight": "B/A 量比权重", "amplitude_weight": "振幅权重", "shadow_weight": "双侧影线权重",
    "amplitude_scale_pct": "日均振幅满分（%）", "shadow_scale_pct": "双侧影线满分占比（%）",
}
_COMMON = ("A 为前一日未封板的收盘涨停，A 前收不高于前 60 日最低价的 120%，"
           "A 量严格大于前 60 日均量 1.5 倍")
_NEW = _COMMON + "且严格超过前 60 日最大量。A 与 B 之间有 10–90 个完整交易日。"
_OLD = _COMMON + "，超过前 60 日所有成交量加分。"
NOTE_BY_TAG = {
    "J1": _OLD + "两板之间有 10–100 个完整交易日，期间无涨停，各日低点不低于 A 低点的 96%，高点不高于 A 高点的 104%。",
    "E1": _OLD + "A 后至少隔一日，全程含触发日守住 A 低点，首次盘中到达 A 高点的 110% 发出信号。",
    "J2": _NEW + "两板之间无涨停，每日最高涨幅严格小于 7%，均在 A 低点的 96% 与 A 高点的 104% 之间。B 收盘涨停且成交量至少为 A 的 1.5 倍。",
    "J3": _NEW + "两板之间无涨停，每日最高涨幅严格小于 7%，均在 A 低点的 96% 与 A 高点的 104% 之间。B 收盘涨停，二板量比只计分。",
    "E2": _NEW + "至首次触及 A 高点 110% 时不破 A 低点。中间日均高低振幅至少 3%，上影和下影各自达到昨收 0.8% 的天数分别不低于 25%。",
}
SCORE_BY_TAG = {
    "J1": "0.8 × 中间日数 + 10 × 天量 + 5 × A 量能分 + 5 × 低位分",
    "E1": "40 × 天量 + 30 × A 量能分 + 20 × 低位分 + 10 × min(中间日数 / 20, 1)",
    "J2": "70 × 时间分 + 10 × A 量能分 + 10 × 低位分 + 10 × B/A 量能分",
    "E2": "20 × 时间分 + 20 × A 量能分 + 10 × 低位分 + 20 × 振幅分 + 30 × 双侧影线分",
}
SCORE_BY_TAG["J3"] = SCORE_BY_TAG["J2"]
NOTES = {key: NOTE_BY_TAG[tag] for key, tag in VERSIONS.items()}
SCORES = {key: SCORE_BY_TAG[tag] for key, tag in VERSIONS.items()}
SCORE_NOTE = ("分项均限制在 0 到 1。时间分为中间日数 / 90，A 量能分为 A 量比 / 5，"
              "B/A 量能分为 B 对 A 量比 / 3，低位分为 1 减去 A 前收距低点的涨幅 / 20%。"
              "振幅分为日均振幅 / 6%，双侧影线分为两侧长影日占比较小值 / 50%。")
BASE_SCORE_NOTE = ("天量为 A 量严格超过前 60 日最大量。A 量能分为 A 量比 / 5，最高取 1。"
                   "低位分为 1 减去 A 前收距低点的涨幅 / 20%。")

@dataclass(frozen=True)
class Limits:
    sealed: np.ndarray
    blocked: np.ndarray
    normal: np.ndarray
    exact: np.ndarray
    rates: np.ndarray | None = None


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


def _rates(prev, op, hi, lo, cl):
    # 价格口径统一。收益、最高涨幅、高低振幅、上下影都相对昨天的参考收盘价。
    base = np.where(prev > 0, prev, np.nan)
    return np.array([cl - base, hi - base, hi - lo, hi - np.maximum(op, cl),
                     np.minimum(op, cl) - lo]) / base * 100.


def _history_rates(h):
    cl = np.asarray(h.closes, dtype=float)
    return _rates(np.r_[np.nan, cl[:-1]] if len(cl) else cl, np.asarray(h.opens),
                  np.asarray(h.highs), np.asarray(h.lows), cl)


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
    rates = _history_rates(h)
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
        rates[:, known] = _rates(data[:, 6], data[:, 1], data[:, 2], data[:, 3], data[:, 4])
    return Limits(sealed, blocked, normal, exact, rates)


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


def _anchor(h, a, lookback=60):
    s = slice(a - lookback, a)
    vol = float(h.volumes[a])
    ratio = vol / float(np.mean(h.volumes[s]))
    maximum = float(np.max(h.volumes[s]))
    low = float(np.min(h.lows[s]))
    distance = float(h.closes[a - 1]) / low - 1
    return {
        "a_date": h.dates[a], "a_open": float(h.opens[a]), "a_close": float(h.closes[a]),
        "a_high": float(h.highs[a]), "a_low": float(h.lows[a]),
        "a_change": round(float(100 * (h.closes[a] / h.closes[a - 1] - 1)), 4),
        "vol_ratio": round(ratio, 6), "volume_record": vol > maximum, "low60": low,
        "bottom_pos": round(distance / (1.20 - 1), 6),
        "target": round(2 * float(h.closes[a]), 6),
        "a_volume": vol, "prior_volume_max": maximum, "prior_volume_ratio": round(vol / maximum, 6),
        "low_distance_pct": round(100 * distance, 6),
    }, ratio, distance


def _features(h, a, b, values, exact):
    mid = slice(a + 1, b)
    return dict(values, b_date=h.dates[b], b_close=float(h.closes[b]),
                b_high=float(h.highs[b]), b_low=float(h.lows[b]), b_volume=float(h.volumes[b]),
                b_vol_ratio=round(float(h.volumes[b]) / float(h.volumes[a]), 6),
                interval=b - a - 1, max_high=float(np.max(h.highs[mid])),
                min_low=float(np.min(h.lows[mid])), exact_a=bool(exact[a]),
                exact_b=bool(exact[b]))


def _score(values, weights):
    def item(weight, value, scale):
        return weights[weight] * max(0., min(1., value / weights[scale]))
    low = values["bottom_pos"] * (20 / weights["low_scale_pct"])
    record = weights["record_weight"] * int(values["volume_record"])
    volume = item("volume_weight", values["vol_ratio"], "volume_scale")
    position = weights["low_weight"] * max(0., min(1., 1 - low))
    time = item("days_weight", values["interval"], "days_scale")
    # E1 最后加时间分，保持旧批次十进制四舍五入边界的结果。
    if weights == PARAMS["E1"]["strength"]:
        return round(record + volume + position + time, 4)
    return round(time + record + volume + position
                 + item("b_volume_weight", values["b_vol_ratio"], "b_volume_scale")
                 + item("amplitude_weight", values["amplitude_pct"], "amplitude_scale_pct")
                 + item("shadow_weight", min(values["upper_pct"], values["lower_pct"]), "shadow_scale_pct"), 4)


class Scan:
    """同一标的的多组参数可复用候选和区间测量。缓存不保存筛选决定。"""

    def __init__(self, code, h, calendar=None, limits=None):
        self.code, self.h = code, h
        self.flags = limits if limits is not None else limit_flags(code, h)
        self.boards = np.flatnonzero(self.flags.sealed).tolist()
        self.next_board = dict(zip(self.boards, self.boards[1:]))
        self.bad, self.jumps = _continuous(h, calendar)
        self.risk = np.r_[0, np.cumsum(~self.flags.normal)]
        self.rates = self.flags.rates if self.flags.rates is not None else _history_rates(h)
        self.starts = {"涨停": self.boards}
        self.anchors, self.crossings, self.segments = {}, {}, {}

    def _start_days(self, rule):
        if rule not in self.starts:
            change = self.rates[0]
            mask = np.isfinite(change) if rule is None else change > rule + EPS
            self.starts[rule] = np.flatnonzero(mask & self.flags.normal).tolist()
        return self.starts[rule]

    def _cross(self, a, pct):
        if pct is None:
            raise ValueError("E 型触发涨幅不可省略")
        if (a, pct) not in self.crossings:
            target = round(float(self.h.highs[a]) * (1 + pct / 100), 8)
            reached = np.flatnonzero(np.asarray(self.h.highs[a + 1:]) >= target - EPS)
            self.crossings[a, pct] = (a + 1 + int(reached[0]) if len(reached) else None, target)
        return self.crossings[a, pct]

    def measure(self, a, b, cutoff):
        """中间区间排除 A 与 B；下影与上影分开计数，同一天可同时满足。"""
        token = (a, b, cutoff)
        if token not in self.segments:
            _, high, amplitude, upper, lower = self.rates[:, a + 1:b]
            length = b - a - 1
            up = int(np.count_nonzero(upper >= cutoff - EPS)) if cutoff is not None else 0
            down = int(np.count_nonzero(lower >= cutoff - EPS)) if cutoff is not None else 0
            self.segments[token] = dict(
                upper_days=up, lower_days=down, upper_pct=up * 100 / length,
                lower_pct=down * 100 / length, max_intraday_pct=float(high.max()),
                amplitude_pct=float(amplitude.mean()))
        return self.segments[token]

    def signals(self, key, params):
        if not is_main_board_code(self.code):
            return []
        cfg, box, trigger = params["anchor"], params["box"], params["trigger"]
        lookback = cfg["lookback"]
        if lookback < 1:
            raise ValueError("首板参考期不足")
        j = key == JIUYANG
        h, flags, found = self.h, self.flags, {}
        for a in self._start_days(cfg["close_rule"]):
            if a < lookback or (cfg["first_only"] and flags.sealed[a - 1]):
                continue
            lo = a - lookback
            if self.bad[a + 1] != self.bad[lo] or self.jumps[a] != self.jumps[lo]:
                continue
            if (a, lookback) not in self.anchors:
                self.anchors[a, lookback] = _anchor(h, a, lookback)
            base, ratio, distance = self.anchors[a, lookback]
            if cfg["mean_volume_gt"] is not None and ratio <= cfg["mean_volume_gt"]:
                continue
            if cfg["low_max_pct"] is not None and distance > cfg["low_max_pct"] / 100 + EPS:
                continue
            if cfg["record_gt"] is not None and base["a_volume"] <= base["prior_volume_max"] * cfg["record_gt"]:
                continue
            if j:
                # B 始终是 A 后首个封板，不能跳过一个不合格涨停去寻找更晚的 B。
                b = self.next_board.get(a)
                if b is None:
                    continue
                price = float(h.closes[b])
            else:
                b, price = self._cross(a, trigger["breakout_pct"])
            # 所有形态至少有一个中间交易日，才能评价箱体。
            if b is None or b <= a + 1:
                continue
            days = b - a - 1
            if box["min_days"] is not None and days < box["min_days"]:
                continue
            if box["max_days"] is not None and days > box["max_days"]:
                continue
            if self.bad[b + 1] != self.bad[lo] or self.jumps[b] != self.jumps[lo] or self.risk[b + 1] != self.risk[a]:
                continue
            if trigger["b_volume_min"] is not None and h.volumes[b] < h.volumes[a] * trigger["b_volume_min"]:
                continue
            if box["low_slack_pct"] is not None:
                floor = base["a_low"] * (1 - box["low_slack_pct"] / 100)
                until = b if j else b + 1
                if np.min(h.lows[a + 1:until]) < floor - EPS:
                    continue
            if box["high_slack_pct"] is not None:
                ceiling = base["a_high"] * (1 + box["high_slack_pct"] / 100)
                if np.max(h.highs[a + 1:b]) > ceiling + EPS:
                    continue
            metrics = self.measure(a, b, box["shadow_min_pct"])
            if box["intraday_lt_pct"] is not None and metrics["max_intraday_pct"] >= box["intraday_lt_pct"] - EPS:
                continue
            if box["amplitude_min_pct"] is not None and metrics["amplitude_pct"] < box["amplitude_min_pct"] - EPS:
                continue
            if box["shadow_min_pct"] is not None:
                if box["upper_min_pct"] is not None and metrics["upper_pct"] < box["upper_min_pct"] - EPS:
                    continue
                if box["lower_min_pct"] is not None and metrics["lower_pct"] < box["lower_min_pct"] - EPS:
                    continue
            values = _features(h, a, b, base, flags.exact)
            values.update({k: round(v, 6) for k, v in metrics.items()})
            values.update(trigger_price=price, a_signal_pct=round(float(self.rates[0, a]), 6))
            score = _score(values, params["strength"])
            if params["strength"]["minimum"] is not None and score < params["strength"]["minimum"]:
                continue
            found[b] = StrategySignal(self.code, h.dates[b], b, score, values)
        return [found[b] for b in sorted(found)]


def find_signals(key, code, h, calendar=None, *, limits=None, version=None, params=None):
    """日更与回测共用。指定旧版本可复跑旧形态；显式参数按完整快照执行。"""
    version = version or VERSIONS[key]
    if VERSION_KEYS.get(version) != key:
        raise ValueError(f"{key} 不支持版本 {version}")
    if not is_main_board_code(code) or not h.dates:
        return []
    return Scan(code, h, calendar, limits).signals(key, PARAMS[version] if params is None else params)
