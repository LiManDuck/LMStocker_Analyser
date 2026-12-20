#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
策略回测 pipeline（策略无关）。

满足开发任务1-重做版的硬性架构要求：
"上述所有的策略 都需要一个回测计算的相关接口和pipeline，
 即按照上述策略捕捉到之后，进行买入，后五个交易日的收益情况。"

流程：
    每只股票的完整历史
        ↓ 每个策略.generate_signals()  → 枚举所有"信号触发日B"
        ↓ 对每个B，按下一交易日开盘观察，持有 forward_days(默认5) 个交易日后卖出
        ↓ 计算 forward_return = closes[B+1+forward_days]/opens[B+1] - 1
    汇总：
        - 总信号数 / 有效信号数（B+forward_days 不越界）
        - 胜率（forward_return > 0 占比）
        - 平均收益 / 中位收益 / 最大单笔盈亏
        - 夏普近似（mean/std）
    所有常量来自 config/strategy_config.BACKTEST_PARAMS，可配置。
"""
import logging
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any

import numpy as np

import sys
import os
sys.path.append(os.path.join(os.path.dirname(__file__), '..', '..'))
from config.strategy_config import BACKTEST_PARAMS
from src.data.history_fetcher import DeepHistoryFetcher, StockHistory, benchmark_series, align_benchmark
from src.analysis.strategies.base import Strategy, StrategySignal
from src.analysis.strategies.registry import get_strategy, list_strategies, _resolve_benchmark

logger = logging.getLogger(__name__)


# === 可配置常量（默认值；可在 config/strategy_config.py 的 BACKTEST_PARAMS 中同名键覆盖）===
FORWARD_DAYS = 5            # 信号触发后持有的交易日数（后5个交易日收益）
HISTORY_COUNT = 800         # 与主板研究窗口一致
BENCHMARK = 'csi300'        # 基准指数
MAX_CONCURRENT = 20         # 历史获取并发数
COST_BPS = 5.0              # 交易成本(万分之N单边)，买入卖出各扣


@dataclass
class SignalTrade:
    """单笔回测交易：信号→买入→持有N日→卖出。"""
    code: str
    strategy: str
    signal_date: str
    signal_index: int
    buy_price: float
    sell_price: Optional[float]
    forward_return: Optional[float]   # None 表示持有期越界（无法卖出）
    holding_days: int
    score: float
    values: Dict[str, float] = field(default_factory=dict)  # 策略专属明细（如 vol_ratio）
    buy_date: str = ''
    sell_date: str = ''


@dataclass
class BacktestStats:
    """单策略回测统计。"""
    strategy: str
    total_signals: int = 0
    valid_signals: int = 0           # 能完整持有N日的信号
    win_count: int = 0
    loss_count: int = 0
    win_rate: float = 0.0
    avg_return: float = 0.0          # 平均收益（仅有效信号）
    median_return: float = 0.0
    max_return: float = 0.0
    min_return: float = 0.0
    sharpe: float = 0.0              # mean/std 近似
    trades: List[SignalTrade] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            'strategy': self.strategy,
            'total_signals': self.total_signals,
            'valid_signals': self.valid_signals,
            'win_count': self.win_count,
            'loss_count': self.loss_count,
            'win_rate': round(self.win_rate, 4),
            'avg_return_pct': round(self.avg_return * 100, 2),
            'median_return_pct': round(self.median_return * 100, 2),
            'max_return_pct': round(self.max_return * 100, 2),
            'min_return_pct': round(self.min_return * 100, 2),
            'sharpe': round(self.sharpe, 3),
        }


class StrategyBacktester:
    """策略无关的回测器：signal → 买入 → 持有 forward_days → 卖出 → 统计。"""

    def __init__(self, params: Optional[Dict[str, Any]] = None):
        p = dict(BACKTEST_PARAMS)
        if params:
            p.update(params)
        self.forward_days: int = int(p.get('forward_days', FORWARD_DAYS))
        if self.forward_days < 1:
            raise ValueError("持有期必须至少一个交易日")
        self.history_count: int = int(p.get('history_count', HISTORY_COUNT))
        self.benchmark: str = p.get('benchmark', BENCHMARK)
        self.max_concurrent: int = int(p.get('max_concurrent', MAX_CONCURRENT))
        # 可选：交易成本（单边），买入卖出各扣
        self.cost_bps: float = float(p.get('cost_bps', COST_BPS))  # 万分之N单边≈千一往返

    # ---------- 单只股票单策略 ----------
    def _backtest_one(self, strategy: Strategy, code: str,
                      history: StockHistory,
                      benchmark_closes=None) -> List[SignalTrade]:
        from ..research_signals import local_events
        version = getattr(self, "versions", {}).get(strategy.name)
        if version:
            signals = local_events(strategy, version, code, history, benchmark_closes,
                                   calendar=getattr(self, 'calendar', None) or None)
        else:
            signals = strategy.generate_signals(code, history, benchmark_closes=benchmark_closes)
        trades: List[SignalTrade] = []
        if not signals:
            return trades
        closes = history.closes
        n = len(closes)
        for sig in signals:
            b = sig.signal_index
            if b < 0 or b >= n:
                continue
            entry = b + 1
            if entry >= n:
                continue
            buy_price = float(history.opens[entry])
            if entry < 1 or buy_price >= closes[entry-1] * 1.095 or history.volumes[entry] <= 0:
                continue
            if buy_price <= 0:
                continue
            dates = list(getattr(history, 'dates', None) or [])
            buy_date = str(dates[entry])[:10] if entry < len(dates) else sig.signal_date
            sell_idx = entry + self.forward_days
            grid = getattr(self, "calendar", {})
            if grid and (sig.signal_date not in grid or buy_date not in grid or
                         grid[buy_date] - grid[sig.signal_date] != entry - b):
                continue
            if sell_idx >= n:
                # 持有期越界，无法卖出（仍记录，但 forward_return=None）
                trades.append(SignalTrade(
                    code=code, strategy=strategy.name,
                    signal_date=sig.signal_date, signal_index=b,
                    buy_price=buy_price, sell_price=None,
                    forward_return=None, holding_days=n - 1 - entry,
                    score=sig.score, values=dict(sig.values),
                    buy_date=buy_date, sell_date=''))
                continue
            if np.min(history.volumes[entry:sell_idx+1]) <= 0:
                continue
            if grid and grid.get(dates[sell_idx]) != grid[buy_date] + self.forward_days:
                continue
            sell_price = float(closes[sell_idx])
            sell_date = str(dates[sell_idx])[:10] if sell_idx < len(dates) else ''
            # 扣交易成本：买入+卖出各 cost_bps/1e4
            cost = self.cost_bps / 1e4
            gross = sell_price / buy_price - 1.0
            net = gross - 2 * cost
            trades.append(SignalTrade(
                code=code, strategy=strategy.name,
                signal_date=sig.signal_date, signal_index=b,
                buy_price=buy_price, sell_price=sell_price,
                forward_return=net, holding_days=self.forward_days,
                score=sig.score, values=dict(sig.values),
                buy_date=buy_date, sell_date=sell_date))
        return trades

    # ---------- 统计 ----------
    @staticmethod
    def _summarize(strategy_name: str, trades: List[SignalTrade]) -> BacktestStats:
        st = BacktestStats(strategy=strategy_name)
        st.trades = trades
        st.total_signals = len(trades)
        valid = [t for t in trades if t.forward_return is not None]
        st.valid_signals = len(valid)
        if not valid:
            return st
        rets = np.array([t.forward_return for t in valid], dtype=float)
        st.win_count = int(np.sum(rets > 0))
        st.loss_count = int(np.sum(rets <= 0))
        st.win_rate = st.win_count / len(valid) if valid else 0.0
        st.avg_return = float(np.mean(rets))
        st.median_return = float(np.median(rets))
        st.max_return = float(np.max(rets))
        st.min_return = float(np.min(rets))
        std = float(np.std(rets, ddof=1)) if len(rets) > 1 else 0.0
        st.sharpe = (st.avg_return / std) if std > 0 else 0.0
        return st

    # ---------- 主入口 ----------
    def run(self, codes: List[str], strategy_names: List[str],
            history_map: Optional[Dict[str, StockHistory]] = None) -> Dict[str, BacktestStats]:
        """对给定股票池 + 策略列表跑回测。

        Args:
            codes: 股票代码列表
            strategy_names: 策略 name 列表
            history_map: 可选预取的 {code: StockHistory}；为 None 则内部按 history_count 拉取。
        Returns:
            {strategy_name: BacktestStats}
        """
        from ..research_signals import active_versions
        self.versions = active_versions(strategy_names)
        from config.stock_universe import is_main_board_code
        codes = [c for c in codes if is_main_board_code(c)]
        if history_map is not None:
            history_map = {c: history_map[c] for c in codes if c in history_map}
        strategies: List[Strategy] = []
        for sn in strategy_names:
            s = get_strategy(sn)
            if s is None:
                logger.warning(f"未知策略: {sn}，跳过")
                continue
            strategies.append(s)
        if not strategies:
            return {}

        if history_map is None:
            logger.info(f"回测: 拉取 {len(codes)} 只股票深历史(count={self.history_count})…")
            fetcher = DeepHistoryFetcher(max_concurrent=self.max_concurrent,
                                         count=self.history_count)
            history_map = __import__('asyncio').run(fetcher.fetch_many(codes))
        logger.info(f"回测: {len(history_map)}/{len(codes)} 只股票有历史数据")

        # 截面指标注入：火车轨/参考RpsBreakout 需要全市场 RPS；低位企稳需要全市场动量排名
        need_rps = [s for s in strategies if s.name in ('railroad_strategy', 'ref_rps_breakout')]
        if need_rps:
            try:
                from src.analysis.strategies.trailroad_strategy.rps import (
                    compute_rps_matrix, make_rps_lookup)
                for s in need_rps:
                    if s.name == 'railroad_strategy':
                        periods = (s.config.rps_120_days, s.config.rps_250_days)
                    else:
                        periods = tuple(getattr(s, 'rps_periods', (120,)))
                    ad, di, ci, rm = compute_rps_matrix(history_map, periods)
                    s._rps_lookup = make_rps_lookup(ad, di, ci, rm, periods)
                    logger.info(f'回测: 已注入 {s.name} 的 RPS {periods}')
            except Exception as e:
                logger.warning(f'回测: RPS 注入失败: {e}')
        if any(s.name == 'ref_low_stabilize' for s in strategies):
            try:
                from src.analysis.strategies.ref_khunter.strategies import make_momentum_lookup
                lookup = make_momentum_lookup(history_map, window=20, limit=200)
                for s in strategies:
                    if s.name == 'ref_low_stabilize':
                        s._momentum_lookup = lookup
                logger.info('回测: 已注入低位企稳的全市场动量排名')
            except Exception as e:
                logger.warning(f'回测: 动量排名注入失败: {e}')

        # 基准指数收盘价（动量策略做市场基线调整用；取一次复用）
        bench_closes = None
        try:
            bench_sym = _resolve_benchmark(self.benchmark)
            bench_closes = benchmark_series(bench_sym, count=self.history_count)
            logger.info(f"回测基准 {bench_sym}: {'有' if bench_closes is not None else '无'} ({len(bench_closes) if bench_closes is not None else 0} 根)")
        except Exception as e:
            logger.warning(f"获取基准失败(动量将退化为原始动量): {e}")

        self.calendar = {day: i for i,day in enumerate(bench_closes or {})}
        results: Dict[str, BacktestStats] = {}
        for strat in strategies:
            t0 = time.time()
            all_trades: List[SignalTrade] = []
            for code, hist in history_map.items():
                try:
                    all_trades.extend(self._backtest_one(strat, code, hist, benchmark_closes=align_benchmark(hist, bench_closes)))
                except Exception as e:
                    logger.debug(f"回测 {strat.name}@{code} 异常: {e}")
            stats = self._summarize(strat.name, all_trades)
            results[strat.name] = stats
            logger.info(f"  [{strat.name}] 信号{stats.total_signals} 有效{stats.valid_signals} "
                        f"胜率{stats.win_rate*100:.1f}% 均收{stats.avg_return*100:+.2f}% "
                        f"({time.time()-t0:.1f}s)")
        return results


def run_backtest(codes: List[str], strategy_names: List[str],
                 params: Optional[Dict[str, Any]] = None,
                 history_map: Optional[Dict[str, StockHistory]] = None) -> Dict[str, BacktestStats]:
    """便捷函数：跑一次回测。"""
    bt = StrategyBacktester(params=params)
    return bt.run(codes, strategy_names, history_map=history_map)
