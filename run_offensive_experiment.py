#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""进攻型分时 v2 实验：阈值 × 前N 扫描，看买入后 1/2 日收益与涨停率。

用法：
  python run_offensive_experiment.py                      # 用已下载的分钟数据
  python run_offensive_experiment.py --price-max 50
"""
import os
import sys
import argparse
import logging

try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass
os.environ['NO_PROXY'] = '*'
os.environ['no_proxy'] = '*'
for _k in ('HTTP_PROXY', 'HTTPS_PROXY', 'http_proxy', 'https_proxy', 'ALL_PROXY', 'all_proxy'):
    os.environ.pop(_k, None)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config.config import LOG_CONFIG
from config.stock_universe import get_strategy_stocks
from src.data.minute_fetcher import load_minute_days
from src.data.history_fetcher import fetch_deep_history_sync
from src.analysis.strategies.offensive_intraday.config import OffensiveIntradayConfig
from src.analysis.strategies.offensive_intraday.experiment import build_records, summarize


def main():
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
    logger = logging.getLogger(__name__)
    ap = argparse.ArgumentParser()
    ap.add_argument('--universe', default='main_board')
    ap.add_argument('--period', default='1')
    ap.add_argument('--price-max', type=float, default=50.0)
    ap.add_argument('--min-pulses', type=int, default=2)
    ap.add_argument('--pulse-min-pct', type=float, default=1.5)
    ap.add_argument('--history-count', type=int, default=800)
    args = ap.parse_args()

    from src.data.observations import database, minute_series
    recs = get_strategy_stocks([args.universe], as_dataframe=False)
    code2name = {r['code']: r['name'] for r in recs}
    daily_map = fetch_deep_history_sync(list(code2name), max_concurrent=20, count=args.history_count)
    base = OffensiveIntradayConfig(price_max=args.price_max, min_pulses=args.min_pulses,
                                   pulse_min_pct=args.pulse_min_pct)
    records = []
    with database() as db:
        for c in daily_map:
            minutes = minute_series(db, c) if args.period == '1' else load_minute_days(c, args.period)
            if minutes:
                records.extend(build_records({c: minutes}, daily_map, base, code2name))
    logger.info('原始信号(含被过滤): %d 条; 窗口涨停被排除 %d, 价超限 %d',
                len(records), sum(1 for r in records if r.excluded_limitup),
                sum(1 for r in records if r.excluded_price))

    print('\n' + '=' * 108)
    print('进攻型分时 v2 实验（脉冲>=%.1f%%且量>MA20*2.5，3日窗口，信号收盘价<%.0f）' % (args.pulse_min_pct, args.price_max))
    print('-' * 108)
    print('%-8s %-6s | %6s | %14s | %14s | %8s | %8s' % (
        '阈值', '前N', '信号', '1日(胜/均/中)', '2日(胜/均/中)', '1日涨停', '2日涨停'))
    print('-' * 108)
    for thr in (0, 20, 30, 40, 50, 60, 70):
        for topn in (0, 10, 20, 5):
            cfg = OffensiveIntradayConfig(price_max=args.price_max, min_pulses=args.min_pulses,
                                          pulse_min_pct=args.pulse_min_pct, score_threshold=thr)
            s = summarize(records, cfg, top_n=topn)
            if s['n_signals'] == 0:
                continue
            r1, r2 = s['ret1'], s['ret2']
            print('%-8g %-6d | %6d | %4.0f%% %+5.2f%% %+5.2f%% | %4.0f%% %+5.2f%% %+5.2f%% | %6.1f%% | %6.1f%%' % (
                thr, topn, s['n_signals'],
                r1['win'], r1['avg'], r1['med'],
                r2['win'], r2['avg'], r2['med'],
                s['limit1_rate'], s['limit2_rate']))
    print('=' * 108)
    return 0


if __name__ == '__main__':
    sys.exit(main() or 0)
