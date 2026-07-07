#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
taiger_strategy —— 二次放量大涨突破。

定义（开发任务1-重做版）：
    在最近1个月内(LOOKBACK_DAYS 个交易日)，识别"二次放量大涨突破"形态：
    1. 第一次放量突破日 A（须在近 BOTTOM_LOOKBACK 日相对低位 = "底部大涨"，过滤顶部冲高）：
         成交量 vol_A ≥ VOLUME_MULT(默认1.2) × 过去 VOLUME_AVG_DAYS(默认5) 日均量
         且当日涨幅 change_A > PRICE_CHANGE_PCT(默认6%)
         且(BOTTOM_ENABLED) close_A ≤ 近 BOTTOM_LOOKBACK(默认60) 日收盘价的下 BOTTOM_QUANTILE(默认0.3) 分位
    2. 回撤阶段（真实洗盘）：A 之后到 B 之前，所有交易日的最低价不低于 A 的最低点（不破 A 低点）；
         且(WASHOUT_ENABLED) A→B 间最低价 ≤ A收盘×(1+WASHOUT_MIN_DRAWDOWN_PCT/100)（默认至少回撤3%），
         排除"A后直接拉升/小幅横盘即B"的假洗盘
    3. 第二次放量突破日 B（信号触发日）：
         成交量 vol_B ≥ VOLUME_MULT(默认1.2) × 过去5日均量
         且当日涨幅 change_B > PRICE_CHANGE_PCT(默认6%)
         且 vol_B ≥ RETEST_VOLUME_MULT(默认1.0) × vol_A   （二次量能不低于首次）
         且收盘 close_B > high_A                            （突破 A 的高点）
         且 B 位于最近 RECENT_DAYS(默认3) 个交易日内        （仅实时选股用；回测不限）

    分值 score = vol_B / vol_A  （二次放量相对首次的倍数，越大越强）

