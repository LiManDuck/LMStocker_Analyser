#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""market_regime 大盘阶段分析策略回测 CLI。

近三年深历史上枚举"首次进入强势区"信号，回测：B+1 开盘买入，
盘中跌-8% 卖出 + 最大持有期。输出回测报告(股票清单 + 逐笔K线图内嵌)。

运行：
  python run_market_regime_recall.py --universe csi300
  python run_market_regime_recall.py --universe a_share --history-count 800 --chart-top 50
"""
import os
import sys
import asyncio
import argparse
import logging

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

os.environ['NO_PROXY'] = '*'
os.environ['no_proxy'] = '*'
for _k in ('HTTP_PROXY', 'HTTPS_PROXY', 'http_proxy', 'https_proxy', 'ALL_PROXY', 'all_proxy'):
    os.environ.pop(_k, None)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config.config import LOG_CONFIG
from config.stock_universe import get_strategy_stocks, UNIVERSE_RANGES
from src.data.history_fetcher import DeepHistoryFetcher
from src.analysis.strategies.market_regime_strategy.config import MarketRegimeConfig
from src.analysis.strategies.market_regime_strategy.recall import generate_report
from src.analysis.strategies.market_regime_strategy.backtest import DEFAULT_HORIZONS


def setup_logging():
    os.makedirs(os.path.dirname(LOG_CONFIG["file"]), exist_ok=True)
    logging.basicConfig(
        level=getattr(logging, LOG_CONFIG["level"]),
        format=LOG_CONFIG["format"],
        handlers=[logging.FileHandler(LOG_CONFIG["file"], encoding="utf-8"),
                  logging.StreamHandler(sys.stdout)],
    )


def main():
    setup_logging()
    logger = logging.getLogger(__name__)
    logger.info("=== market_regime 回测脚本启动 ===")

    parser = argparse.ArgumentParser(description="market_regime 大盘阶段分析策略回测")
    parser.add_argument("--universe", default='main_board',
                        help="股票范围(逗号分隔)，可选: " + ",".join(UNIVERSE_RANGES) + "；默认 csi300")
    parser.add_argument("--limit", type=int, default=None, help="仅取前 N 只做回测(测试用)")
    parser.add_argument("--history-count", type=int, default=800, help="深历史日K根数，默认 800(约三年)")
    parser.add_argument("--benchmark", default="csi300", help="基准指数，默认 csi300")
    parser.add_argument("--threshold", type=float, default=None, help="覆盖 signal_threshold")
    parser.add_argument("--dedup-days", type=int, default=None, help="覆盖 dedup_days")
    parser.add_argument("--exit-mode", default=None, choices=["stop", "fixed_hold"], help="卖出模式: stop / fixed_hold")
    parser.add_argument("--max-hold-days", type=int, default=None, help="覆盖 max_hold_days")
    parser.add_argument("--chart-top", type=int, default=50, help="画前 N 个信号的K线图，默认 50")
    parser.add_argument("--version", default="v1", help="报告版本标签，默认 v1")
    parser.add_argument("--out-tag", default=None, help="输出文件夹 tag(默认自动)")
    args = parser.parse_args()

    cfg = MarketRegimeConfig()
    if args.threshold is not None:
        cfg.signal_threshold = args.threshold
    if args.dedup_days is not None:
        cfg.dedup_days = args.dedup_days
    if args.exit_mode is not None:
        cfg.exit_mode = args.exit_mode
    if args.max_hold_days is not None:
        cfg.max_hold_days = args.max_hold_days
    benchmarks = {"csi300": "sh000300", "sse": "sh000001", "szse": "sz399001", "cyb": "sz399006", "star50": "sh000688"}
    bench_sym = benchmarks.get(args.benchmark, "sh000300")

    repo_root = os.path.dirname(os.path.abspath(__file__))
    univ_prefix = args.universe.replace(",", "_").replace(" ", "")
    tag = args.out_tag or ("%s__market_regime_%s" % (univ_prefix, args.version))
    out_dir = os.path.join(repo_root, "src", "analysis", "strategies", "market_regime_strategy", "recall_answer", tag)
    logger.info("MarketRegimeConfig=%s", cfg.to_dict())
    logger.info("输出目录=%s", out_dir)

    ranges = [r.strip() for r in args.universe.split(",") if r.strip()]
    records = get_strategy_stocks(ranges, include_bj=False, as_dataframe=False)
    if not records:
        logger.error("股票池为空，退出")
        print("错误: 股票池为空")
        return 1
    if args.limit:
        records = records[:args.limit]
    codes = [r["code"] for r in records]
    code2name = dict((r["code"], r["name"]) for r in records)
    logger.info("股票池: %d 只", len(codes))

    print("\n拉取深历史：%d 只 x %d 日 ..." % (len(codes), args.history_count))
    fetcher = DeepHistoryFetcher(max_concurrent=20, count=args.history_count)
    history_map = asyncio.run(fetcher.fetch_many(codes))
    from src.data.history_fetcher import benchmark_series
    bench = benchmark_series(bench_sym, args.history_count) or None
    logger.info("深历史: %d/%d 只成功; 基准 %s: %s", len(history_map), len(codes), bench_sym, "有" if bench is not None else "无")

    print("\n生成回测报告(market_regime %s)..." % args.version)
    ranked, stats = generate_report(history_map, code2name, cfg, out_dir, args.history_count,
                                    bench=bench, bench_label=args.benchmark, chart_top=args.chart_top, version=args.version)

    print("\n" + "=" * 90)
    print("market_regime %s  池: %d 只  总信号: %d" % (args.version, len(codes), stats.total_signals))
    print("-" * 90)
    r = stats.realized
    if r:
        if getattr(cfg, "exit_mode", "stop") == "fixed_hold":
            print("固定持有%d日: 胜率 %.0f%%  平均 %+.2f%%  中位 %+.2f%%  信号 %d" % (
                cfg.max_hold_days, r.get("win_rate", 0) * 100, r.get("avg_return_pct", 0), r.get("median_return_pct", 0), stats.entered))
        else:
            print("盘中跌-%.1f%%卖出: 胜率 %.0f%%  平均 %+.2f%%  中位 %+.2f%%  平均持有 %.1f日" % (
                cfg.drop_exit_pct, r.get("win_rate", 0) * 100, r.get("avg_return_pct", 0), r.get("median_return_pct", 0), r.get("avg_holding_days", 0)))
    print("=" * 90)
    print("\n[OK] 报告已写入 %s/" % out_dir)
    print("   - %s_回测报告.md  (配置+统计+结论+股票清单+K线图)" % args.version)
    print("   - trades.csv / stats.json")
    print("   - .images/  (逐股K线图，已内嵌)")
    logger.info("=== market_regime 回测完成 ===")
    return 0


if __name__ == "__main__":
    sys.exit(main() or 0)
