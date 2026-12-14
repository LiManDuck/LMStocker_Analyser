#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""按指定「策略 + 起始日期」重算历史选股结果（写入 data/<策略>/history/<日期>.json）。

核心原则：
  - 默认增量：已存在的历史日期跳过；--force 才覆盖重算。
  - 可指定策略：--strategies all 或逗号分隔。
  - 可指定起始日期（可多个）：--start-dates 2026-12-01,2026-12-05，从这些日期各自向后重算到最新交易日。
  - 不传 --start-dates 时：只补齐最近 --days 个交易日（默认 10）里缺失的历史。

为什么用"切片历史"重算：等价于在那一天用当时能看到的数据重新选股，避免未来函数。
"""
import os
import sys
import json
import bisect
import argparse
import logging
from datetime import datetime

ROOT = os.path.dirname(os.path.abspath(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
os.environ['NO_PROXY'] = '*'
for _k in ('HTTP_PROXY', 'HTTPS_PROXY', 'http_proxy', 'https_proxy', 'ALL_PROXY', 'all_proxy'):
    os.environ.pop(_k, None)

import numpy as np

try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

logger = logging.getLogger('recompute')


def setup_logging():
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s',
                        handlers=[logging.StreamHandler(sys.stdout)])


def slice_history(hist, date):
    """把 StockHistory 截断到 date（含）。返回 None 表示数据不足。"""
    from src.data.history_fetcher import StockHistory
    dates = list(getattr(hist, 'dates', None) or [])
    if not dates:
        return None
    idx = bisect.bisect_right(dates, date)
    if idx < 30:
        return None
    return StockHistory(
        code=getattr(hist, 'code', ''),
        closes=np.asarray(hist.closes[:idx], dtype=float),
        volumes=np.asarray(hist.volumes[:idx], dtype=float),
        highs=np.asarray(hist.highs[:idx], dtype=float),
        lows=np.asarray(hist.lows[:idx], dtype=float),
        opens=np.asarray(hist.opens[:idx], dtype=float),
        dates=dates[:idx],
    )


def trading_dates(history_map, limit=400):
    """取交易日历（用基准指数日期更稳，没有就用样本股票）。"""
    dates = set()
    for h in list(history_map.values())[:300]:
        d = getattr(h, 'dates', None) or []
        if len(d) > len(dates):
            dates = set(d)
    return sorted(dates)[-limit:]


def main():
    setup_logging()
    ap = argparse.ArgumentParser(description='按策略/起始日期重算历史选股')
    ap.add_argument('--strategies', default='all', help='all 或逗号分隔策略名')
    ap.add_argument('--start-dates', default='', help='起始日期(YYYY-MM-DD)，可多个，逗号分隔')
    ap.add_argument('--end-date', default='', help='结束日期（默认最新交易日）')
    ap.add_argument('--days', type=int, default=10, help='未指定 start-dates 时补齐最近 N 个交易日')
    ap.add_argument('--universe', default='main_board')
    ap.add_argument('--out', default='/Users/a1-6/code/LMStocker_front')
    ap.add_argument('--top', type=int, default=40)
    ap.add_argument('--kline-days', type=int, default=120)
    ap.add_argument('--history-count', type=int, default=800)
    ap.add_argument('--force', action='store_true', help='覆盖已存在的历史文件')
    ap.add_argument('--benchmark', default='csi300')
    args = ap.parse_args()

    from front.strategies import GENERATORS
    from front.strategies.base import BuildContext
    from front.build_site import load_universe, load_history, load_benchmark
    from front.charts import kline_window_payload
    from src.analysis.strategies.registry import get_strategy

    # 默认不重算分钟级策略（依赖 1 分钟数据，近期才有）
    MINUTE = {'offensive_intraday'}
    if args.strategies.strip().lower() == 'all':
        names = [n for n in GENERATORS if n not in MINUTE]
    else:
        names = [s.strip() for s in args.strategies.split(',') if s.strip()]
    unknown = [n for n in names if n not in GENERATORS]
    if unknown:
        logger.error('未知策略: %s', unknown)
        return 2

    recs = load_universe(args.universe)
    codes = [r['code'] for r in recs]
    code2name = {r['code']: r['name'] for r in recs}
    logger.info('股票池 %d 只，策略 %s', len(codes), names)

    history_map = load_history(codes, count=args.history_count)
    logger.info('日线: %d 只', len(history_map))
    bench_closes, bench_dates = load_benchmark(args.benchmark, count=args.history_count)
    logger.info('基准日线: %d 天', len(bench_dates))

    # 火车轨需要全市场 RPS（按日期查询，不引入未来函数）
    if 'railroad_strategy' in names:
        from src.analysis.strategies.trailroad_strategy.rps import compute_rps_matrix, make_rps_lookup
        s = get_strategy('railroad_strategy')
        if s is not None:
            periods = (s.config.rps_120_days, s.config.rps_250_days)
            logger.info('计算 RPS 矩阵 ...')
            ad, di, ci, rm = compute_rps_matrix(history_map, periods)
            s._rps_lookup = make_rps_lookup(ad, di, ci, rm, periods)

    # 目标交易日
    all_dates = trading_dates(history_map, limit=args.history_count)
    if args.end_date:
        all_dates = [d for d in all_dates if d <= args.end_date]
    latest = all_dates[-1] if all_dates else ''
    if not latest:
        logger.error('没有可用的交易日')
        return 1

    starts = [s.strip() for s in args.start_dates.split(',') if s.strip()]
    if starts:
        target = sorted(set(d for d in all_dates if any(d >= s for s in starts)))
    else:
        target = all_dates[-args.days:]
    logger.info('目标日期 %s ~ %s（%d 天）', target[0], target[-1], len(target))

    # 基准日期索引，用于切片
    bench_dates = list(bench_dates)

    def bench_slice(date):
        if bench_closes is None:
            return None, []
        bi = bisect.bisect_right(bench_dates, date)
        return np.asarray(bench_closes[:bi], dtype=float), bench_dates[:bi]

    done, skipped = 0, 0
    for date in target:
        sdir = os.path.join(args.out, 'data')
        # 是否需要算（增量）
        need = {n: (args.force or not os.path.exists(os.path.join(sdir, n, 'history', date + '.json')))
                for n in names}
        if not any(need.values()):
            skipped += len(names)
            logger.info('%s 已有全部策略历史，跳过', date)
            continue
        # 切片历史
        sliced = {}
        for c in codes:
            h = history_map.get(c)
            if h is None:
                continue
            sh = slice_history(h, date)
            if sh is not None:
                sliced[c] = sh
        bcloses, bdates = bench_slice(date)
        if not sliced:
            logger.warning('%s 无足够历史，跳过', date)
            continue
        ctx = BuildContext(out_dir=args.out, history_map=sliced, bench_closes=bcloses,
                           minute_map={}, code2name=code2name,
                           chart_top=args.top, backtest_chart_top=0,
                           kline_days=args.kline_days, repo_root=ROOT,
                           universe_codes=codes, bench_dates=bdates)
        for name in names:
            if not need[name]:
                skipped += 1
                continue
            try:
                gen = GENERATORS[name](ctx)
                sel = gen.build_selection(allow_fallback=False)
                # 把 K 线换成「以该日期为中心」的窗口（前后都能看）
                stocks = sel.get('stocks') or []
                for st in stocks:
                    full = history_map.get(st.get('code'))
                    if full is not None:
                        kp = kline_window_payload(full, date, date, pad_before=80, pad_after=30)
                        if kp:
                            st['kline'] = kp
                # 基准序列覆盖该窗口
                if bdates:
                    sel['benchmark'] = {'name': '沪深300',
                                        'dates': bdates[-args.kline_days:],
                                        'close': [round(float(x), 3) for x in bcloses[-args.kline_days:]]}
                sel['scan_date'] = date
                sel['recomputed'] = True
                sel['generated_at'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                os.makedirs(os.path.join(sdir, name, 'history'), exist_ok=True)
                with open(os.path.join(sdir, name, 'history', date + '.json'), 'w', encoding='utf-8') as f:
                    json.dump(sel, f, ensure_ascii=False)
                logger.info('%s [%s] 选股 %d 只', date, name, sel.get('count', 0))
                done += 1
            except Exception as e:
                logger.exception('%s [%s] 重算失败: %s', date, name, e)
    logger.info('完成：写入 %d 个文件，跳过 %d', done, skipped)
    return 0


if __name__ == '__main__':
    sys.exit(main() or 0)
