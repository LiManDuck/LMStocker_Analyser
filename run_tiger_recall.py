#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
tiger 策略阶段2 回测复盘 CLI（开发任务2 阶段2 子任务4）。

在过去一年深历史上，按指定 TigerConfig 变体枚举所有"二次放量大涨突破"信号，
对每个信号生成 K线图(标注 A/B/买/卖) + 单股MD，并汇总 total_analysis.md。
不同超参 → 不同输出文件夹（src/analysis/strategies/tiger_strategy/recall_answer/<tag>/）。

预设变体（体现"一个策略多个变体"的阶段2 要求）：
  spec        — 阶段2 文档默认参数(pc7/va60/vm2/lb50/rvm1.5/a_open洗盘/突破近60日均价)
  calibrated  — 阶段1 标定的最优放宽参数(pc6/va5/vm1.2/lb20/rvm1.0/depth-3/底部q0.6)
                （第5轮: B+1开盘买入 f2+5.26%/胜率72.7%，达用户 +5%/60% 目标）

运行（conda env stock）：
  python run_tiger_recall.py --preset spec --universe csi300
  python run_tiger_recall.py --preset calibrated --universe csi300
  python run_tiger_recall.py --preset spec --limit 50        # 小样本快速验证
  python run_tiger_recall.py --preset spec --buy-mode b1_close

注：禁止读取生成的图片(CLAUDE.md)；过程不向用户提问，按最合理方案执行(开发任务2 阶段2)。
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

# 禁用代理（访问国内数据源不需要代理，与 main.py 一致）
os.environ['NO_PROXY'] = '*'
os.environ['no_proxy'] = '*'
for _k in ('HTTP_PROXY', 'HTTPS_PROXY', 'http_proxy', 'https_proxy', 'ALL_PROXY', 'all_proxy'):
    os.environ.pop(_k, None)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config.config import LOG_CONFIG
from config.stock_universe import get_strategy_stocks, UNIVERSE_RANGES
from src.data.history_fetcher import DeepHistoryFetcher
from src.analysis.strategies.tiger_strategy.config import TigerConfig, ReturnConfig
from src.analysis.strategies.tiger_strategy.recall import config_tag, generate_recall


