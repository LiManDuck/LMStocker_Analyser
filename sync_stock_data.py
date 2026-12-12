#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""股票主数据 + 日度快照 同步脚本（可定时执行）。

用法：
  python sync_stock_data.py              # 同步主表 + 当日快照
  python sync_stock_data.py --master-only
  python sync_stock_data.py --snapshot-only

定时（cron，工作日盘后）：
  30 16 * * 1-5 cd /Users/a1-6/code/LMStocker_Analyser && /opt/homebrew/Caskroom/miniconda/base/bin/python sync_stock_data.py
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
from src.data.stock_master import (build_master_from_exchanges, save_master,
                                   fetch_snapshot_em, save_snapshot, record_market_amount)


def setup_logging():
    os.makedirs(os.path.dirname(LOG_CONFIG['file']), exist_ok=True)
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s',
                        handlers=[logging.FileHandler(LOG_CONFIG['file'], encoding='utf-8'),
                                  logging.StreamHandler(sys.stdout)])


def main():
    setup_logging()
    logger = logging.getLogger(__name__)
    ap = argparse.ArgumentParser()
    ap.add_argument('--master-only', action='store_true')
    ap.add_argument('--snapshot-only', action='store_true')
    args = ap.parse_args()

    do_master = not args.snapshot_only
    do_snapshot = not args.master_only

    if do_master:
        logger.info('同步股票主表(板块/行业/股本)...')
        try:
            recs = build_master_from_exchanges()
            if recs:
                p = save_master(recs)
                logger.info('主表: %d 只 -> %s', len(recs), p)
        except Exception as e:
            logger.exception('主表同步失败: %s', e)

    if do_snapshot:
        logger.info('同步当日快照(换手率/成交额/市值)...')
        try:
            rows = fetch_snapshot_em()
            if rows:
                p = save_snapshot(rows)
                logger.info('快照: %d 条 -> %s', len(rows), p)
                amt = record_market_amount(rows)
                if amt:
                    logger.info('全市场成交额: %.2f 亿', amt / 1e8)
        except Exception as e:
            logger.exception('快照同步失败: %s', e)

    print('[OK] sync done')
    return 0


if __name__ == '__main__':
    sys.exit(main() or 0)
