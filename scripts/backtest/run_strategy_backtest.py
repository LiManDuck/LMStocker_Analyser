#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
策略回测执行脚本（开发任务1 - 回测执行）。

对应任务要求："在上述策略完成后，对上述策略进行回测执行"。
即：对每个策略，枚举历史信号 → 买入 → 持有 forward_days(默认5) 个交易日 → 统计收益/胜率。

**真实结果落盘**：默认把每个策略的逐笔交易明细写到 test/ 目录：
    test/backtest_<策略>_trades.csv   —— 每个信号→买入→卖出→收益的逐笔数据
    test/backtest_<策略>_stats.json   —— 该策略的统计汇总
    test/backtest_summary.json        —— 全策略汇总 + 参数 + 股票池

运行：
    python -m scripts.backtest.run_strategy_backtest                              # 默认 csi300, 输出到 test/
    python -m scripts.backtest.run_strategy_backtest --universe csi300
    python -m scripts.backtest.run_strategy_backtest --strategies tiger_strategy --limit 50
    python -m scripts.backtest.run_strategy_backtest --forward-days 10            # 覆盖回测参数
    python -m scripts.backtest.run_strategy_backtest --output-dir test            # 显式指定输出目录

默认常量定义在 src/analysis/strategies/backtest.py 顶部(可配置)，config/strategy_config.BACKTEST_PARAMS 可覆盖，命令行可覆盖 forward_days / history_count。
"""
import os
import sys
import csv
import json
import argparse
import logging
from datetime import datetime

# 禁用代理（访问国内数据源不需要代理，与 main.py 一致）
os.environ['NO_PROXY'] = '*'
os.environ['no_proxy'] = '*'
for _k in ('HTTP_PROXY', 'HTTPS_PROXY', 'http_proxy', 'https_proxy'):
    os.environ.pop(_k, None)


from config.config import LOG_CONFIG
from config.stock_universe import get_strategy_stocks, UNIVERSE_RANGES
from config.strategy_config import BACKTEST_PARAMS
from src.analysis.strategies import STRATEGY_REGISTRY, StrategyBacktester
from src.analysis.strategies.backtest import BacktestStats, FORWARD_DAYS, HISTORY_COUNT, BENCHMARK, MAX_CONCURRENT, COST_BPS


def setup_logging():
    os.makedirs(os.path.dirname(LOG_CONFIG['file']), exist_ok=True)
    logging.basicConfig(
        level=getattr(logging, LOG_CONFIG['level']),
        format=LOG_CONFIG['format'],
        handlers=[logging.FileHandler(LOG_CONFIG['file'], encoding='utf-8'),
                  logging.StreamHandler(sys.stdout)],
    )


def dump_results(stats_map, universe_records, params, output_dir, benchmark):
    """把每个策略的逐笔交易 + 统计 汇总写到 output_dir。返回 summary dict。"""
    os.makedirs(output_dir, exist_ok=True)
    name_map = {r['code']: r['name'] for r in universe_records}
    type_map = {r['code']: r.get('type', 'stock') for r in universe_records}

    summary = {
        'generated_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'benchmark': benchmark,
        'params': {k: v for k, v in params.items()},
        'universe_count': len(universe_records),
        'strategies': {},
    }

    for sname, stats in stats_map.items():
        # 1) 逐笔交易 CSV（真实数据：每个信号→买入→卖出→收益）
        csv_path = os.path.join(output_dir, f'backtest_{sname}_trades.csv')
        with open(csv_path, 'w', encoding='utf-8-sig', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(['strategy', 'code', 'name', 'type', 'signal_date',
                             'buy_date', 'exit_date', 'signal_index', 'buy_price',
                             'sell_price', 'exit_price', 'forward_return_pct', 'ret_pct',
                             'holding_days', 'score', 'values_json'])
            for t in stats.trades:
                fwd = '' if t.forward_return is None else f'{t.forward_return*100:.4f}'
                sell = '' if t.sell_price is None else f'{t.sell_price:.4f}'
                writer.writerow([
                    t.strategy, t.code, name_map.get(t.code, ''),
                    type_map.get(t.code, 'stock'), t.signal_date,
                    getattr(t, 'buy_date', ''), getattr(t, 'sell_date', ''),
                    t.signal_index,
                    f'{t.buy_price:.4f}', sell, sell, fwd, fwd, t.holding_days,
                    f'{t.score:.4f}', json.dumps(t.values, ensure_ascii=False),
                ])

        # 2) 单策略统计 JSON
        stats_path = os.path.join(output_dir, f'backtest_{sname}_stats.json')
        stats_dict = stats.to_dict()
        stats_dict['trade_count'] = len(stats.trades)
        with open(stats_path, 'w', encoding='utf-8') as f:
            json.dump(stats_dict, f, ensure_ascii=False, indent=2)

        summary['strategies'][sname] = stats_dict
        logging.info(f"  [{sname}] 写入 {csv_path} ({len(stats.trades)} 笔交易)")

    # 3) 全策略汇总 JSON
    summary_path = os.path.join(output_dir, 'backtest_summary.json')
    with open(summary_path, 'w', encoding='utf-8') as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)
    return summary


def build_markdown_report(stats_map, params, benchmark, total_universe) -> str:
    lines = [
        "# 策略回测报告", "",
        f"**执行时间**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}　|　**基准**: {benchmark}　|　**股票池**: {total_universe} 只",
        f"**回测参数**: 持有 {params.get('forward_days')} 个交易日 · 历史深度 {params.get('history_count')} 根 · "
        f"交易成本 单边 {params.get('cost_bps', 5)}bp",
        "", "## 各策略回测统计", "",
        "| 策略 | 信号数 | 有效信号 | 胜率 | 平均收益 | 中位收益 | 最大盈利 | 最大亏损 | 夏普 |",
        "|:--|--:|--:|--:|--:|--:|--:|--:|--:|",
    ]
    for sname, stats in stats_map.items():
        r = stats.to_dict()
        lines.append(
            f"| {sname} | {r.get('total_signals',0)} | {r.get('valid_signals',0)} | "
            f"{r.get('win_rate',0)*100:.1f}% | {r.get('avg_return_pct',0):+.2f}% | "
            f"{r.get('median_return_pct',0):+.2f}% | {r.get('max_return_pct',0):+.2f}% | "
            f"{r.get('min_return_pct',0):+.2f}% | {r.get('sharpe',0):.3f} |"
        )
    lines += ["", "<sub>仅供参考，不构成投资建议</sub>"]
    return "\n".join(lines)


def main():
    setup_logging()
    logger = logging.getLogger(__name__)
    logger.info("=== 策略回测执行脚本启动 ===")

    parser = argparse.ArgumentParser(description='策略回测执行脚本（信号→买入→持有N日→统计→落盘test/）')
    parser.add_argument('--universe', default='main_board',
                        help=f'股票范围(逗号分隔)，可选: {",".join(UNIVERSE_RANGES)}；默认 csi300(本地缓存,无需akshare)')
    parser.add_argument('--strategies', default='',
                        help='策略名(逗号分隔)，默认全部；可选: ' + ','.join(STRATEGY_REGISTRY.keys()))
    parser.add_argument('--limit', type=int, default=None, help='仅取前 N 只做回测（测试用）')
    parser.add_argument('--forward-days', type=int, default=None,
                        help=f'信号后持有的交易日数(默认 {FORWARD_DAYS}，见 backtest.py)')
    parser.add_argument('--history-count', type=int, default=None,
                        help=f'历史日K根数(默认 {HISTORY_COUNT}，见 backtest.py)')
    parser.add_argument('--benchmark', default=BENCHMARK, help='基准指数')
    parser.add_argument('--include-bj', action='store_true', help='a_share 含北交所（默认不含）')
    parser.add_argument('--output-dir', default='test', help='真实结果文件输出目录，默认 test')
    args = parser.parse_args()

    # 1. 股票池（as_dataframe=False 避免 pandas 依赖；csi300 走本地缓存避免 akshare）
    ranges = [r.strip() for r in args.universe.split(',') if r.strip()]
    logger.info(f"股票范围: {ranges}")
    universe_records = get_strategy_stocks(ranges, include_bj=args.include_bj, as_dataframe=False)
    if not universe_records:
        logger.error("股票池为空，退出")
        print("错误: 股票池为空")
        return 1
    if args.limit:
        universe_records = universe_records[:args.limit]
    codes = [r['code'] for r in universe_records]
    logger.info(f"股票池: {len(codes)} 只")

    # 2. 策略
    if args.strategies.strip():
        strategy_names = [s.strip() for s in args.strategies.split(',') if s.strip()]
    else:
        strategy_names = list(STRATEGY_REGISTRY.keys())
    logger.info(f"回测策略: {strategy_names}")

    # 3. 回测参数（命令行覆盖）
    # 默认值取自 backtest.py 顶部常量；BACKTEST_PARAMS(覆盖层) 与命令行依次覆盖
    params = {'forward_days': FORWARD_DAYS, 'history_count': HISTORY_COUNT,
              'benchmark': BENCHMARK, 'max_concurrent': MAX_CONCURRENT, 'cost_bps': COST_BPS}
    params.update(BACKTEST_PARAMS)
    if args.forward_days is not None:
        params['forward_days'] = args.forward_days
    if args.history_count is not None:
        params['history_count'] = args.history_count
    params['benchmark'] = args.benchmark
    logger.info(f"回测参数: {params}")

    # 4. 执行回测（直接用 StrategyBacktester，拿到 trades 明细）
    print(f"\n开始回测：{len(codes)} 只股票 × {len(strategy_names)} 个策略 …")
    bt = StrategyBacktester(params=params)
    stats_map = bt.run(codes, strategy_names)

    if not stats_map:
        logger.error("回测无结果")
        print("错误: 回测无结果（可能历史数据获取失败）")
        return 1

    # 5. 打印汇总
    print("\n" + "=" * 78)
    print(f"{'策略':<22} {'信号数':>6} {'有效':>6} {'胜率':>7} {'均收益':>9} {'中位':>9} {'夏普':>7}")
    print("-" * 78)
    for sname in strategy_names:
        stats = stats_map.get(sname)
        if not stats:
            continue
        r = stats.to_dict()
        print(f"{sname:<22} {r.get('total_signals',0):>6} {r.get('valid_signals',0):>6} "
              f"{r.get('win_rate',0)*100:>6.1f}% {r.get('avg_return_pct',0):>+8.2f}% "
              f"{r.get('median_return_pct',0):>+8.2f}% {r.get('sharpe',0):>7.3f}")
    print("=" * 78)
    print(f"持有期: {params['forward_days']} 个交易日　|　基准: {args.benchmark}")

    # 6. 落盘真实结果到 test/（核心需求）
    summary = dump_results(stats_map, universe_records, params, args.output_dir, args.benchmark)
    print(f"\n[OK] 真实回测结果已写入 {args.output_dir}/ :")
    for sname in strategy_names:
        if sname in stats_map:
            print(f"   - backtest_{sname}_trades.csv  ({len(stats_map[sname].trades)} 笔交易)")
            print(f"   - backtest_{sname}_stats.json")
    print(f"   - backtest_summary.json")

    # 7. 同时写一份 Markdown 报告到 reports/
    os.makedirs('./reports', exist_ok=True)
    date_str = datetime.now().strftime('%Y%m%d_%H%M%S')
    md_path = f"./reports/策略回测_{date_str}.md"
    with open(md_path, 'w', encoding='utf-8') as f:
        f.write(build_markdown_report(stats_map, params, args.benchmark, len(codes)))
    print(f"   Markdown 报告: {md_path}")
    logger.info("=== 策略回测执行完成 ===")
    return 0


if __name__ == '__main__':
    sys.exit(main() or 0)
