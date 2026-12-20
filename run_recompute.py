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
    from front import desk
    from pathlib import Path
    from src.analysis.research_signals import VARIANTS
    from src.analysis.strategies.registry import get_strategy

    # 默认不重算分钟级策略（依赖 1 分钟数据，近期才有）
    from src.analysis.research_signals import MINUTE_KEYS
    MINUTE = set(MINUTE_KEYS)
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
    if {'railroad_strategy', 'ref_rps_breakout'} & set(names):
        from src.analysis.strategies.trailroad_strategy.rps import compute_rps_matrix, make_rps_lookup
        s = get_strategy('railroad_strategy')
        if s is not None:
            periods = (s.config.rps_120_days, s.config.rps_250_days)
            logger.info('计算 RPS 矩阵 ...')
            ad, di, ci, rm = compute_rps_matrix(history_map, periods)
            s._rps_lookup = make_rps_lookup(ad, di, ci, rm, periods)
            if 'ref_rps_breakout' in names:
                get_strategy('ref_rps_breakout')._rps_lookup = make_rps_lookup(ad, di, ci, rm, (120,))
    if 'ref_low_stabilize' in names:
        from src.analysis.strategies.ref_khunter.strategies import make_momentum_lookup
        get_strategy("ref_low_stabilize")._momentum_lookup = make_momentum_lookup(history_map, window=20, limit=200)

    # 目标交易日
    if not history_map or not bench_dates:
        logger.error("重算需要主板日线与基准交易日历")
        return 1
    last_close = max(h.dates[-1] for h in history_map.values() if h.dates)
    all_dates = [d for d in bench_dates if d <= last_close]
    if args.end_date:
        all_dates = [d for d in all_dates if d <= args.end_date]
    latest = all_dates[-1] if all_dates else ''
    if not latest:
        logger.error('没有可用的交易日')
        return 1

    starts = [s.strip() for s in args.start_dates.split(',') if s.strip()]
    if len(starts) not in (0, 1, len(names)) or args.days < 1 or not names:
        ap.error("请给出有效策略、正数天数，并指定一个公共起始日期或每个策略各一个日期")
    per_strategy = dict(zip(names, starts if len(starts)>1 else starts*len(names)))
    if starts:
        target = [d for d in all_dates if d >= min(starts)]
    else:
        target = all_dates[-args.days:]
    if not target:
        logger.info("没有可重算的目标日期")
        return 0
    logger.info('目标日期 %s ~ %s（%d 天）', target[0], target[-1], len(target))

    # 基准日期索引，用于切片
    bench_dates = list(bench_dates)

    def bench_slice(date):
        if bench_closes is None:
            return None, []
        bi = bisect.bisect_right(bench_dates, date)
        return np.asarray(bench_closes[:bi], dtype=float), bench_dates[:bi]

    done, skipped = 0, 0
    data = Path(args.out)/"data"
    primary = [n for n in names if n in VARIANTS]
    ctx = BuildContext(args.out, history_map, bench_closes, {}, code2name,
                       chart_top=args.top, kline_days=args.kline_days, repo_root=ROOT,
                       universe_codes=codes, bench_dates=bench_dates)
    companion=desk.read(Path(ROOT)/'config/research.json').get('pulse_companion')
    selected, _ = desk.select(ctx, primary, latest, len(target), history_only=True,companion=companion)
    for date in target:
        need = [n for n in names if date >= per_strategy.get(n, "") and
                (args.force or not (data/n/"history"/(date+".json")).exists())]
        skipped += len(names) - len(need)
        refs = [n for n in need if n not in primary]
        if refs:
            sliced = {c: sh for c, h in history_map.items() if (sh := slice_history(h, date)) is not None
                      and sh.dates and sh.dates[-1] == date}
            bcloses, bdates = bench_slice(date)
            ref_ctx = BuildContext(args.out, sliced, bcloses, {}, code2name,
                                   chart_top=0, kline_days=args.kline_days, repo_root=ROOT,
                                   universe_codes=codes, bench_dates=bdates)
        for name in need:
            if name in primary:
                if date not in selected[name]:
                    continue
                sel = selected[name][date]
            else:
                sel = GENERATORS[name](ref_ctx).build_selection(allow_fallback=False)
                sel.update(source="replay", scan_date=date)
            sel["recomputed"] = True
            sel["generated_at"] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            desk.archive(data/name, sel, date, replace=args.force)
            done += 1
    from src.analysis.factor_report import write_json
    site = desk.read(data/"site.json")
    quotes = set()
    for name in names:
        if name in primary:
            from front import replay
            from src.data.selection_store import store
            frames=selected[name]
            window={d:r for d,r in frames.items() if d in target and d>=per_strategy.get(name,'')}
            if window:
                replay.persist(data/name,window,latest,next(iter(window.values()))['version'])
            store(name,((d,kind,r) for d,kind,r in replay.frames(data/name,latest) if kind!='replay'))
        kept, codes_used = desk.follow(data/name, ctx, bench_dates, 35, ctx.data_date)
        quotes.update(codes_used)
        for meta in site.get("strategies", []):
            if meta["name"] == name:
                meta.update(history_dates=kept, history_total=len(kept), tracking=True)
    desk.write_quotes(data, quotes, ctx)
    if site:
        write_json(data/"site.json", site)
    logger.info('完成：写入 %d 个文件，跳过 %d', done, skipped)
    return 0


if __name__ == '__main__':
    sys.exit(main() or 0)
