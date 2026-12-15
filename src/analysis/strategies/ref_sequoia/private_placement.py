#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""参考项目 Sequoia-X 的定增公告策略（PrivatePlacementStrategy）。

数据源：akshare stock_qbzf_em()（东财-全部增发）。
逻辑：只保留「定向增发」，按发行日期取最近 N 天，输出股票代码（去重）。

注：这是公告事件类策略，不是 K 线技术策略，因此不注册进 Strategy（没有 history 输入）。
用法：python -m src.analysis.strategies.ref_sequoia.private_placement --days 7
"""
import argparse
from config.stock_universe import is_main_board_code
from datetime import date, timedelta
from typing import List


def recent_private_placement_codes(days: int = 7) -> List[str]:
    try:
        import akshare as ak
        df = ak.stock_qbzf_em()
    except Exception:
        return []
    if df is None or df.empty:
        return []
    try:
        df = df[df['发行方式'] == '定向增发']
        if df.empty:
            return []
        df['发行日期'] = __import__('pandas').to_datetime(df['发行日期'], errors='coerce')
        df = df.dropna(subset=['发行日期'])
        cutoff = date.today() - timedelta(days=int(days))
        df = df[df['发行日期'].dt.date.between(cutoff, date.today())]
        if df.empty:
            return []
        df = df.sort_values('发行日期', ascending=False)
        codes = df['股票代码'].astype(str).str.extract(r'(\d{6})')[0].dropna().tolist()
        seen, out = set(), []
        for c in codes:
            if is_main_board_code(c) and c not in seen:
                seen.add(c)
                out.append(c)
        return out
    except Exception:
        return []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--days', type=int, default=7)
    args = ap.parse_args()
    codes = recent_private_placement_codes(args.days)
    print('近 %d 日定向增发股票 %d 只: %s' % (args.days, len(codes), ','.join(codes)))


if __name__ == '__main__':
    main()
