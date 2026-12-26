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
from pathlib import Path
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

from front import desk
from src.analysis.factor_report import write_json
from src.analysis.research_signals import VARIANTS, MINUTE_KEYS, RALLY
from src.data.history_fetcher import local_history, benchmark_series
from config.stock_universe import symbol_for_code
from front import catalog, replay, tiger
from front.strategies import GENERATORS, GENERATOR_CLASSES, DAILY_NAMES, REFERENCE_SOURCES
from front.strategies.base import BuildContext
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


def load_benchmark(benchmark='csi300', count=800, force=False, offline=False):
    import numpy as np
    from src.analysis.strategies.registry import _resolve_benchmark
    by_date = benchmark_series(_resolve_benchmark(benchmark), count, force, offline)
    return (np.asarray(list(by_date.values())) if by_date else None), list(by_date)


def signal_notes():
    """使用策略说明的公共条件，可在无研究缓存的日更中离线生成。"""
    import re
    result = {}
    for doc in (Path(ROOT)/'docs/strategies').glob('*/*/README.md'):
        text = doc.read_text(encoding='utf-8')
        section = text.partition('## 信号和评分')[2].split('\n## ',1)[0].strip()
        if section:
            result[doc.parent.name] = re.sub(r'\[([^]]+)\]\([^)]+\)',r'\1',section).replace('`','')
    return result


def shape_review_data():
    """仅为展示拼接连续后续 K 线，保留冻结研究的信号和交易假设。"""
    study = Path(ROOT) / 'docs/research/shape-review-20261224/r2'
    review = json.loads((study / 'review.json').read_text())
    paths = json.loads((study / 'paths.json').read_text())
    for row in review['rows']:
        key = row['code'] + '@' + row['date']
        path = paths[key]
        candles = row['candles']
        split = review['rule']['bottom_days'] + 2
        dates = [row['date']] + [bar[0] for bar in path]
        overlap = min(len(path), len(candles)-split)
        if (candles[split-1][0]!=row['date'] or path[:overlap]!=candles[split:split+overlap]
                or dates!=sorted(set(dates)) or dates[-1]>review['pricesEnd']):
            raise ValueError('走势回顾的日线与冻结记录不符 ' + key)
        row['candles'] = candles[:split] + path
    return review


def ensure_templates(out_dir):
    tpl = os.path.join(ROOT, 'front', 'templates')
    assets = os.path.join(out_dir, 'assets')
    os.makedirs(assets, exist_ok=True)
    shutil.copytree(os.path.join(tpl, 'vendor'), os.path.join(assets, 'vendor'), dirs_exist_ok=True)
    ver = datetime.now().strftime('%Y%m%d%H%M%S')
    pairs = [('index.html', os.path.join(out_dir, 'index.html')),
             ('evidence.js', os.path.join(assets, 'evidence.js')),
             ('tiger.js', os.path.join(assets, 'tiger.js')),
             ('patterns.js', os.path.join(assets, 'patterns.js')),
             ('review.js', os.path.join(assets, 'review.js')),
             ('concept_history.js', os.path.join(assets, 'concept_history.js')),
             ('shape_review.js', os.path.join(assets, 'shape_review.js')),
             ('shape_review.css', os.path.join(assets, 'shape_review.css')),
             ('panorama.js', os.path.join(assets, 'panorama.js')),
             ('desk.js', os.path.join(assets, 'desk.js')),
             ('app.js', os.path.join(assets, 'app.js')),
             ('style.css', os.path.join(assets, 'style.css'))]
    for src, dst in pairs:
        sp = os.path.join(tpl, src)
        if os.path.exists(sp):
            with open(sp, 'r', encoding='utf-8') as f:
                content = f.read().replace('__V__', ver)
            with open(dst, 'w', encoding='utf-8') as f:
                f.write(content)

    # 历史样本已单独冻结。日更只搬运小型结果，不重新联网拉取历史分钟。
    write_json(Path(out_dir) / 'data/shape_review.json', shape_review_data())


