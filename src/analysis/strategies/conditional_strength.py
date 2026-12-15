"""按截至信号日已观测到的市场状态估计条件成功率。"""
from dataclasses import dataclass

import numpy as np

from .base import Strategy, StrategyResult, StrategySignal


@dataclass(frozen=True)
class ConditionalConfig:
    window: int = 120
    regime_sigma: float = .75
    attack_sigma: float = .25
    capture: float = .8
    prior: float = 4.
    min_count: int = 10
    threshold: float = 50.
    floor: float = 35.
    cooldown: int = 10


def rolling_sum(x, width):
    result = np.zeros(len(x))
    total = np.r_[0., np.cumsum(x, dtype=float)]
    result[width - 1:] = total[width:] - total[:-width]
    return result


def returns_and_scale(close, width=40):
    """仅用前 width 个有效日估计波动，缺测不算横盘。"""
    with np.errstate(divide="ignore", invalid="ignore"):
        ret = np.r_[np.nan, close[1:] / close[:-1] - 1]
    valid = np.isfinite(ret)
    clean = np.where(valid, ret, 0.)
    count = rolling_sum(valid, width)
    mean = rolling_sum(clean, width) / np.maximum(count, 1)
    var = rolling_sum(clean ** 2, width) / np.maximum(count, 1) - mean ** 2
    scale = np.where(count >= width * .9, np.maximum(.002, np.sqrt(np.maximum(0., var))), np.nan)
    return ret, np.r_[np.nan, scale[:-1]]


def conditional_signals(code, history, benchmark, cfg):
    if benchmark is None or len(benchmark) != len(history.closes) or len(benchmark) < cfg.window + 41:
        return []
    stock, sigma = returns_and_scale(np.asarray(history.closes, float))
    index, market_sigma = returns_and_scale(np.asarray(benchmark, float))
    limit = cfg.regime_sigma * market_sigma
    valid = np.isfinite(stock + sigma + index + limit) & (np.asarray(history.volumes) > 0)
    regimes = (
        (index <= -limit, stock > index),
        (np.abs(index) < limit, stock > cfg.attack_sigma * sigma),
        (index >= limit, stock >= cfg.capture * index),
    )
    counts, probs = [], []
    for state, success in regimes:
        n = rolling_sum(valid & state, cfg.window)
        hits = rolling_sum(valid & state & success, cfg.window)
        counts.append(n)
        probs.append(100 * (hits + cfg.prior) / (n + 2 * cfg.prior))
    # 调和平均对短板更敏感。分数是历史表现，不能解释为未来上涨概率。
    score = 3 / np.sum(1 / np.array(probs), axis=0)
    qualified = (valid & (np.min(counts, axis=0) >= cfg.min_count)
                 & (np.sum(counts, axis=0) >= .95 * cfg.window)
                 & (np.min(probs, axis=0) >= cfg.floor) & (score >= cfg.threshold))
    qualified[:cfg.window + 40] = False
    result = []
    last = -cfg.cooldown
    for i in np.flatnonzero(qualified):
        if i - last < cfg.cooldown:
            continue
        last = i
        values = {"window": cfg.window}
        for key, p, n in zip(("resist", "attack", "follow"), probs, counts):
            values[key] = round(float(p[i]), 2)
            values[key + "_n"] = int(n[i])
        result.append(StrategySignal(code, history.dates[i], int(i), round(float(score[i]), 4), values))
    return result


class ConditionalStrength(Strategy):
    name = "conditional_strength"
    display_name = "三态条件强度"
    description = "按市场波动分组，估计抗跌、横盘进攻和上涨跟随的后验均值"
    lookback_days = 161

    def __init__(self):
        super().__init__()
        self.config = ConditionalConfig(**self.params)

    def generate_signals(self, code, history, benchmark_closes=None):
        return conditional_signals(code, history, benchmark_closes, self.config)

    def compute(self, code, history, benchmark_closes=None):
        signals = self.generate_signals(code, history, benchmark_closes)
        if not signals or signals[-1].signal_date != history.dates[-1]:
            return None
        s = signals[-1]
        v = s.values
        return StrategyResult(code, s.score, v,
                              f"抗跌 {v['resist']}% · 进攻 {v['attack']}% · 跟涨 {v['follow']}%")