# === 配置预设（阶段2：一个策略多个变体）===
PRESETS = {
    'spec': dict(
        first_change_pct=7.0, volume_avg_days=60, volume_mult=2.0,
        max_interval_days=50, retest_volume_mult=1.5,
        breakout_above_avg=True,        # A收盘须>过去60日平均收盘(阶段2默认条件)
        second_change_pct=None,         # B涨幅沿用 A 阈值
        washout_enabled=True, washout_mode='a_open',   # A→B间最低不得破A开盘(阶段2 spec)
        bottom_enabled=False,
    ),
    'calibrated': dict(                 # 阶段1 标定最优(第5轮 B+1开盘 达 +5%/72.7%，csi300)
        first_change_pct=6.0, volume_avg_days=5, volume_mult=1.2,
        max_interval_days=20, retest_volume_mult=1.0,
        breakout_above_avg=False,
        washout_enabled=True, washout_mode='depth', washout_min_drawdown_pct=-3.0,
        bottom_enabled=True, bottom_lookback=60, bottom_quantile=0.6,
    ),
    'tuned': dict(                      # 2026-07-09 全池回测最优(胜率优先)：va40 + 成交额≥3亿
        first_change_pct=6.0, volume_avg_days=40, volume_mult=1.2,
        max_interval_days=20, retest_volume_mult=1.0,
        breakout_above_avg=False,
        washout_enabled=True, washout_mode='depth', washout_min_drawdown_pct=-3.0,
        bottom_enabled=True, bottom_lookback=60, bottom_quantile=0.6,
        min_avg_turnover=3e8, turnover_lookback=20,   # 过滤小盘股(用户定3亿)
    ),
    'tuned60': dict(                    # 全池回测最优(收益优先)：va60 + 成交额≥3亿，f3 +1.29%
        first_change_pct=6.0, volume_avg_days=60, volume_mult=1.2,
        max_interval_days=20, retest_volume_mult=1.0,
        breakout_above_avg=False,
        washout_enabled=True, washout_mode='depth', washout_min_drawdown_pct=-3.0,
        bottom_enabled=True, bottom_lookback=60, bottom_quantile=0.6,
        min_avg_turnover=3e8, turnover_lookback=20,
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
    logger.info("=== tiger 阶段2 回测复盘脚本启动 ===")

    parser = argparse.ArgumentParser(description='tiger 策略阶段2 回测复盘(逐股K线图+MD+汇总)')
    parser.add_argument('--universe', default='main_board',
                        help=f'股票范围(逗号分隔)，可选: {",".join(UNIVERSE_RANGES)}；默认 csi300(本地缓存)')
    parser.add_argument('--preset', default='spec', choices=list(PRESETS.keys()),
                        help='参数预设: spec(阶段2默认) / calibrated(阶段1标定最优)；默认 spec')
    parser.add_argument('--buy-mode', default='b1_open',
                        choices=['b1_open', 'b1_close', 'b_close'],
                        help='买入时机: b1_open(B+1开盘,默认) / b1_close(B+1收盘) / b_close(B收盘,对照)')
    parser.add_argument('--sell-mode', default='open', choices=['open', 'close'],
                        help='卖出价基准: open(卖出日开盘,默认) / close(收盘)')
    parser.add_argument('--forward-days', default='1,2,3',
                        help='持有期列表(逗号分隔)，默认 1,2,3')
    parser.add_argument('--limit', type=int, default=None, help='仅取前 N 只做回测(测试用)')
    parser.add_argument('--history-count', type=int, default=320, help='深历史日K根数，默认 320(约15个月)')
    parser.add_argument('--top', type=int, default=None, help='仅画前 N 个信号的图(按f2降序，默认全部)')
    parser.add_argument('--out-tag', default=None, help='输出文件夹 tag(默认由 config_tag 自动生成)')
    parser.add_argument('--include-bj', action='store_true', help='a_share 含北交所(默认不含)')
    parser.add_argument('--exclude-star', action='store_true',
                        help='排除科创板(688xxx)——对齐阶段2 子任务4 "股票池默认排除 etf/科创板/北交所"')
    args = parser.parse_args()

    # 1. 配置
    cfg = TigerConfig(**PRESETS[args.preset])
    fwds = [int(x) for x in args.forward_days.split(',') if x.strip()]
    ret = ReturnConfig(buy_mode=args.buy_mode, sell_mode=args.sell_mode,
                       forward_days=fwds, cost_bps=5.0)
    tag = args.out_tag or config_tag(cfg, ret)
    repo_root = os.path.dirname(os.path.abspath(__file__))
    out_dir = os.path.join(repo_root, 'src', 'analysis', 'strategies',
                           'tiger_strategy', 'recall_answer', tag)
    logger.info(f"预设={args.preset} tag={tag}")
    logger.info(f"TigerConfig={cfg.to_dict()}")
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

    # 3. 深历史
    print(f"\n拉取深历史：{len(codes)} 只 × {args.history_count} 日 …")
    fetcher = DeepHistoryFetcher(max_concurrent=20, count=args.history_count)
    history_map = asyncio.run(fetcher.fetch_many(codes))
    logger.info(f"深历史: {len(history_map)}/{len(codes)} 只成功")

    # 4. 回测 + 复盘落盘
    print("\n生成回测复盘（逐股K线图+MD + total_analysis.md）…")
    ranked, stats, written = generate_recall(
        history_map, code2name, cfg, ret, out_dir,
        total_days=args.history_count, top_n=args.top, logger=logger)

    # 5. 打印汇总
    print("\n" + "=" * 78)
    print(f"预设: {args.preset}  买入: {ret.buy_mode}  卖出: {ret.sell_mode}  池: {len(codes)} 只")
    print(f"总信号: {stats.total_signals}  有信号交易日: {stats.signal_days}"
          + (f"  频率: 每 {stats.total_days/stats.signal_days:.2f} 天 1 信号" if stats.signal_days else ""))
    print("-" * 78)
    print(f"{'持有期':<10}{'有效':>6}{'胜率':>9}{'均收':>10}{'中位':>10}{'夏普':>8}")
    for fwd in stats.forward_days:
        p = stats.per_forward.get(fwd, {})
        print(f"f{fwd}(持{fwd}日){p.get('valid',0):>8}{p.get('win_rate',0)*100:>8.1f}%"
              f"{p.get('avg_return_pct',0):>+9.2f}%{p.get('median_return_pct',0):>+9.2f}%"
              f"{p.get('sharpe',0):>8.3f}")
    print("=" * 78)
    print(f"\n[OK] 复盘已写入 {out_dir}/")
    print(f"   - total_analysis.md  (汇总：配置+全局统计+逐笔排名)")
    print(f"   - stats.json / trades.csv")
    print(f"   - charts/  ({written} 个信号 × PNG + MD)")
    logger.info("=== tiger 阶段2 回测复盘完成 ===")
    return 0


if __name__ == '__main__':
    sys.exit(main() or 0)
