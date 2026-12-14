#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""弱转强(竞价) 实时选股 —— 9:25 集合竞价结束后执行。

数据依赖（本策略专用）：
  1) 日K历史（腾讯 fqkline 缓存 cache/history_deep/）——用于「前期涨停次数」「昨日绿线」；
  2) 9:25 实时快照（东财 stock_zh_a_spot_em）——「今开」「昨收」「量比」。

用法：
  python run_weak_auction.py               # 选股并刷新前端数据
  python run_weak_auction.py --deploy      # 另外部署到 Cloudflare
  python run_weak_auction.py --dry-run     # 只打印，不写文件

说明：日K无 9:25 竞价明细，实盘「爆量」用东财实时快照的 量比 近似（回测用全天量代理，两者口径不同，见 docs/spec）。
"""
import os
import sys
import json
import argparse
import logging
from datetime import datetime

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
os.environ['NO_PROXY'] = '*'
os.environ['no_proxy'] = '*'
for _k in ('HTTP_PROXY', 'HTTPS_PROXY', 'http_proxy', 'https_proxy', 'ALL_PROXY', 'all_proxy'):
    os.environ.pop(_k, None)

try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

import numpy as np

FRONT_DIR = '/Users/a1-6/code/LMStocker_front'
log = logging.getLogger('auction')


def setup_logging():
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s',
                        handlers=[logging.StreamHandler(sys.stdout)])


def _spot_snapshot():
    """9:25 全市场快照：调用一次东财 stock_zh_a_spot_em（有频率限制，失败重试 3 次）。"""
    import akshare as ak
    import time
    for i in range(3):
        try:
            df = ak.stock_zh_a_spot_em()
            if df is not None and not df.empty:
                return df
        except Exception as e:
            log.warning('快照第 %d 次失败: %s', i + 1, str(e)[:120])
            time.sleep(5)
    return None


def main():
    setup_logging()
    ap = argparse.ArgumentParser()
    ap.add_argument('--universe', default='main_board')
    ap.add_argument('--out', default=FRONT_DIR)
    ap.add_argument('--deploy', action='store_true')
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--history-count', type=int, default=320)
    args = ap.parse_args()

    from front.build_site import load_universe, load_history, load_benchmark
    from front.charts import kline_payload
    from src.analysis.strategies.weak_to_strong.config import WeakToStrongConfig
    from src.analysis.strategies.weak_to_strong.signal import (
        _limit_up_flags, _count_limit_up, limit_up_pct_for_code)
    from src.analysis.strategies.weak_to_strong.strategy import WeakToStrongStrategy

    cfg = WeakToStrongConfig()
    recs = load_universe(args.universe)
    codes = [r['code'] for r in recs]
    code2name = {r['code']: r['name'] for r in recs}
    log.info('股票池 %d 只', len(codes))
    hist_map = load_history(codes, count=args.history_count)
    log.info('日K缓存: %d 只', len(hist_map))

    # 1) 用日K历史预筛：前期强 + 昨日绿线
    pre = []
    for c in codes:
        h = hist_map.get(c)
        if h is None:
            continue
        closes = np.asarray(h.closes, dtype=float)
        opens = np.asarray(h.opens, dtype=float)
        n = len(closes)
        if n < cfg.min_history_days:
            continue
        flags = _limit_up_flags(c, closes)
        c5 = _count_limit_up(flags, n - 1, cfg.win1_days)
        c10 = _count_limit_up(flags, n - 1, cfg.win2_days)
        if not ((c5 >= cfg.win1_min) or (c10 >= cfg.win2_min)):
            continue
        if cfg.require_green_y and not (closes[-1] < opens[-1]):
            continue
        pre.append((c, c5, c10))
    log.info('前期强 + 昨日绿线 预筛: %d 只', len(pre))
    if not pre:
        log.info('无候选')
        return 0

    # 2) 9:25 实时快照
    df = _spot_snapshot()
    if df is None:
        log.error('实时快照获取失败（东财限流？）；本次不写前端')
        return 1
    spot = {}
    for _, r in df.iterrows():
        code = str(r.get('代码', '')).zfill(6)
        if not code:
            continue
        def g(k):
            try:
                v = r.get(k)
                return None if v is None or v == '' else float(v)
            except Exception:
                return None
        spot[code] = {'name': str(r.get('名称', '')), 'price': g('最新价'),
                      'open': g('今开'), 'prev_close': g('昨收'),
                      'vol_ratio': g('量比'), 'volume': g('成交量')}

    picks = []
    for c, c5, c10 in pre:
        s = spot.get(c)
        if not s or s['open'] is None or not s['prev_close']:
            continue
        open_up = (s['open'] / s['prev_close'] - 1.0) * 100.0
        if open_up < cfg.open_up_pct:
            continue
        if cfg.exclude_yiziban and open_up >= limit_up_pct_for_code(c):
            continue
        vr = s.get('vol_ratio')
        if vr is None:
            continue
        if vr < cfg.vol_ratio:
            continue
        picks.append({
            'code': c, 'name': s['name'] or code2name.get(c, ''),
            'open': s['open'], 'prev_close': s['prev_close'],
            'open_up_pct': round(open_up, 2), 'vol_ratio': round(vr, 2),
            'c5': c5, 'c10': c10, 'price': s.get('price') or s['open'],
        })
    picks.sort(key=lambda x: (-x['c10'], -x['open_up_pct']))
    log.info('竞价信号 %d 只', len(picks))

    today = datetime.now().strftime('%Y-%m-%d')
    # 3) 构造 selection payload
    stocks = []
    for i, p in enumerate(picks):
        h = hist_map.get(p['code'])
        kp = kline_payload(h, days=120) if h is not None else None
        if kp:
            # 追加今日竞价一根（open=竞价价，volume=快照成交量）
            kp = dict(kp)
            kp['dates'] = list(kp['dates']) + [today]
            kp['open'] = list(kp['open']) + [round(p['open'], 3)]
            kp['high'] = list(kp['high']) + [round(p.get('price') or p['open'], 3)]
            kp['low'] = list(kp['low']) + [round(p['open'], 3)]
            kp['close'] = list(kp['close']) + [round(p.get('price') or p['open'], 3)]
            kp['volume'] = list(kp['volume']) + [None]
        stocks.append({
            'rank': i + 1, 'code': p['code'], 'name': p['name'],
            'price': round(float(p['open']), 2), 'score': float(p['c10']),
            'detail': '弱转强(竞价): 高开+%.2f%% 量比%.2fx 近5日涨停%d次/近10日%d次' % (
                p['open_up_pct'], p['vol_ratio'], p['c5'], p['c10']),
            'values': {
                'limit_up_5d': float(p['c5']), 'limit_up_10d': float(p['c10']),
                'open_up_pct': p['open_up_pct'], 'vol_ratio': p['vol_ratio'],
                'y_close': float(p['prev_close']),
            },
            'kline': kp, 'intraday': [],
            'marks': [{'date': today, 'label': '竞价信号', 'kind': 'signal'}],
            'lines': [{'label': '昨日收盘', 'value': round(float(p['prev_close']), 3)}],
        })

    bench_closes, bench_dates = load_benchmark('csi300', count=args.history_count)
    bench = None
    if bench_dates and bench_closes is not None:
        n = 120
        bench = {'name': '沪深300', 'dates': [str(x) for x in bench_dates[-n:]],
                 'close': [round(float(x), 3) for x in bench_closes[-n:]]}

    sel = {
        'strategy': 'weak_to_strong', 'display': '弱转强(竞价)',
        'scan_date': today, 'count': len(stocks), 'stocks': stocks,
        'kind': 'selection', 'benchmark': bench,
        'note': '9:25 集合竞价实时选股（量比来自东财实时快照；回测口径为当日全天量近似）',
        'generated_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
    }
    if args.dry_run:
        print(json.dumps({'scan_date': today, 'count': len(stocks),
                          'stocks': [{'code': s['code'], 'name': s['name'],
                                      'detail': s['detail']} for s in stocks]}, ensure_ascii=False, indent=1))
        return 0

    sdir = os.path.join(args.out, 'data', 'weak_to_strong')
    hdir = os.path.join(sdir, 'history')
    os.makedirs(hdir, exist_ok=True)
    with open(os.path.join(sdir, 'selection.json'), 'w', encoding='utf-8') as f:
        json.dump(sel, f, ensure_ascii=False)
    with open(os.path.join(hdir, today + '.json'), 'w', encoding='utf-8') as f:
        json.dump(sel, f, ensure_ascii=False)

    # 更新 site.json 元信息 + changes.json
    site_path = os.path.join(args.out, 'data', 'site.json')
    try:
        site = json.load(open(site_path, encoding='utf-8'))
    except Exception:
        site = {'strategies': []}
    hist_dates = sorted([f[:-5] for f in os.listdir(hdir) if f.endswith('.json')], reverse=True)
    for s in site.get('strategies', []):
        if s.get('name') == 'weak_to_strong':
            s['selection_count'] = len(stocks)
            s['selection_date'] = today
            s['history_dates'] = hist_dates[:10]
            s['history_total'] = len(hist_dates)
    with open(site_path, 'w', encoding='utf-8') as f:
        json.dump(site, f, ensure_ascii=False, indent=1)
    last_n = hist_dates[:10]
    matrix = {}
    for d in last_n:
        try:
            hd = json.load(open(os.path.join(hdir, d + '.json'), encoding='utf-8'))
        except Exception:
            continue
        for st in (hd.get('stocks') or []):
            c = str(st.get('code', '')).zfill(6)
            rec = matrix.setdefault(c, {'code': c, 'name': st.get('name', ''), 'hits': {}})
            rec['hits'][d] = 1
    codes_sorted = sorted(matrix.values(), key=lambda x: (-len(x['hits']), x['code']))
    with open(os.path.join(sdir, 'changes.json'), 'w', encoding='utf-8') as f:
        json.dump({'dates': last_n, 'codes': codes_sorted[:200]}, f, ensure_ascii=False)
    log.info('已写入 %s（%d 只）', sdir, len(stocks))

    if args.deploy:
        import subprocess
        r = subprocess.run(['npx', 'wrangler', 'deploy'], cwd=args.out,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        log.info('部署: %s', (r.stdout or '').strip().splitlines()[-1] if r.stdout else '')
    return 0


if __name__ == '__main__':
    sys.exit(main() or 0)
