#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""大盘/板块/概念 数据同步 CLI（任务1）。

用法：
  python sync_market_data.py                 # 近6个交易日涨跌停池 + 板块/概念 + 资金流
  python sync_market_data.py --days 10
  python sync_market_data.py --limit-only    # 只更新涨跌停池
"""
import os
import sys
import json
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
from src.data.market_data import sync_market_data, fetch_limit_pool, fetch_limit_down_pool


def main():
    os.makedirs(os.path.dirname(LOG_CONFIG['file']), exist_ok=True)
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s',
                        handlers=[logging.FileHandler(LOG_CONFIG['file'], encoding='utf-8'),
                                  logging.StreamHandler(sys.stdout)])
    ap = argparse.ArgumentParser()
    ap.add_argument('--days', type=int, default=6)
    args = ap.parse_args()
    res = sync_market_data(days=args.days)
    print('[OK] market sync:', json.dumps(res, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.exit(main() or 0)
