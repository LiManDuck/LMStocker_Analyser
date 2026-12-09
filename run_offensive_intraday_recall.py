#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""进攻型分时策略回测 CLI（基于已下载的 1 分钟数据）。

前置：先跑 download_minute_data.py 下载分钟数据到 cache/minute_1min/。
用法：
  python run_offensive_intraday_recall.py --universe csi300 --limit 100
  python run_offensive_intraday_recall.py --universe a_share --version v1
"""
import os
import sys
import asyncio
import glob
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
from config.stock_universe import get_universe_stocks, UNIVERSE_RANGES
from src.data.minute_fetcher import load_minute_days
from src.analysis.strategies.offensive_intraday.config import OffensiveIntradayConfig
from src.analysis.strategies.offensive_intraday.backtest import _DailyFromMinute
from src.analysis.strategies.offensive_intraday.recall import generate_report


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
    parser = argparse.ArgumentParser(description='进攻型分时策略回测')
    parser.add_argument('--universe', default='csi300', help='股票范围: ' + ','.join(UNIVERSE_RANGES))
    parser.add_argument('--limit', type=int, default=None)
    parser.add_argument('--period', default='1', choices=['1', '5', '15'])
    parser.add_argument('--version', default='v1')
    parser.add_argument('--chart-top', type=int, default=40)
    parser.add_argument('--history-count', type=int, default=40, help='日线取最近N根(供买卖价)')
    args = parser.parse_args()

    cfg = OffensiveIntradayConfig(period=args.period)
    repo_root = os.path.dirname(os.path.abspath(__file__))

    # 1. 收集已下载的分钟数据代码
    cached = [os.path.basename(p)[:-5] for p in glob.glob(os.path.join('cache', 'minute_%smin' % args.period, '*.json'))]
    cached_set = set(cached)
    ranges = [r.strip() for r in args.universe.split(',') if r.strip()]
    recs = get_universe_stocks(ranges, include_bj=False, as_dataframe=False)
    code2name = dict((r['code'], r['name']) for r in recs)
    codes = [c for c in cached if c in code2name]
    if not codes:
        print('错误: 没有已下载分钟数据的股票，请先运行 download_minute_data.py')
        return 1
    if args.limit:
        codes = codes[:args.limit]
    logger.info('参与回测: %d 只(有分钟数据)', len(codes))

    # 2. 加载分钟数据
    minute_map = {}
    for c in codes:
        days = load_minute_days(c, args.period)
        if days:
            minute_map[c] = days
    logger.info('分钟数据: %d 只', len(minute_map))

    # 3. 买卖价用的日线：由分钟数据聚合（自洽，避免日线缓存过期）
    daily_map = {c: _DailyFromMinute(days) for c, days in minute_map.items()}
    logger.info('派生日线: %d 只', len(daily_map))

    # 4. 报告
    tag = '%s__offensive_intraday_%s' % (args.universe.replace(',', '_'), args.version)
    out_dir = os.path.join(repo_root, 'src', 'analysis', 'strategies', 'offensive_intraday', 'recall_answer', tag)
    ranked, stats = generate_report(minute_map, daily_map, code2name, cfg, out_dir,
                                    version=args.version, chart_top=args.chart_top)
    print('\n' + '=' * 90)
    print('offensive_intraday %s  池: %d 只  总信号: %d' % (args.version, len(minute_map), stats.total_signals))
    r = stats.realized
    if r:
        print('胜率 %.0f%%  平均 %+.2f%%  中位 %+.2f%%  平均持有 %.1f日' % (
            r.get('win_rate', 0) * 100, r.get('avg_return_pct', 0),
            r.get('median_return_pct', 0), r.get('avg_holding_days', 0)))
    print('=' * 90)
    print('[OK] 报告: %s/' % out_dir)
    return 0


if __name__ == '__main__':
    sys.exit(main() or 0)
