#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""1分钟级别行情数据批量下载脚本（进攻型分时策略用）。

用法：
  python download_minute_data.py --universe csi300 --period 1 --sleep 3
  python download_minute_data.py --codes 000001,000002 --limit 10
  python download_minute_data.py --universe a_share --limit 300 --sleep 3

注意：东财 1 分钟数据仅最近约 5 个交易日；有 IP 限流，sleep 建议 >= 2.5s，遇限流自动长休眠。
"""
import os
import sys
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
from src.data.minute_fetcher import download_codes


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
    parser = argparse.ArgumentParser(description='1分钟行情批量下载')
    parser.add_argument('--universe', default='csi300',
                        help='股票范围: ' + ','.join(UNIVERSE_RANGES))
    parser.add_argument('--codes', default=None, help='直接指定代码(逗号分隔)，优先于 universe')
    parser.add_argument('--limit', type=int, default=None, help='仅取前 N 只')
    parser.add_argument('--period', default='1', choices=['1', '5', '15'], help='分钟周期')
    parser.add_argument('--lookback-days', type=int, default=10, help='请求回看自然日')
    parser.add_argument('--sleep', type=float, default=3.0, help='每只间隔秒数(防限流)')
    parser.add_argument('--force', action='store_true', help='强制重下(忽略缓存)')
    args = parser.parse_args()

    if args.codes:
        codes = [c.strip() for c in args.codes.split(',') if c.strip()]
    else:
        ranges = [r.strip() for r in args.universe.split(',') if r.strip()]
        recs = get_universe_stocks(ranges, include_bj=False, as_dataframe=False)
        codes = [r['code'] for r in recs]
    if args.limit:
        codes = codes[:args.limit]
    logger.info('待下载: %d 只, period=%s, sleep=%.1fs', len(codes), args.period, args.sleep)

    res = download_codes(codes, period=args.period, lookback_days=args.lookback_days,
                         sleep=args.sleep, force=args.force)
    print('\n[OK] 下载完成: ok=%d skip=%d fail=%d elapsed=%.0fs' % (
        res['ok'], res['skipped'], res['fail'], res['elapsed']))
    return 0


if __name__ == '__main__':
    sys.exit(main() or 0)
