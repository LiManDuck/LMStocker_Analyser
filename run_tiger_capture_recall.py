#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""tiger_capture 底部两次涨停 v3 回测 CLI（盘中跌-8%卖出版）。

过去三年深历史上枚举底部两次涨停信号（含防二波 + 量要求），
回测: B+1 开盘买入，当天盘中跌破昨收 x (1-drop_exit_pct/100) 即按该价卖出。
输出报告(带股票清单) + trades.csv + stats.json + 逐股K线图(从第一次涨停到卖出)。

运行:
  python run_tiger_capture_recall.py --universe a_share --history-count 800
  python run_tiger_capture_recall.py --universe csi300
  python run_tiger_capture_recall.py --limit 50   # 小样本快速验证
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
from src.analysis.strategies.tiger_capture.config import TigerCaptureConfig
from src.analysis.strategies.tiger_capture.recall import generate_report_v3
from src.analysis.strategies.tiger_capture.backtest import DEFAULT_HORIZONS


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
    logger.info("=== tiger_capture v3 回测脚本启动 ===")

    parser = argparse.ArgumentParser(description="tiger_capture 底部两次涨停 v3 回测(盘中跌-8%卖出)")
    parser.add_argument("--universe", default='main_board',
                        help="股票范围(逗号分隔)，可选: " + ",".join(UNIVERSE_RANGES) + "；默认 csi300(本地缓存)")
    parser.add_argument("--limit", type=int, default=None, help="仅取前 N 只做回测(测试用)")
    parser.add_argument("--history-count", type=int, default=800, help="深历史日K根数，默认 800(约三年)")
    parser.add_argument("--horizons", default="5,10,20,40,60,120,250",
                        help="未来观察期(交易日,逗号分隔)，默认 5,10,20,40,60,120,250")
    parser.add_argument("--chart-top", type=int, default=None, help="只画前 N 个信号的K线图，默认全部")
    parser.add_argument("--include-bj", action="store_true", help="a_share 含北交所(默认不含)")
    parser.add_argument("--out-tag", default=None, help="输出文件夹 tag(默认自动)")
    args = parser.parse_args()

    cfg = TigerCaptureConfig()
    horizons = [int(x) for x in args.horizons.split(",") if x.strip()]
    repo_root = os.path.dirname(os.path.abspath(__file__))
    univ_prefix = args.universe.replace(",", "_").replace(" ", "")
    tag = args.out_tag or ("%s__tiger_capture_v3" % univ_prefix)
    out_dir = os.path.join(repo_root, "src", "analysis", "strategies", "tiger_capture", "recall_answer", tag)
    logger.info("TigerCaptureConfig=%s", cfg.to_dict())
    logger.info("输出目录=%s", out_dir)

    ranges = [r.strip() for r in args.universe.split(",") if r.strip()]
    logger.info("股票范围: %s", ranges)
    records = get_strategy_stocks(ranges, include_bj=args.include_bj, as_dataframe=False)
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
    logger.info("深历史: %d/%d 只成功", len(history_map), len(codes))

    print("\n生成回测报告(底部两次涨停 v4, 双卖出)...")
    ranked, stats = generate_report_v3(history_map, code2name, cfg, out_dir, args.history_count,
                                       horizons=horizons, chart_top=args.chart_top, version="v4")

    print("\n" + "=" * 90)
    print("tiger_capture v3 底部两次涨停  池: %d 只  总信号: %d" % (len(codes), stats.total_signals))
    print("  剔除一字板: %d" % stats.excluded_yiziban)
    print("-" * 90)
    r = stats.realized
    if r:
        print("盘中跌-8%%卖出: 胜率 %.0f%%  平均 %+.2f%%  中位 %+.2f%%  平均持有 %.1f日" % (
            r.get("win_rate", 0) * 100, r.get("avg_return_pct", 0), r.get("median_return_pct", 0), r.get("avg_holding_days", 0)))
        print("超+20%%: %.0f%%  超+50%%: %.0f%%  翻倍: %.0f%%" % (
            r.get("gt20_pct", 0) * 100, r.get("gt50_pct", 0) * 100, r.get("gt100_pct", 0) * 100))
    print("=" * 90)
    print("\n[OK] 报告已写入 %s/" % out_dir)
    print("   - v3_回测报告.md  (配置+统计+结论+股票清单)")
    print("   - trades.csv / stats.json")
    print("   - .images/  (逐股K线图，已内嵌进 v3_回测报告.md)")
    logger.info("=== tiger_capture v3 回测完成 ===")
    return 0


if __name__ == "__main__":
    sys.exit(main() or 0)

