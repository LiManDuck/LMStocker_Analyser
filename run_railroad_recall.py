#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
量化火车轨（顺向火车轨）策略回测复盘 CLI。

回测用真·横截面 RPS（rps.py 预算全市场矩阵），非单股近似。
历史深度需 ≥ MA250(250) + 回测窗口，默认 520 根(约24个月)以覆盖完整一年回测窗口
（旧默认 320 仅扫描 ~41 日，无法回测一年——已修正）。

运行:
  # 沪深300 快速验证
  conda run -n stock --no-capture-output python run_railroad_recall.py --preset default --universe csi300
  # 全市场(全A+ETF)回测——对齐"无股票池限制"要求，耗时主要在拉取深历史(首次慢,缓存7天)
  conda run -n stock --no-capture-output python run_railroad_recall.py --preset default --universe a_share,etf --history-count 520
  conda run -n stock --no-capture-output python run_railroad_recall.py --preset default --universe csi300 --limit 50
"""

import os
import sys
import asyncio
import argparse
import logging

try:
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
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
from src.analysis.strategies.trailroad_strategy.config import RailroadConfig, ReturnConfig
from src.analysis.strategies.trailroad_strategy.recall import config_tag, generate_recall


PRESETS = {
    'default': dict(
        # 陶博士 SXHCG 2.0 默认参数
        rps_sum_min=185.0,
        max_drawdown_20d=0.25,
        close_to_250d_high_min=0.80,
        signal_dedup_bars=8,
        enable_turnover_filter=False,
    ),
    'strict': dict(
        # 更严格的筛选: 更高RPS + 更小回撤 + 更高距高点
        rps_sum_min=190.0,
        max_drawdown_20d=0.20,
        close_to_250d_high_min=0.85,
        signal_dedup_bars=10,
        enable_turnover_filter=False,
    ),
    'loose': dict(
        # 更宽松的筛选: 放宽RPS+回撤
        rps_sum_min=180.0,
        max_drawdown_20d=0.30,
        close_to_250d_high_min=0.75,
        signal_dedup_bars=8,
        enable_turnover_filter=False,
    ),
    'v3': dict(
        # 3.0版本: 加换手率过滤
        rps_sum_min=185.0,
        max_drawdown_20d=0.25,
        close_to_250d_high_min=0.80,
        signal_dedup_bars=8,
        enable_turnover_filter=True,
        max_turnover_rate=10.0,
    ),
    'rps180': dict(
        # RPS和>180 放宽版
        rps_sum_min=180.0,
        max_drawdown_20d=0.25,
        close_to_250d_high_min=0.80,
        signal_dedup_bars=8,
        enable_turnover_filter=False,
    ),
    'rps190': dict(
        # RPS和>190 严格版
        rps_sum_min=190.0,
        max_drawdown_20d=0.25,
        close_to_250d_high_min=0.80,
        signal_dedup_bars=8,
        enable_turnover_filter=False,
    ),
    'low_dd': dict(
        # 低回撤版: 回撤≤15%
        rps_sum_min=185.0,
        max_drawdown_20d=0.15,
        close_to_250d_high_min=0.80,
        signal_dedup_bars=8,
        enable_turnover_filter=False,
    ),
    'high_near': dict(
        # 接近前高版: 距250日高≥90%
        rps_sum_min=185.0,
        max_drawdown_20d=0.25,
        close_to_250d_high_min=0.90,
        signal_dedup_bars=8,
        enable_turnover_filter=False,
    ),
}


def setup_logging():
    os.makedirs(os.path.dirname(LOG_CONFIG['file']), exist_ok=True)
    logging.basicConfig(
        level=getattr(logging, LOG_CONFIG['level']),
        format=LOG_CONFIG['format'],
        handlers=[logging.FileHandler(LOG_CONFIG['file'], encoding='utf-8'),
                  logging.StreamHandler(sys.stdout)],
    )


def main():
    setup_logging()
    logger = logging.getLogger(__name__)
    logger.info("=== 量化火车轨回测复盘脚本启动 ===")

    parser = argparse.ArgumentParser(description='量化火车轨策略回测复盘')
    parser.add_argument('--universe', default='main_board',
                        help=f'股票范围(逗号分隔)，可选: {",".join(UNIVERSE_RANGES)}；默认 csi300')
    parser.add_argument('--preset', default='default', choices=list(PRESETS.keys()),
                        help='参数预设；默认 default(陶博士2.0)')
    parser.add_argument('--buy-mode', default='b1_open',
                        choices=['b1_open', 'b1_close', 'b_close'],
                        help='买入时机；默认 b1_open(信号次日开盘)')
    parser.add_argument('--sell-mode', default='open', choices=['open', 'close'],
                        help='卖出价基准；默认 open')
    parser.add_argument('--forward-days', default='1,2,3,5,10',
                        help='持有期列表(逗号分隔)；默认 1,2,3,5,10')
    parser.add_argument('--limit', type=int, default=None, help='仅取前 N 只(测试用)')
    parser.add_argument('--history-count', type=int, default=520,
                        help='深历史日K根数；默认 520(约24个月, 覆盖完整一年回测窗口)')
    parser.add_argument('--top', type=int, default=None, help='仅画前 N 个信号的图')
    parser.add_argument('--out-tag', default=None, help='输出文件夹 tag')
    parser.add_argument('--include-bj', action='store_true', help='a_share 含北交所')
    parser.add_argument('--exclude-star', action='store_true',
                        help='排除科创板(688xxx)')
    args = parser.parse_args()

    # 1. 配置
    cfg = RailroadConfig(**PRESETS[args.preset])
    fwds = [int(x) for x in args.forward_days.split(',') if x.strip()]
    ret = ReturnConfig(buy_mode=args.buy_mode, sell_mode=args.sell_mode,
                       forward_days=fwds, cost_bps=5.0)
    # tag 含股票池前缀，避免 csi300 与全市场结果互相覆盖
    univ_prefix = args.universe.replace(',', '_').replace(' ', '')
    tag = args.out_tag or f"{univ_prefix}__" + config_tag(cfg, ret)
    repo_root = os.path.dirname(os.path.abspath(__file__))
    out_dir = os.path.join(repo_root, 'src', 'analysis', 'strategies',
                           'trailroad_strategy', 'recall_answer', tag)
    logger.info(f"预设={args.preset} tag={tag}")
    logger.info(f"RailroadConfig={cfg.to_dict()}")
    logger.info(f"ReturnConfig={ret.to_dict()}")
    logger.info(f"输出目录={out_dir}")

    # 2. 股票池
    ranges = [r.strip() for r in args.universe.split(',') if r.strip()]
    logger.info(f"股票范围: {ranges}")
    records = get_strategy_stocks(ranges, include_bj=args.include_bj, as_dataframe=False)
    if not records:
        logger.error("股票池为空，退出")
        print("错误: 股票池为空")
        return 1
    if args.limit:
        records = records[:args.limit]
    if args.exclude_star:
        before = len(records)
        records = [r for r in records if not str(r['code']).startswith('688')]
        logger.info(f"排除科创板(688xxx): {before} → {len(records)} 只")
    codes = [r['code'] for r in records]
    code2name = {r['code']: r['name'] for r in records}
    logger.info(f"股票池: {len(codes)} 只")

    # 3. 深历史（需要~270日 + buffer）
    need_count = max(args.history_count, cfg.min_history_days + 30)
    print(f"\n拉取深历史：{len(codes)} 只 × {need_count} 日 …")
    fetcher = DeepHistoryFetcher(max_concurrent=20, count=need_count)
    history_map = asyncio.run(fetcher.fetch_many(codes))
    logger.info(f"深历史: {len(history_map)}/{len(codes)} 只成功")

    # 4. 回测 + 复盘落盘
    print("\n生成回测复盘（逐股K线图+MD + total_analysis.md）…")
    ranked, stats, written = generate_recall(
        history_map, code2name, cfg, ret, out_dir,
        total_days=need_count, top_n=args.top, logger=logger)

    # 5. 打印汇总
    print("\n" + "=" * 90)
    print(f"预设: {args.preset}  买入: {ret.buy_mode}  卖出: {ret.sell_mode}  池: {len(codes)} 只")
    print(f"总信号: {stats.total_signals}  有信号交易日: {stats.signal_days}"
          + (f"  频率: 每 {stats.total_days/stats.signal_days:.2f} 天 1 信号" if stats.signal_days else ""))
    print("-" * 90)
    print(f"{'持有期':<12}{'有效':>6}{'胜率':>9}{'均收':>10}{'中位':>10}{'最大盈':>10}{'最大亏':>10}{'夏普':>8}")
    for fwd in stats.forward_days:
        p = stats.per_forward.get(fwd, {})
        print(f"f{fwd}(持{fwd}日)  {p.get('valid',0):>6}{p.get('win_rate',0)*100:>8.1f}%"
              f"{p.get('avg_return_pct',0):>+9.2f}%{p.get('median_return_pct',0):>+9.2f}%"
              f"{p.get('max_return_pct',0):>+9.2f}%{p.get('min_return_pct',0):>+9.2f}%"
              f"{p.get('sharpe',0):>8.3f}")
    print("=" * 90)
    print(f"\n[OK] 复盘已写入 {out_dir}/")
    print(f"   - total_analysis.md  (汇总：配置+全局统计+逐笔排名)")
    print(f"   - stats.json / trades.csv")
    print(f"   - charts/  ({written} 个信号 × PNG + MD)")
    logger.info("=== 量化火车轨回测复盘完成 ===")
    return 0


if __name__ == '__main__':
    sys.exit(main() or 0)