两条入口：
- compute()         实时选股：B 必须落在最近 RECENT_DAYS 内才算当日信号。
- generate_signals() 回测：在整段历史上枚举所有满足 1+2+3(不含recent_days) 的 B 日。
"""
from typing import Optional, List
import numpy as np

from .base import Strategy, StrategyResult, StrategySignal


# === 可配置常量（默认值；可在 config/strategy_config.py 的 STRATEGY_PARAMS['taiger_strategy'] 中同名键覆盖）===
# 注：以下默认值经 tune_taiger.py 在 csi300 池 320 日网格搜索标定。
#     开发任务2 阶段1(2026-07-07)新增"底部前提"后，放宽参数(pc6/vm1.2/rvm1.0/va5/lb20)+底部(q0.6/bl60)
#     +B+1收盘买入 达到 f2均收+2.12%/胜率52.7%/f3+2.75%/每6.4天1信号(78个)，较旧版 f3+0.81% 提升3.4倍。
#     严格参数(pc8+/vm2+)在 csi300 上全军覆没(见 strategy_recall/tiger_strategy/stage1_bottom/)。
#     详见 strategy_recall/tiger_strategy/ 下的 ranking.md / best_params.json / summary.md。
LOOKBACK_DAYS = 20           # 搜索首次放量大涨的回看窗口(≈最近一个月)
VOLUME_AVG_DAYS = 5          # 计算前N个交易日平均成交量(5日更敏感)
VOLUME_MULT = 1.2            # 放量倍数：当日量 ≥ 前N日均量 × 该倍数
PRICE_CHANGE_PCT = 6.0       # 涨幅阈值：当日涨幅 > 该值(%)视为大涨
RETEST_VOLUME_MULT = 1.0     # 二次放量：当日量 ≥ 首次放量日量 × 该倍数
RECENT_DAYS = 3              # 实时扫描时，信号须在最近N个交易日内

# === 底部前提（开发任务2 阶段1：用户spec强调"底部大涨"，但旧版未实现，故新增）===
# 首次放量大涨日 A 须出现在近 BOTTOM_LOOKBACK 日收盘价的相对低位，过滤"顶部冲高"（最易均值回归）。
# BOTTOM_QUANTILE=0.6 表示 A 收盘 ≤ 近 BOTTOM_LOOKBACK 日收盘价的下 60% 分位（即 A 处于近期中低位）。
# 经标定 q0.6 为最优甜点：q0.5 信号过少(57), q0.7 收益回落(f3+2.12%)。
BOTTOM_ENABLED = True        # 是否启用底部前提
BOTTOM_LOOKBACK = 60         # 判断底部所看的回看窗口(交易日)
BOTTOM_QUANTILE = 0.6        # A 收盘须 ≤ 该分位；越小越严格(0.3=下30%更低位但信号过少)

# === 真实洗盘条件（开发任务2 阶段1 第4轮：A→B 间须有实质回撤，过滤"A后直接拉升"假洗盘）===
# 用户spec核心："底部大涨之后洗盘到洗盘结束再次拉升"。旧版只要求"不破A低点"，未要求"洗盘深度"，
# 故"A次日即B"或"A后小幅横盘即B"也算信号——这些并非真正洗盘。本条件要求 A→B 之间最低价
# ≤ A收盘 × (1 + WASHOUT_MIN_DRAWDOWN_PCT/100)（默认-3.0，即至少回撤3%），与"不破A低点"叠加，
# 界定"洗盘要够深(≥3%)但不能破A低点"的真实洗盘区间。
# 经标定（washout_csi300/）：-3.0% 为甜点。B+1收盘买入下：信号78→35(每11.4天，落在用户期望
# 10-20天区间)，f2 +2.12%→+3.63%、胜率52.7%→57.6%、f3 +2.75%→+4.07%。-2%稍宽松(45信号/f2+3.12%)，
# -5%过严(19信号/f2+3.01% 胜率回落)。
WASHOUT_ENABLED = True           # 是否启用真实洗盘条件（第4轮标定后开启）
WASHOUT_MIN_DRAWDOWN_PCT = -3.0  # A→B 间最低价相对A收盘的最大允许值(%)；负值=回撤，越小(越负)越严格


class TaigerStrategy(Strategy):
    name = 'taiger_strategy'
    display_name = 'taiger策略(二次放量大涨突破)'
    description = '底部放量大涨→回撤不破首日低点→二次放量突破首日高点(次日买入)'

    def __init__(self):
        super().__init__()
        # 可配置参数：优先 config 覆盖，否则用本文件顶部常量
        self.lookback_days: int = int(self._p('lookback_days', LOOKBACK_DAYS))
        self.volume_avg_days: int = int(self._p('volume_avg_days', VOLUME_AVG_DAYS))
        self.volume_mult: float = float(self._p('volume_mult', VOLUME_MULT))
        self.price_change_pct: float = float(self._p('price_change_pct', PRICE_CHANGE_PCT))
        self.retest_volume_mult: float = float(self._p('retest_volume_mult', RETEST_VOLUME_MULT))
        self.recent_days: int = int(self._p('recent_days', RECENT_DAYS))
        # 底部前提（阶段1新增）
        self.bottom_enabled: bool = bool(self._p('bottom_enabled', BOTTOM_ENABLED))
        self.bottom_lookback: int = int(self._p('bottom_lookback', BOTTOM_LOOKBACK))
        self.bottom_quantile: float = float(self._p('bottom_quantile', BOTTOM_QUANTILE))
        # 真实洗盘条件（阶段1第4轮新增）
        self.washout_enabled: bool = bool(self._p('washout_enabled', WASHOUT_ENABLED))
        self.washout_min_drawdown_pct: float = float(self._p('washout_min_drawdown_pct', WASHOUT_MIN_DRAWDOWN_PCT))

    # ---------- 公共计算：在给定 history 上找出所有"二次突破日B" ----------
    def _find_signals(self, code: str, history,
                      restrict_recent: bool = False) -> List[StrategySignal]:
        if history is None:
            return []
        closes = history.closes if hasattr(history, 'closes') else history
        volumes = getattr(history, 'volumes', None)
        highs = getattr(history, 'highs', None)
        lows = getattr(history, 'lows', None)
        dates = getattr(history, 'dates', None) or []
        if closes is None or volumes is None or highs is None or lows is None:
            return []
        n = len(closes)
        if n < self.lookback_days:
            return []

        need = self.volume_avg_days + 1
        signals: List[StrategySignal] = []
        # 涨幅 = (close - prev_close) / prev_close * 100（用前一日收盘做基准）
        avg_vol = np.full(n, np.nan)
        chg_pct = np.full(n, np.nan)
        prev_close = np.r_[np.nan, closes[:-1]]
        with np.errstate(divide='ignore', invalid='ignore'):
            chg_pct = (closes - prev_close) / np.where(prev_close == 0, np.nan, prev_close) * 100.0
        for i in range(need, n):
            avg_vol[i] = float(np.mean(volumes[i - self.volume_avg_days:i]))

        # 候选"放量大涨日"：量≥倍数×均量 且 涨幅>阈值
        breakout_idx = [
            i for i in range(need, n)
            if not np.isnan(avg_vol[i]) and avg_vol[i] > 0
            and volumes[i] >= self.volume_mult * avg_vol[i]
            and not np.isnan(chg_pct[i]) and chg_pct[i] > self.price_change_pct
        ]

        # 对每个 B，向前找最近的 A（A < B），满足：
        #   A 也是 breakout 日；A、B 之间所有 lows >= lows[A]；vol_B >= 1.5*vol_A；close_B > high_A
        for b in breakout_idx:
            close_b = closes[b]
            vol_b = volumes[b]
            for a in reversed(breakout_idx):
                if a >= b:
                    continue
                if a < b - 1 and (b - a) > self.lookback_days:
                    # A 太远，超出 lookback 窗口
                    break
                # 底部前提：A 收盘须 ≤ 近 BOTTOM_LOOKBACK 日收盘价的下 BOTTOM_QUANTILE 分位
                # （过滤"顶部冲高"——顶部放量大涨最易均值回归）
                if self.bottom_enabled:
                    if a < self.bottom_lookback:
                        continue  # 历史不足，无法确认底部，跳过该 A
                    win = closes[a - self.bottom_lookback:a]
                    if len(win) and closes[a] > float(np.quantile(win, self.bottom_quantile)):
                        continue
                vol_a = volumes[a]
                if vol_a <= 0:
                    continue
                # 量能：B 量 >= 1.5 × A 量
                if vol_b < self.retest_volume_mult * vol_a:
                    continue
                # 突破：B 收盘 > A 最高
                if close_b <= highs[a]:
                    continue
                # 回撤不破 A 低点：A+1 .. B-1 的所有 lows >= lows[A]
                low_a = lows[a]
                seg_lows = lows[a + 1:b]
                if len(seg_lows) and np.min(seg_lows) < low_a:
                    continue
                # 真实洗盘条件（阶段1第4轮）：A→B 间须有实质回撤
                # 要求最低价 ≤ A收盘×(1+pct/100)（默认至少回撤3%），排除"A后直接拉升/小幅横盘"的假洗盘。
                # 与"不破A低点"叠加：洗盘要够深但不能破A低点。b==a+1(无中间日)直接滤除。
                if self.washout_enabled:
                    threshold = float(closes[a]) * (1.0 + self.washout_min_drawdown_pct / 100.0)
                    if len(seg_lows) == 0 or float(np.min(seg_lows)) > threshold:
                        continue
                # 命中：A→B 形态成立
                score = float(vol_b / vol_a) if vol_a > 0 else 0.0
                sig_date = dates[b] if b < len(dates) else str(b)
                signals.append(StrategySignal(
                    code=code, signal_date=sig_date, signal_index=b,
                    score=score,
                    values={
                        'vol_ratio': score,                 # 二次量/首次量
                        'breakout_a_date': (dates[a] if a < len(dates) else str(a)),
                        'breakout_a_change': float(chg_pct[a]) if not np.isnan(chg_pct[a]) else 0.0,
                        'breakout_b_change': float(chg_pct[b]) if not np.isnan(chg_pct[b]) else 0.0,
                    },
                ))
                break  # 每个 B 只取最近的一个 A，避免重复计信号
        return signals

    # ---------- 实时打分 ----------
    def compute(self, code: str, history,
                benchmark_closes: Optional[np.ndarray] = None) -> Optional[StrategyResult]:
        signals = self._find_signals(code, history, restrict_recent=True)
        if not signals:
            return None
        # 仅保留"最近 recent_days 个交易日内"触发的信号
        closes = history.closes if hasattr(history, 'closes') else history
        n = len(closes)
        recent = [s for s in signals if (n - 1 - s.signal_index) < self.recent_days]
        if not recent:
            return None
        # 取最强的（量比最大）
        best = max(recent, key=lambda s: s.score)
        return StrategyResult(
            code=code,
            score=best.score,
            values=best.values,
            detail=f"taiger: B日{best.signal_date} 量比{best.score:.2f}x"
        )

    # ---------- 回测信号枚举（覆盖基类，直接定位B日，更高效） ----------
    def generate_signals(self, code: str, history,
                         benchmark_closes: Optional[np.ndarray] = None) -> List[StrategySignal]:
        return self._find_signals(code, history, restrict_recent=False)
