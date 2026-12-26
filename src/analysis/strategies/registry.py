#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
策略注册表 + 动量扫描运行器 + 回测入口。

提供"与策略无关"的编排：
    - STRATEGY_REGISTRY: 已注册策略实例
    - list_strategies() / get_strategy(name)
    - run_momentum_scan(): 取深历史 → 各策略算分 → 合并 → 排名 → TopN
    - run_backtest():      取深历史 → 各策略 generate_signals() → 买入持有N日 → 统计

run_momentum_scan / run_backtest 接受任意策略子集，满足"可选多个策略"的要求。
所有策略都暴露 compute()（实时打分）与 generate_signals()（回测枚举），见 base.Strategy。
"""
import logging
from datetime import datetime
from typing import List, Dict, Optional

from config.stock_universe import is_main_board_code
from .base import Strategy
from .momentum_12_1 import Momentum12_1
from .momentum_12_1_weekly import Momentum12_1Weekly
from .fifty_two_week_high import FiftyTwoWeekHigh
from .bottom_surge import BottomSurge
from .volume_rally import VolumeRally
from .index_rebound import IndexRebound
from .offensive_intraday.strategy import OffensiveIntraday
from .conditional_strength import ConditionalStrength
from .tiger_strategy import TigerStrategy
from .tiger_capture import TigerCaptureStrategy
from .market_regime_strategy import MarketRegimeStrategy
from .weak_to_strong import WeakToStrongStrategy
from .trailroad_strategy import RailroadStrategy
from .bottom_volume_board import BottomVolumeBoardStrategy
from .ref_sequoia import REF_SEQUOIA_STRATEGIES
from .ref_khunter import REF_KHUNTER_STRATEGIES

logger = logging.getLogger(__name__)

# === 策略注册表 ===
STRATEGY_REGISTRY: Dict[str, Strategy] = {
    s.name: s for s in [
        Momentum12_1(),
        Momentum12_1Weekly(),
        FiftyTwoWeekHigh(),
        TigerCaptureStrategy(),
        TigerStrategy(),
        ConditionalStrength(),
        OffensiveIntraday(),
        IndexRebound(),
        BottomSurge(),
        VolumeRally(),
        RailroadStrategy(),
        MarketRegimeStrategy(),
        WeakToStrongStrategy(),
        BottomVolumeBoardStrategy(),
    ] + [cls() for cls in REF_SEQUOIA_STRATEGIES] + [cls() for cls in REF_KHUNTER_STRATEGIES]
}

# 基准指数映射（开发任务2："需要对大盘做一个基线"）
BENCHMARK_MAP = {
    'csi300': 'sh000300',
    'sse': 'sh000001',      # 上证综指
    'szse': 'sz399001',     # 深证成指
    'cyb': 'sz399006',      # 创业板指
    'star50': 'sh000688',   # 科创50
}


def list_strategies() -> List[Dict[str, str]]:
    """列出所有已注册策略。"""
    return [{'name': s.name, 'display_name': s.display_name,
             'description': s.description, 'lookback_days': s.lookback_days}
            for s in STRATEGY_REGISTRY.values()]


def get_strategy(name: str) -> Optional[Strategy]:
    """按名称取策略实例。"""
    return STRATEGY_REGISTRY.get(name)


def _resolve_benchmark(benchmark: str) -> str:
    if benchmark in BENCHMARK_MAP:
        return BENCHMARK_MAP[benchmark]
    if str(benchmark).startswith(('sh', 'sz', 'bj')):
        return str(benchmark)
    return 'sh000300'


def _normalize_universe(universe) -> List[Dict]:
    """统一 universe 为 list[dict]（支持 DataFrame / list[dict]）。"""
    if universe is None:
        return []
    if hasattr(universe, 'iterrows'):  # DataFrame
        return [{'code': str(r.get('code', '')).zfill(6),
                 'name': str(r.get('name', '')),
                 'market': r.get('market', ''),
                 'type': r.get('type', 'stock')}
                for _, r in universe.iterrows()]
    records = []
    for item in universe:
        records.append({
            'code': str(item.get('code', '')).zfill(6),
            'name': str(item.get('name', '')),
            'market': item.get('market', ''),
            'type': item.get('type', 'stock'),
        })
    return records


def run_momentum_scan(
    universe,
    strategy_names: Optional[List[str]] = None,
    benchmark: str = 'csi300',
    top_n: int = 100,
    max_concurrent: int = 20,
    limit: Optional[int] = None,
    history_map: Optional[Dict] = None,
) -> Dict:
    """
    运行多策略动量扫描（实时选股）。

    Args:
        universe: 股票池，DataFrame[code,name,market,type] 或 list[dict]
        strategy_names: 使用的策略名列表；None = 全部已注册策略
        benchmark: 基准（'csi300' 或带前缀符号如 'sh000300'）
        top_n: 返回前 N 只
        max_concurrent: 深历史获取并发数
        limit: 仅取前 limit 只做历史获取（测试用，None=全量）
        history_map: 可选预取的 {code: StockHistory}，避免与回测重复拉取

    Returns:
        {
          scan_date, benchmark, strategies, strategy_display,
          total_universe, total_with_history,
          top_stocks: [...], per_strategy_top: {...}
        }
    """
    from src.data.history_fetcher import (
        fetch_deep_history_sync, benchmark_series, align_benchmark
    )

    records = [r for r in _normalize_universe(universe) if is_main_board_code(r['code']) and r['type'] == 'stock']
    if not records:
        logger.warning("股票池为空")
        return {'top_stocks': [], 'per_strategy_top': {}, 'strategies': []}

    if limit:
        records = records[:limit]

    if strategy_names is None:
        strategy_names = list(STRATEGY_REGISTRY.keys())
    strategies = []
    for n in strategy_names:
        s = get_strategy(n)
        if s is None:
            logger.warning(f"未知策略: {n}，跳过")
            continue
        strategies.append(s)
    if not strategies:
        logger.error("没有可用策略")
        return {'top_stocks': [], 'per_strategy_top': {}, 'strategies': []}

    codes = [r['code'] for r in records]
    name_map = {r['code']: r['name'] for r in records}
    type_map = {r['code']: r['type'] for r in records}
    strategy_names = [s.name for s in strategies]

    logger.info(f"动量扫描: {len(codes)} 只股票, 策略={strategy_names}, 基准={benchmark}")

    # 1. 取深历史 + 基准（history_map 为 StockHistory 字典）
    if history_map is None:
        history_map = fetch_deep_history_sync(codes, count=800, max_concurrent=max_concurrent)
    else:
        history_map = {c: history_map[c] for c in codes if c in history_map}
    bench_sym = _resolve_benchmark(benchmark)
    bench_closes = benchmark_series(bench_sym)
    logger.info(f"深历史: {len(history_map)}/{len(codes)} 只; 基准 {bench_sym}: "
                f"{'有' if bench_closes else '无'}")

    # 1b. 火车轨策略需全市场横截面 RPS：预算矩阵并注入策略实例
    railroad = next((s for s in strategies if s.name == 'railroad_strategy'), None)
    if railroad is not None:
        from src.analysis.strategies.trailroad_strategy.rps import (
            compute_rps_matrix, make_rps_lookup)
        periods = (railroad.config.rps_120_days, railroad.config.rps_250_days)
        logger.info(f"火车轨: 预算横截面RPS矩阵({len(history_map)} 股 × periods={periods}) ...")
        _ad, _di, _ci, _rm = compute_rps_matrix(history_map, periods)
        railroad._rps_lookup = make_rps_lookup(_ad, _di, _ci, _rm, periods)
        logger.info(f"火车轨: RPS矩阵就绪({len(_ci)} 股 × {len(_ad)} 全局交易日)")

    # 1c. 参考策略 RPS 注入（Sequoia-X RpsBreakout 用 RPS120）
    ref_rps = next((s for s in strategies if s.name == 'ref_rps_breakout'), None)
    if ref_rps is not None:
        from src.analysis.strategies.trailroad_strategy.rps import (
            compute_rps_matrix as _crps, make_rps_lookup as _mkl)
        periods = tuple(getattr(ref_rps, 'rps_periods', (120,)))
        _ad, _di, _ci, _rm = _crps(history_map, periods)
        ref_rps._rps_lookup = _mkl(_ad, _di, _ci, _rm, periods)
        logger.info(f"参考RPS: {periods} 就绪")

    # 1d. 参考策略低位企稳需要「全市场动量倒数前200」
    lowst = next((s for s in strategies if s.name == 'ref_low_stabilize'), None)
    if lowst is not None:
        from src.analysis.strategies.ref_khunter.strategies import make_momentum_lookup
        lowst._momentum_lookup = make_momentum_lookup(history_map, window=20, limit=200)
        logger.info('低位企稳: 全市场动量排名查找器就绪')

    # 2. 各策略算分（传入 StockHistory）
    from ..research_signals import active_versions, describe, local_events
    from .base import StrategyResult
    versions = active_versions(strategy_names)
    latest = max((h.dates[-1] for h in history_map.values() if h.dates), default=None)
    per_strategy: Dict[str, Dict] = {s.name: {} for s in strategies}
    for code, hist in history_map.items():
        if not hist.dates or hist.dates[-1] != latest:
            continue
        aligned = align_benchmark(hist, bench_closes)
        for s in strategies:
            if s.name in versions:
                version = versions[s.name]
                matches = local_events(s, version, code, hist, aligned, recent=True,
                                       calendar=list(bench_closes) if bench_closes and version.style == 'tiger' else None)
                if not matches or matches[-1].signal_date != latest:
                    continue
                m = matches[-1]
                res = StrategyResult(code, m.score, dict(m.values, version=version.tag), describe(s.name, m.values))
            else:
                res = s.compute(code, hist, aligned)
            if res is not None:
                per_strategy[s.name][code] = res

    # 3. 各策略排名
    per_strategy_ranked: Dict[str, List] = {}
    code_strategy_rank: Dict[str, Dict[str, int]] = {}
    for sname, res_map in per_strategy.items():
        ranked = sorted(res_map.values(), key=lambda r: (-r.score, r.code))
        per_strategy_ranked[sname] = ranked
        for i, r in enumerate(ranked):
            code_strategy_rank.setdefault(r.code, {})[sname] = i + 1

    # 4. 复合排名 = 各策略排名均值（越小越强）
    composite = []
    for code, ranks in code_strategy_rank.items():
        if not ranks:
            continue
        avg_rank = sum(ranks.values()) / len(ranks)
        hist = history_map.get(code)
        price = float(hist.closes[-1]) if hist is not None and len(hist.closes) else 0.0
        strat_results = {}
        for sname in strategy_names:
            r = per_strategy[sname].get(code)
            if r:
                strat_results[sname] = {
                    'score': r.score,
                    'values': r.values,
                    'detail': r.detail,
                    'rank': ranks.get(sname),
                }
        composite.append({
            'code': code,
            'name': name_map.get(code, ''),
            'price': price,
            'type': type_map.get(code, 'stock'),
            'composite_avg_rank': avg_rank,
            'n_strategies': len(ranks),
            'strategies': strat_results,
        })

    composite.sort(key=lambda x: x['composite_avg_rank'])
    for i, item in enumerate(composite):
        item['composite_rank'] = i + 1
    top_stocks = composite[:top_n]

    # 5. 各策略 TopN
    per_strategy_top: Dict[str, List] = {}
    for sname, ranked in per_strategy_ranked.items():
        per_strategy_top[sname] = [{
            'rank': i + 1,
            'code': r.code,
            'name': name_map.get(r.code, ''),
            'type': type_map.get(r.code, 'stock'),
            'price': float(history_map[r.code].closes[-1]) if r.code in history_map else 0.0,
            'score': r.score,
            'values': r.values,
        } for i, r in enumerate(ranked[:top_n])]

    logger.info(f"动量扫描完成: 复合排名 Top{len(top_stocks)}, 各策略均产出 Top 列表")

    return {
        'data_date': latest,
        'scan_date': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'benchmark': benchmark,
        'benchmark_symbol': bench_sym,
        'strategies': strategy_names,
        'strategy_display': {s.name: s.display_name for s in strategies},
        'total_universe': len(records),
        'total_with_history': len(history_map),
        'top_stocks': top_stocks,
        'per_strategy_top': per_strategy_top,
    }


def run_backtest(universe, strategy_names: Optional[List[str]] = None,
                 benchmark: str = 'csi300', max_concurrent: int = 20,
                 limit: Optional[int] = None, params: Optional[Dict] = None) -> Dict:
    """便捷回测入口（见 backtest.StrategyBacktester）。

    返回 {strategy_name: BacktestStats.to_dict()} + 元信息。
    """
    from .backtest import StrategyBacktester

    records = [r for r in _normalize_universe(universe) if is_main_board_code(r['code']) and r['type'] == 'stock']
    if limit:
        records = records[:limit]
    codes = [r['code'] for r in records]
    if strategy_names is None:
        strategy_names = list(STRATEGY_REGISTRY.keys())

    bt = StrategyBacktester(params=params)
    stats = bt.run(codes, strategy_names)
    return {
        'scan_date': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'benchmark': benchmark,
        'total_universe': len(records),
        'strategies': strategy_names,
        'results': {name: st.to_dict() for name, st in stats.items()},
    }
