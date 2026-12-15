#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""前端静态站点构建 CLI。

用法：
  python -m front.build_site --strategies all --universe csi300
  python -m front.build_site --strategies tiger_capture --out /Users/a1-6/code/LMStocker_front
  python -m front.build_site --strategies all --skip-backtest

输出目录默认 /Users/a1-6/code/LMStocker_front（可用 --out 覆盖）。
只刷新指定策略时，其余策略的既有 data 会保留（合并 site.json）。
"""
import os
import sys
import json
import shutil
import asyncio
import argparse
import logging
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

os.environ['NO_PROXY'] = '*'
os.environ['no_proxy'] = '*'
for _k in ('HTTP_PROXY', 'HTTPS_PROXY', 'http_proxy', 'https_proxy', 'ALL_PROXY', 'all_proxy'):
    os.environ.pop(_k, None)

try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

from front.strategies import GENERATORS, GENERATOR_CLASSES
from front.strategies.base import (BuildContext, resolve_backtest_stats,
                                   backtest_trades_path, read_csv_rows)
from front.charts import render_kline  # noqa: F401

logger = logging.getLogger('front')


def setup_logging():
    logging.basicConfig(level=logging.INFO,
                        format='%(asctime)s %(levelname)s %(message)s',
                        handlers=[logging.StreamHandler(sys.stdout)])


def load_universe(universe, limit=None):
    from config.stock_universe import get_strategy_stocks
    ranges = [r.strip() for r in universe.split(',') if r.strip()]
    recs = get_strategy_stocks(ranges, include_bj=False, as_dataframe=False)
    if limit:
        recs = recs[:limit]
    return recs


def load_history(codes, count=320, max_concurrent=20, force=False):
    from src.data.history_fetcher import fetch_deep_history_sync
    return fetch_deep_history_sync(codes, max_concurrent=max_concurrent, count=count, force=force)


def load_benchmark(benchmark='csi300', count=320):
    """返回 (closes, dates)。dates 用于前端 K 线叠加指数走势。"""
    from src.data.history_fetcher import fetch_benchmark_history_sync
    from src.analysis.strategies.registry import _resolve_benchmark
    sym = _resolve_benchmark(benchmark)
    closes = fetch_benchmark_history_sync(sym, count)
    dates = []
    try:
        p = os.path.join(ROOT, 'cache', 'history_deep', sym + '.json')
        with open(p, 'r', encoding='utf-8') as f:
            dates = json.load(f).get('dates') or []
    except Exception:
        dates = []
    return closes, dates


def load_minute_map(codes):
    from src.data.minute_fetcher import load_minute_days
    out = {}
    for c in codes:
        d = load_minute_days(c, '1')
        if d:
            out[c] = d
    return out


def ensure_templates(out_dir):
    tpl = os.path.join(ROOT, 'front', 'templates')
    assets = os.path.join(out_dir, 'assets')
    os.makedirs(assets, exist_ok=True)
    ver = datetime.now().strftime('%Y%m%d%H%M')
    pairs = [('index.html', os.path.join(out_dir, 'index.html')),
             ('app.js', os.path.join(assets, 'app.js')),
             ('style.css', os.path.join(assets, 'style.css'))]
    for src, dst in pairs:
        sp = os.path.join(tpl, src)
        if os.path.exists(sp):
            with open(sp, 'r', encoding='utf-8') as f:
                content = f.read().replace('__V__', ver)
            with open(dst, 'w', encoding='utf-8') as f:
                f.write(content)


def main():
    setup_logging()
    ap = argparse.ArgumentParser(description='构建量化策略前端静态站点')
    ap.add_argument('--strategies', default='all', help="逗号分隔策略名，或 all")
    ap.add_argument('--universe', default='main_board', help='股票池: csi300 / a_share / a_share,etf')
    ap.add_argument('--limit', type=int, default=None, help='限制股票数(调试)')
    ap.add_argument('--out', default='/Users/a1-6/code/LMStocker_front', help='输出目录')
    ap.add_argument('--top', type=int, default=60, help='每策略选股展示+出图数量')
    ap.add_argument('--backtest-top', type=int, default=120, help='回测结果出图数量(按收益降序、按股票去重)')
    ap.add_argument('--kline-days', type=int, default=120, help='K线展示天数')
    ap.add_argument('--history-display', type=int, default=10, help='选股历史展示天数(不删除旧数据)')
    ap.add_argument('--exclude', default='', help='逗号分隔：本次排除的策略(如 minute 依赖的 offensive_intraday)')
    ap.add_argument('--force-history', action='store_true',
                    help='无条件重拉全部日线（日更用；不做“是否足够新”的判断）')
    ap.add_argument('--history-count', type=int, default=800,
                    help='读取的日K根数（回测 K 线窗口需要覆盖较早的历史交易日期）')
    ap.add_argument('--skip-selection', action='store_true')
    ap.add_argument('--skip-backtest', action='store_true')
    ap.add_argument('--benchmark', default='csi300')
    args = ap.parse_args()

    if args.strategies.strip().lower() == 'all':
        names = [c.name for c in GENERATOR_CLASSES]
    else:
        names = [s.strip() for s in args.strategies.split(',') if s.strip()]
    excluded = [s.strip() for s in (args.exclude or '').split(',') if s.strip()]
    if excluded:
        names = [n for n in names if n not in excluded]
        logger.info('已排除策略: %s', excluded)
    unknown = [n for n in names if n not in GENERATORS]
    if unknown:
        logger.error('未知策略: %s', unknown)
        return 2

    out_dir = os.path.abspath(args.out)
    os.makedirs(out_dir, exist_ok=True)
    data_dir = os.path.join(out_dir, 'data')
    os.makedirs(data_dir, exist_ok=True)

    logger.info('构建策略: %s', names)
    logger.info('股票池: %s | 输出: %s', args.universe, out_dir)

    recs = load_universe(args.universe, args.limit)
    codes = [r['code'] for r in recs]
    code2name = {r['code']: r['name'] for r in recs}
    logger.info('股票池: %d 只', len(codes))

    t_hist = datetime.now()
    history_map = load_history(codes, count=args.history_count, force=args.force_history)
    logger.info('深历史: %d/%d 只%s (%.0fs)', len(history_map), len(codes),
                ' [全量重拉]' if args.force_history else ' [按需]',
                (datetime.now() - t_hist).total_seconds())

    # 补充「回测涉及但不在股票池」的代码历史（兜底历史信号也要能画K线）
    extra = set()
    for _name in names:
        sp = resolve_backtest_stats(GENERATORS[_name], ROOT)
        if not sp:
            continue
        try:
            _cols, _rows = read_csv_rows(backtest_trades_path(sp), limit=400)
        except Exception:
            continue
        for _r in _rows:
            _c = str(_r.get('code', '')).zfill(6)
            if _c and _c not in history_map:
                extra.add(_c)
    if extra and not args.skip_backtest:
        logger.info('补充回测代码历史: %d 只', len(extra))
        history_map.update(load_history(sorted(extra), count=args.history_count))
        logger.info('深历史(含补充): %d 只', len(history_map))

    # 数据日期 = 全部股票历史里最后一根K线的最大日期（真实行情截止日）
    data_dates = []
    for _c, _h in history_map.items():
        _d = list(getattr(_h, 'dates', None) or []) if _h is not None else []
        if _d:
            data_dates.append(str(_d[-1]))
    data_date = max(data_dates) if data_dates else datetime.now().strftime('%Y-%m-%d')

    bench_closes, bench_dates = load_benchmark(args.benchmark, count=args.history_count)

    minute_map = {}
    if 'offensive_intraday' in names:
        minute_map = load_minute_map(list(history_map.keys()))
        logger.info('分钟数据: %d 只', len(minute_map))

    ranking_pool = {c: history_map[c] for c in codes if c in history_map}
    # 火车轨 / 参考 RpsBreakout 需 RPS 注入
    from src.analysis.strategies.registry import get_strategy
    rps_targets = [n for n in names if n in ('railroad_strategy', 'ref_rps_breakout')]
    if rps_targets:
        from src.analysis.strategies.trailroad_strategy.rps import compute_rps_matrix, make_rps_lookup
        s = get_strategy('railroad_strategy')
        if s is not None:
            periods = (s.config.rps_120_days, s.config.rps_250_days)
            ad, di, ci, rm = compute_rps_matrix(ranking_pool, periods)
            for n in rps_targets:
                st = get_strategy(n)
                if st is None:
                    continue
                p_ = periods if n == 'railroad_strategy' else tuple(getattr(st, 'rps_periods', (120,)))
                st._rps_lookup = make_rps_lookup(ad, di, ci, rm, p_)
            logger.info('RPS 矩阵已注入: %s', ','.join(rps_targets))

    # 参考 低位企稳 需全市场动量排名
    if 'ref_low_stabilize' in names:
        from src.analysis.strategies.ref_khunter.strategies import make_momentum_lookup
        st = get_strategy('ref_low_stabilize')
        if st is not None:
            st._momentum_lookup = make_momentum_lookup(ranking_pool, window=20, limit=200)
            logger.info('低位企稳: 全市场动量排名查找器已注入')

    ctx = BuildContext(out_dir=out_dir, history_map=history_map, bench_closes=bench_closes,
                       minute_map=minute_map, code2name=code2name,
                       chart_top=args.top, backtest_chart_top=args.backtest_top,
                       kline_days=args.kline_days, repo_root=ROOT,
                       universe_codes=codes, bench_dates=bench_dates)

    # 既有 site.json（用于增量合并）
    site_path = os.path.join(data_dir, 'site.json')
    old_site = {}
    if os.path.exists(site_path):
        try:
            old_site = json.load(open(site_path, encoding='utf-8'))
        except Exception:
            old_site = {}
    old_map = {s['name']: s for s in old_site.get('strategies', [])}

    results = []
    for name in names:
        cls = GENERATORS[name]
        gen = cls(ctx)
        sdir = os.path.join(data_dir, name)
        os.makedirs(sdir, exist_ok=True)
        meta = {'name': name, 'display': cls.display}

        if not args.skip_selection:
            try:
                sel = gen.build_selection()
                sel['generated_at'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                json.dump(sel, open(os.path.join(sdir, 'selection.json'), 'w', encoding='utf-8'),
                          ensure_ascii=False)
                meta['selection_count'] = sel.get('count', 0)
                meta['selection_date'] = sel.get('scan_date')
                # 历史保留：按天存一份（**不删除旧数据**，前端只展示最近 N 天）
                # 用「数据日期」（最后一根K线日期）命名，保证同一天数据不重复存
                scan_day = data_date
                hist_dir = os.path.join(sdir, 'history')
                os.makedirs(hist_dir, exist_ok=True)
                json.dump(sel, open(os.path.join(hist_dir, '%s.json' % scan_day), 'w', encoding='utf-8'),
                          ensure_ascii=False)
                hist_days_all = sorted([f[:-5] for f in os.listdir(hist_dir) if f.endswith('.json')], reverse=True)
                meta['history_dates'] = hist_days_all[:args.history_display]
                meta['history_total'] = len(hist_days_all)
                # 选股变化图数据：最近 N 天 × 代码 命中矩阵
                last_n = hist_days_all[:args.history_display]
                matrix = {}
                for d in last_n:
                    try:
                        hd = json.load(open(os.path.join(hist_dir, '%s.json' % d), encoding='utf-8'))
                    except Exception:
                        continue
                    for st in (hd.get('stocks') or []):
                        c = str(st.get('code', '')).zfill(6)
                        if not c:
                            continue
                        rec = matrix.setdefault(c, {'code': c, 'name': st.get('name', ''), 'hits': {}})
                        rec['hits'][d] = 1
                codes_sorted = sorted(matrix.values(), key=lambda x: (-len(x['hits']), x['code']))
                with open(os.path.join(sdir, 'changes.json'), 'w', encoding='utf-8') as f:
                    json.dump({'dates': last_n, 'codes': codes_sorted[:200]}, f, ensure_ascii=False)
                logger.info('[%s] 选股 %d 只 (历史共 %d 天, 展示 %d 天)', name, sel.get('count', 0),
                            len(hist_days_all), len(last_n))
            except Exception as e:
                logger.exception('[%s] 选股生成失败: %s', name, e)
                meta['selection_count'] = 0

        if not args.skip_backtest:
            try:
                bt = gen.build_backtest()
                json.dump(bt, open(os.path.join(sdir, 'backtest.json'), 'w', encoding='utf-8'),
                          ensure_ascii=False)
                meta['has_backtest'] = bool(bt.get('available'))
                if bt.get('stats'):
                    meta['backtest_stats'] = bt['stats']
                logger.info('[%s] 回测 %s (行数 %d)', name, '可用' if bt.get('available') else '无',
                            len(bt.get('rows') or []))
            except Exception as e:
                logger.exception('[%s] 回测生成失败: %s', name, e)
                meta['has_backtest'] = False

        merged = dict(old_map.get(name, {}))
        merged.update(meta)
        old_map[name] = merged

    # 大盘视图
    try:
        from front.market import build_market_payload
        mk = build_market_payload(out_dir, days=30, history_map=ranking_pool)
        if mk:
            logger.info('大盘视图: 指数K线 %d 日, 涨跌停统计 %d 日, 热门行业 %d 日, 热门概念 %d 日',
                        len(mk.get('index') or []), len(mk.get('limit_stats') or []),
                        len(mk.get('hot_industries') or {}), len(mk.get('hot_concepts') or {}))
    except Exception as e:
        logger.warning('大盘视图构建失败: %s', e)

    # 侧边栏顺序：按 GENERATOR_CLASSES 排序；已从注册表移除的旧策略不再展示
    order = {c.name: i for i, c in enumerate(GENERATOR_CLASSES)}
    strategies = sorted([s for s in old_map.values() if s['name'] in order],
                        key=lambda s: order.get(s['name'], 99))
    site = {'generated_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'data_date': data_date,
            'universe': args.universe, 'strategies': strategies}
    logger.info('数据日期(K线最后一天): %s', data_date)
    json.dump(site, open(site_path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

    ensure_templates(out_dir)
    logger.info('站点构建完成: %s', out_dir)
    print('\n[OK] 静态站点已生成 -> %s' % out_dir)
    print('     index.html + assets/ + data/')
    return 0


if __name__ == '__main__':
    sys.exit(main() or 0)