def main():
    setup_logging()
    ap = argparse.ArgumentParser(description='构建量化策略前端静态站点')
    ap.add_argument('--strategies', default='all', help="逗号分隔策略名，或 daily（主策略）、all（含参考）")
    ap.add_argument('--universe', default='main_board', help='股票池: csi300 / a_share / a_share,etf')
    ap.add_argument('--limit', type=int, default=None, help='限制股票数(调试)')
    ap.add_argument('--out', default='/Users/a1-6/code/LMStocker_front', help='输出目录')
    ap.add_argument('--top', type=int, default=60, help='每策略选股展示+出图数量')
    ap.add_argument('--backtest-top', type=int, default=120, help='回测结果出图数量(按评分降序)')
    ap.add_argument('--kline-days', type=int, default=120, help='K线展示天数')
    ap.add_argument('--history-display', type=int, default=10, help='选股历史展示天数(不删除旧数据)')
    ap.add_argument('--exclude', default='', help='逗号分隔：本次排除的策略(如 minute 依赖的 offensive_intraday)')
    ap.add_argument('--force-history', action='store_true',
                    help='无条件重拉全部日线（日更用；不做“是否足够新”的判断）')
    ap.add_argument('--history-count', type=int, default=800,
                    help='读取的日K根数（回测 K 线窗口需要覆盖较早的历史交易日期）')
    ap.add_argument('--require-today', action='store_true', help='日更必须覆盖今天，旧行情不发布')
    ap.add_argument('--offline', action='store_true', help='离线构建')
    ap.add_argument('--replay-reference-days', type=int, default=0,
                    help='手动从各自冻结的前十分片导入参考与 Astra 历史，仅限完整主板')
    ap.add_argument('--replay-days', type=int, default=0, help='按当前版本重算最近 N 日，保留真实快照')
    ap.add_argument('--skip-selection', action='store_true')
    ap.add_argument('--skip-backtest', action='store_true')
    ap.add_argument('--benchmark', default='csi300')
    args = ap.parse_args()

    if args.replay_reference_days and (args.limit or args.skip_selection):
        ap.error('参考回放需要完整行情和跟踪构建')
    if min(args.replay_reference_days,args.replay_days)<0:
        ap.error('历史回放天数不可为负')
    if args.strategies.strip().lower() == 'all':
        names = [c.name for c in GENERATOR_CLASSES]
    elif args.strategies.strip().lower() == 'daily':
        names = list(DAILY_NAMES)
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
    if args.offline:
        history_map = {c: h for c in codes if (h := local_history(symbol_for_code(c), args.history_count))}
    else:
        history_map = load_history(codes, count=args.history_count, force=args.force_history)
    if not history_map:
        raise ValueError('没有可用的主板日线，取消构建')
    logger.info('深历史: %d/%d 只%s (%.0fs)', len(history_map), len(codes),
                ' [全量重拉]' if args.force_history else ' [按需]',
                (datetime.now() - t_hist).total_seconds())

    data_date = max(h.dates[-1] for h in history_map.values() if h.dates)
    if args.require_today:
        from zoneinfo import ZoneInfo
        if data_date != datetime.now(ZoneInfo('Asia/Shanghai')).date().isoformat():
            raise ValueError(f'行情仍截至 {data_date}，不以旧行情重发')
    coverage = sum(h.dates[-1] == data_date for h in history_map.values())
    if not args.limit and coverage < .8 * len(codes):
        raise ValueError(f"{data_date} 仅覆盖 {coverage}/{len(codes)}，暂停发布并保留上次选股")
    bench_closes, bench_dates = load_benchmark(args.benchmark, args.history_count,
                                                args.force_history, args.offline)
    if not args.offline and (not bench_dates or bench_dates[-1] < data_date) and not args.force_history:
        bench_closes, bench_dates = load_benchmark(args.benchmark, args.history_count, force=True)
    ranking_pool = history_map
    minute_map = {}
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

    research_keys = [k for k in names if k in VARIANTS]
    if not args.skip_selection:
        if not bench_dates or data_date not in bench_dates:
            raise ValueError(f"基准未覆盖 {data_date}，暂停发布以免错配")
    data_root = Path(data_dir)
    active = desk.read(Path(ROOT) / "config" / "research.json")
    tiger_run = active.get('tiger_run')
    family = None
    if tiger_run and not args.limit:
        family = tiger.publish(data_root, tiger_run)
        if family and any(family['versions'][k] != active['versions'][k] for k in tiger.KEYS):
            raise ValueError('Tiger 研究与日更版本不一致')
    companion=active.get('pulse_companion')
    def current_tag(k):
        return active['versions'][k]+('+'+companion if k=='offensive_intraday' and companion else '')
    if not args.limit and not args.skip_selection:
        changes=[k for k in research_keys if old_map.get(k,{}).get('scan_version',
                 old_map.get(k,{}).get('version'))!=current_tag(k) and
                 not (k=='weak_to_strong' and old_map.get(k,{}).get('source')=='auction_live' and
                      not old_map[k].get('scan_version'))]
        if RALLY in changes:
            changes.remove(RALLY)
            args.replay_days=max(args.replay_days,20,len(old_map.get(RALLY,{}).get("history_dates",[])))
        if changes:
            args.replay_days=max(args.replay_days,250,*(len(old_map.get(k,{}).get('history_dates',[])) for k in changes))
            logger.info('策略版本变化 %s，重算 %d 日并保留原始快照',changes,args.replay_days)
    selections, themes = desk.select(ctx, [] if args.skip_selection else research_keys,
                                     data_date, args.replay_days, companion=companion)
    if not args.limit and args.require_today:
        for name in list(selections):
            if not selections[name][data_date].get('complete',True) and name in old_map:
                logger.warning('%s 分钟覆盖不足，保留上次完整选股及数据日',name)
                names.remove(name)
                del selections[name]
    if not args.limit and set(MINUTE_KEYS).intersection(selections):
        from front.minute_charts import live as export_charts
        export_charts(data_root, selections, include_archives=bool(args.replay_days))
    quote_codes = set()
    for name in names:
        cls = GENERATORS[name]
        gen = cls(ctx)
        directory = data_root / name
        meta = dict(old_map.get(name, {}), name=name, display=cls.display)
        if not args.skip_selection:
            if name in selections:
                daily = selections[name]
                meta['scan_version']=current_tag(name)
                if not args.limit:
                    replay.persist(directory,daily,data_date,current_tag(name))
                elif args.replay_days:
                    replay.save(directory,{d: payload for d,payload in daily.items() if d!=data_date})
                sel = daily[data_date]
                if name == RALLY and not args.require_today and data_date < datetime.now().date().isoformat():
                    sel['source']='replay'
                sel.update(display=cls.display, benchmark=gen._bench_payload())
            else:
                sel = gen.build_selection(allow_fallback=False)
                for stock in sel["stocks"]:
                    stock.update(themes.get(stock["code"], {}))
                sel.update(source="daily", themes=desk.aggregate(sel["stocks"]))
            sel["generated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            desk.archive(directory, sel, data_date)
            if name == "weak_to_strong":
                live = desk.read(directory/"history"/(data_date+".json"))
                if live.get("source") == "auction_live":
                    sel = live
            if sel.get('source')=='auction_live':
                for stock in sel['stocks']:
                    if stock['code'] in themes and themes[stock['code']]['as_of']<=sel['scan_date']:
                        stock.update(themes[stock['code']])
                sel['themes']=desk.aggregate(sel['stocks'])
            write_json(directory / "selection.json", sel)
            quote_codes.update(s["code"] for s in sel["stocks"] if not s.get("kline"))
            if not args.limit and name in selections:
                from src.data.selection_store import store
                store(name,((d,kind,item) for d,kind,item in replay.frames(directory,data_date) if kind!='replay'))
            kept, codes_used = desk.follow(directory, ctx, bench_dates, args.history_display, data_date, recent_only=not args.replay_days)
            quote_codes.update(codes_used)
            if name == RALLY:
                rows = desk.read(directory/'tracking.json')['rows']
                meta['sealed_by_day'] = desk.rally_seals(rows, ctx.history_map, meta.get('sealed_by_day'))
            meta.update(selection_count=sel["count"], selection_date=sel["scan_date"],
                        history_dates=kept, history_total=len(kept), tracking=True,
                        version=sel.get("version"), source=sel.get("source"))
            logger.info("[%s] 选股 %d 只，历史 %d 天", name, sel["count"], len(kept))
        if not args.skip_backtest:
            if name in VARIANTS:
                run = active.get("overrides", {}).get(name, active.get("run"))
                summary = desk.read(data_root/"studies"/run/name/"summary.json") if run else {}
                meta.update(study=run if summary else None, has_backtest=bool(summary))
                meta.pop("backtest_stats", None)
                if name in tiger.KEYS and tiger_run:
                    # 旧版固定期报告按原批次保留，不能用其前排指标代表 60 日分布。
                    meta.update(study=tiger_run if family else None, has_backtest=bool(family),
                                archive_study=run if summary else None, cuts=[], family='tiger')
                    meta.pop('research', None)
                elif summary:
                    v = next(v for v in summary["versions"] if v["tag"] == active.get('study_versions',{}).get(name,active['versions'][name]))
                    meta["cuts"] = v.get("cuts",[])
                    meta['entry_rule']=summary.get('entry_rule','next_open')
                    if summary.get('pulse_short'):
                        meta["rank_cuts"] = {o["tag"]:o["cuts"] for o in summary["versions"]
                                             if o["tag"] in (v["tag"],companion) and o.get("cuts")}
                        part = v["periods"]["test"]
                        meta["research"] = dict(first=part['first'],top=part['three'],tag=v["tag"],short=True,
                                                candidate=summary["selected"], reason=summary["reason"])
                    else:
                        meta["research"] = dict(first=v["periods"]["test"].get("reliability",{}).get("first",{}),
                                                tag=v["tag"], candidate=summary["selected"], reason=summary["reason"],
                                                top=v["periods"]["test"]["top"]["5"],
                                                base=summary["versions"][0]["periods"]["test"]["top"]["5"])
            else:
                bt = gen.build_backtest()
                write_json(directory/"backtest.json", bt)
                meta.update(has_backtest=bool(bt.get("available")), backtest_stats=bt.get("stats", {}))
        old_map[name] = meta
    # 大盘视图
    try:
        from front.market import build_market_payload
        mk = build_market_payload(out_dir, days=60, history_map=ranking_pool, themes=themes)
        if mk:
            logger.info('大盘视图: 指数K线 %d 日, 涨跌停统计 %d 日, 热门行业 %d 日, 热门概念 %d 日',
                        len(mk.get('index') or []), len(mk.get('limit_stats') or []),
                        len(mk.get('hot_industries') or {}), len(mk.get('hot_concepts') or {}))
    except Exception as e:
        logger.exception('大盘视图构建失败: %s', e)
        raise

    # 参考研究只挂接已导出的只读结果。即使离线日更也不执行这些策略。
    from src.analysis.astra import SOURCES
    sources = {**REFERENCE_SOURCES, **dict.fromkeys(SOURCES, "Astra")}
    for name, origin in sources.items():
        run = active.get("reference_overrides",{}).get(name,active.get("reference_runs",{}).get(origin))
        if not run:
            continue
        summary = desk.read(data_root/"studies"/run/name/"summary.json")
        if not summary:
            continue
        if name in SOURCES:
            old_map[name] = dict(old_map.get(name,{}),name=name, display=SOURCES[name][0], research_only=True,
                                 version=summary["selected"], selection_date=summary["end"])
        item = old_map.setdefault(name,dict(name=name, display=GENERATORS[name].display
                                  if name in GENERATORS else SOURCES[name][0], research_only=True))
        item.update(study=run, has_backtest=True)
        selected = next(v for v in summary["versions"] if v["tag"]==summary["selected"])
        item['cuts'] = selected.get('cuts',[])
        if args.replay_reference_days:
            replay.import_study(data_root,name,summary,bench_dates,args.replay_reference_days,ctx)
    if not args.skip_selection:
        # 日更只延长旧信号的观察时间。不计算参考/按需分时的新候选。
        for key,item in old_map.items():
            if key in names or not (data_root/key/'replay.bin').exists() or args.limit:
                continue
            kept,used=desk.follow(data_root/key,ctx,bench_dates,args.history_display,data_date, recent_only=not args.replay_reference_days)
            item.update(history_dates=kept,history_total=len(kept),tracking=True)
            quote_codes.update(used)
        if not args.limit:
            from front.panorama import publish as publish_panorama
            spikes=publish_panorama(data_root,ctx,data_date,DAILY_NAMES)
            quote_codes.update(history_map)
            for key in DAILY_NAMES:
                path=data_root/key/'selection.json'
                if not path.is_file():
                    continue
                current=desk.read(path)
                for stock in current.get('stocks',[]):
                    hits=[r for r in spikes.get(stock['code'],[]) if r[0]<current['scan_date']]
                    if hits:
                        stock['monster']=max(hits,key=lambda r:r[1])
                    else:
                        stock.pop('monster',None)
                write_json(path,current)
        desk.write_quotes(data_root, quote_codes, ctx)
    # 侧边栏顺序：按 GENERATOR_CLASSES 排序；已从注册表移除的旧策略不再展示
    order = {c.name: i for i, c in enumerate(GENERATOR_CLASSES)}
    order.update({key:len(order)+i for i,key in enumerate(SOURCES)})
    strategies = sorted([s for s in old_map.values() if s['name'] in order],
                        key=lambda s: order.get(s['name'], 99))
    notes = signal_notes()
    for item in strategies:
        key = item['name']
        item['reference'] = sources.get(key)
        if item['reference'] and not item.get('version'):
            item['version'] = '归档原版（未标号）'
        item['conditions'] = notes.get(key,'')
        recent = active.get('recent_runs',{}).get(key)
        if recent and (data_root/'studies'/recent/key/'summary.json').is_file():
            item['recent_study'] = recent
        sample = active.get('sample_runs',{}).get(key)
        if sample and (data_root/'studies'/sample/key/'summary.json').is_file():
            item['sample_study'] = sample
        else:
            item.pop('sample_study',None)
    if not args.limit:
        catalog.publish(data_root, strategies)
    site = {'generated_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'data_date': data_date,
            'universe': args.universe, 'strategies': strategies}
    logger.info('数据日期(K线最后一天): %s', data_date)
    from config.concepts import VERSION, PARENT, FINE
    site.update(coverage=coverage, pool=len(codes),
                taxonomy=dict(version=VERSION, parents=PARENT, fine_only=sorted(FINE - set(PARENT))))
    if family:
        site['tiger'] = family
    write_json(Path(site_path), site)

    ensure_templates(out_dir)
    write_json(Path(out_dir)/"build-info.json",dict(generated_at=site["generated_at"],
               data_date=data_date, strategies=len(strategies), study=active.get("run")))
    logger.info('站点构建完成: %s', out_dir)
    print('\n[OK] 静态站点已生成 -> %s' % out_dir)
    print('     index.html + assets/ + data/')
    return 0


if __name__ == '__main__':
    sys.exit(main() or 0)
