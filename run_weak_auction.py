#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""弱转强(竞价) 实时选股 —— 9:25 集合竞价结束后执行。

数据依赖（本策略专用，全部走腾讯，避开东财盘前 push2 限流）：
  1) 日K历史（腾讯 fqkline 缓存 cache/history_deep/）——「前期涨停次数」「昨日绿线」；
  2) 9:25 实时行情（腾讯 qt.gtimg.cn 批量接口）——「今开」「昨收」（开盘/昨收即 9:25 竞价结果价）；
  3) 首笔量代理（腾讯 day/query 的 09:30 那一根）——「量比 = 今日竞价量 / 前 N 日竞价均量」。

用法：
  python run_weak_auction.py               # 选股并写前端 data（不部署）
  python run_weak_auction.py --deploy      # 写数据后另外部署到 Cloudflare
  python run_weak_auction.py --dry-run     # 只打印，不写文件

时效依赖报价及历史首笔量可用性。早盘成交量和 09:30 首笔量均保留来源，不能保证在连续竞价前完成。
说明：实盘「爆量」用「当日 09:30 竞价量 / 前 N 日竞价均量」；日线独立研究使用昨日成交量，见 docs/spec。
"""
import os
import sys
import json
import argparse
from pathlib import Path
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


import re
from concurrent.futures import ThreadPoolExecutor


def _http_get(url, timeout=8.0):
    """带硬超时的 GET（用 daemon 线程，避免 requests/DNS 在盘前卡住错过 9:30）。"""
    import threading
    import requests
    box = {}

    def _run():
        try:
            box['r'] = requests.get(url, headers={
                'User-Agent': 'Mozilla/5.0', 'Referer': 'https://gu.qq.com/'
            }, timeout=float(timeout))
        except Exception as e:
            box['e'] = e

    t = threading.Thread(target=_run, daemon=True)
    t.start()
    t.join(float(timeout) + 2.0)
    if t.is_alive():
        log.warning('请求超时 %.0fs: %s', timeout + 2.0, url[:80])
        return None
    return box.get('r')


def _tencent_quotes(codes):
    """腾讯批量实时行情：返回 {code: {...}}。字段：现价/昨收/今开/成交量(手)/时间。"""
    import requests
    out = {}
    if not codes:
        return out
    syms = [(('sh' if c.startswith('6') else 'sz') + c) for c in codes]
    headers = {'User-Agent': 'Mozilla/5.0', 'Referer': 'https://gu.qq.com/'}
    for i in range(0, len(syms), 60):
        batch = syms[i:i + 60]
        url = 'https://qt.gtimg.cn/q=' + ','.join(batch)
        r = _http_get(url, timeout=8)
        if r is None:
            log.warning('腾讯批次行情失败/超时: %s', ','.join(batch[:3]) + '...')
            continue
        text = r.content.decode('gbk', errors='replace')
        for m in re.finditer(r'v_(\w+)="([^"]*)"', text):
            parts = m.group(2).split('~')
            if len(parts) < 31:
                continue
            code = m.group(1)[2:]
            def f(idx):
                try:
                    v = parts[idx]
                    return None if v in ('', None) else float(v)
                except Exception:
                    return None
            out[code] = {
                'name': parts[1], 'price': f(3), 'prev_close': f(4), 'open': f(5),
                'volume': f(6), 'time': parts[30],
            }
    return out


def _auction_volumes(code, today_yyyymmdd):
    """腾讯 day/query：返回 {'today': 今日 09:30 竞价量, 'prev': [(日期, 09:30 竞价量), ...]}。

    腾讯 day/query 固定返回最近 5 个交易日（今天 + 前 4 日）；取 09:30 首笔量（手）作代理。
    """
    import requests
    sym = ('sh' if code.startswith('6') else 'sz') + code
    url = 'https://web.ifzq.gtimg.cn/appstock/app/day/query?code=' + sym
    out = {'today': None, 'prev': []}
    try:
        r = _http_get(url, timeout=8)
        if r is None:
            return out
        j = r.json()
        days = (((j.get('data') or {}).get(sym) or {}).get('data') or [])
    except Exception:
        return out
    for d in days:
        ds = str(d.get('date') or '')
        rows = d.get('data') or []
        first = None
        for line in rows:
            sp = str(line).split()
            if len(sp) >= 3 and sp[0] == '0930':
                first = sp
                break
        if first is None:
            continue
        try:
            vol = float(first[2])
        except Exception:
            continue
        if ds == str(today_yyyymmdd):
            out['today'] = vol
        elif ds < str(today_yyyymmdd):
            out['prev'].append((ds, vol))
    out['prev'].sort(key=lambda x: x[0])
    return out


def _auction_ratio_map(candidates, cfg):
    """对 candidates [(code, quote, ...)] 并发取历史竞价量，返回 {code: vr}。"""
    def one(code):
        return code, _auction_volumes(code, _today_bj())
    res = {}
    if not candidates:
        return res
    workers = min(16, max(1, len(candidates)))
    with ThreadPoolExecutor(max_workers=workers) as ex:
        for code, vols in ex.map(one, [c for c in candidates]):
            res[code] = vols
    return res



def _npx_cmd():
    """返回可用的 npx 绝对路径（LaunchAgent 的 PATH 很窄，需显式解析）。"""
    import shutil
    for cand in ('npx',):
        if shutil.which(cand):
            return 'npx'
    import os
    nvm = os.path.expanduser('~/.nvm/versions/node')
    if os.path.isdir(nvm):
        try:
            vers = sorted(os.listdir(nvm), reverse=True)
        except Exception:
            vers = []
        for v in vers:
            p = os.path.join(nvm, v, 'bin', 'npx')
            if os.path.isfile(p):
                return p
    for p in ('/opt/homebrew/bin/npx', '/usr/local/bin/npx'):
        if os.path.isfile(p):
            return p
    return 'npx'

def _today_bj():
    from datetime import datetime as _dt, timedelta, timezone
    return (_dt.now(timezone.utc) + timedelta(hours=8)).strftime('%Y%m%d')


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
    from front import desk
    from config.stock_universe import is_main_board_code
    from src.analysis.factor_report import write_json
    from src.analysis.strategies.weak_to_strong.config import WeakToStrongConfig
    from src.analysis.strategies.weak_to_strong.signal import (
        _limit_up_flags, _count_limit_up, limit_up_pct_for_code)

    cfg = WeakToStrongConfig()
    recs = load_universe(args.universe)
    codes = [r['code'] for r in recs]
    code2name = {r['code']: r['name'] for r in recs}
    log.info('股票池 %d 只', len(codes))
    hist_map = load_history(codes, count=args.history_count)
    log.info('日K缓存: %d 只', len(hist_map))

    today = datetime.strptime(_today_bj(), "%Y%m%d").date().isoformat()
    previous_day = max((h.dates[-1] for h in hist_map.values() if h.dates), default=None)
    if not previous_day or previous_day >= today:
        log.error('竞价需前一收盘日的日线快照，终止以免错用当天数据')
        return 1
    if sum(h.dates[-1] == previous_day for h in hist_map.values()) < .8 * len(codes):
        log.error("上一收盘日覆盖不足，保留已有快照")
        return 1
    # 1) 用日K历史预筛：前期强 + 昨日绿线
    pre = []
    for c in codes:
        h = hist_map.get(c)
        if h is None or not h.dates or h.dates[-1] != previous_day:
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

    # 2) 9:25 实时行情（腾讯批量接口，避免东财盘前快照限流）
    quotes = _tencent_quotes([c for c, _, _ in pre])
    if not quotes:
        log.error('腾讯实时行情获取失败；本次不写前端')
        return 1
    quotes = {c: q for c, q in quotes.items() if q["time"][:8] == _today_bj()
              and q["time"][8:14] >= "092500"}
    if len(quotes) < .8 * len(pre):
        log.error("有效当日报价仅 %d/%d，不覆盖已有记录", len(quotes), len(pre))
        return 1
    pending = []
    for c, c5, c10 in pre:
        q = quotes.get(c)
        if not q or q['open'] is None or not q['prev_close']:
            continue
        open_up = (q['open'] / q['prev_close'] - 1.0) * 100.0
        if open_up < cfg.open_up_pct:
            continue
        if cfg.exclude_yiziban and open_up >= limit_up_pct_for_code(c):
            continue
        pending.append((c, c5, c10, q, open_up))
    log.info('高开候选: %d 只，取历史竞价量 ...', len(pending))

    # 2b) 竞价量比 = 今日 09:30 竞价量 / 前 N 日 09:30 竞价均量（腾讯 day/query）
    av_map = _auction_ratio_map([p[0] for p in pending], cfg)
    picks = []
    observed = 0
    for c, c5, c10, q, open_up in pending:
        info = av_map.get(c) or {}
        previous = dict(info.get("prev") or [])
        dates = hist_map[c].dates[-cfg.vol_avg_days:]
        samples = [previous.get(d.replace("-", "")) for d in dates]
        if not all(samples[-2:]):
            continue
        prev_vols = [v for v in samples if v and v > 0]
        # 优先用 day/query 的今日 09:30 竞价量；9:25 当时该行未生成时用实时行情成交量
        volume_source = '09:30 首笔代理'
        today_vol = info.get('today')
        if not today_vol and q['time'][8:14] < '093000':
            today_vol = q.get('volume')
            volume_source = '盘前快照'
        if today_vol is None or today_vol <= 0 or len(prev_vols) < 2:
            continue
        avg_vol = sum(prev_vols) / len(prev_vols)
        if avg_vol <= 0:
            continue
        observed += 1
        vr = today_vol / avg_vol
        if vr < cfg.vol_ratio:
            continue
        picks.append({
            'code': c, 'name': q['name'] or code2name.get(c, ''),
            'open': q['open'], 'prev_close': q['prev_close'],
            'open_up_pct': round(open_up, 2), 'vol_ratio': round(vr, 2),
            'volume_source': volume_source, 'quote_time': q['time'],
            'auction_volume': round(today_vol, 2), 'prev_auction_avg': round(avg_vol, 2),
            'prev_auction_days': len(prev_vols),
            'c5': c5, 'c10': c10, 'price': q['open'],
        })
    if observed < .8 * len(pending):
        log.error("高开候选的量比覆盖仅 %d/%d，不覆盖已有记录", observed, len(pending))
        return 1
    from src.analysis.research_signals import weak_score
    for pick in picks:
        pick["score"] = weak_score(pick["open_up_pct"], pick["c10"], pick["vol_ratio"])
    picks.sort(key=lambda x: (-x["score"], x["code"]))
    log.info('竞价信号 %d 只（竞价量比≥%.1f，前N日竞价均量样本 %s）', len(picks), cfg.vol_ratio,
             ','.join(str(p['prev_auction_days']) for p in picks[:5]))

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
            'signal_date': today, 'rank': i + 1, 'code': p['code'], 'name': p['name'],
            'price': round(float(p['open']), 2), 'score': p['score'],
            'detail': '弱转强(竞价): 高开+%.2f%% 量比%.2fx 近5日涨停%d次/近10日%d次' % (
                p['open_up_pct'], p['vol_ratio'], p['c5'], p['c10']),
            'values': {
                'volume_source': p['volume_source'], 'quote_time': p['quote_time'],
                'limit_up_5d': float(p['c5']), 'limit_up_10d': float(p['c10']),
                'open_up_pct': p['open_up_pct'], 'vol_ratio': p['vol_ratio'],
                'auction_volume': p.get('auction_volume'),
                'prev_auction_avg': p.get('prev_auction_avg'),
                'prev_auction_days': p.get('prev_auction_days'),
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
        'kind': 'selection', 'benchmark': bench, 'source': 'auction_live', 'version': '竞价 v3',
        'note': (f"腾讯盘前快照或 09:30 首笔量代理。有效报价 {len(quotes)}/{len(pre)}，"
                 f"高开量比覆盖 {observed}/{len(pending)}。量比相对前期首笔均量。"),
        'generated_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
    }
    if args.dry_run:
        print(json.dumps({'scan_date': today, 'count': len(stocks),
                          'stocks': [{'code': s['code'], 'name': s['name'],
                                      'detail': s['detail']} for s in stocks]}, ensure_ascii=False, indent=1))
        return 0

    sdir = Path(args.out)/"data"/"weak_to_strong"
    hdir = sdir/"history"
    site_path = sdir.parent/"site.json"
    site = desk.read(site_path)
    if not any(x.get("name") == "weak_to_strong" for x in site.get("strategies", [])):
        log.error("请先构建含弱转强的站点，保留已有快照")
        return 1
    desk.archive(sdir, sel, today)
    write_json(sdir/"selection.json", sel)
    hist_dates = sorted([f[:-5] for f in os.listdir(hdir) if f.endswith('.json')], reverse=True)
    for s in site.get('strategies', []):
        if s.get('name') == 'weak_to_strong':
            s['selection_count'] = len(stocks)
            s['selection_date'] = today
            s['source'] = sel['source']
            s['version'] = sel['version']
            s['history_dates'] = hist_dates
            s['history_total'] = len(hist_dates)
    last_n = hist_dates[:10]
    matrix = {}
    for d in last_n:
        try:
            hd = json.load(open(os.path.join(hdir, d + '.json'), encoding='utf-8'))
        except Exception:
            continue
        for st in (hd.get('stocks') or []):
            if hd.get('is_historical') or not is_main_board_code(st.get("code")):
                continue
            c = str(st["code"]).zfill(6)
            rec = matrix.setdefault(c, {'code': c, 'name': st.get('name', ''), 'hits': {}})
            rec['hits'][d] = 1
    codes_sorted = sorted(matrix.values(), key=lambda x: (-len(x['hits']), x['code']))
    write_json(sdir/"changes.json", {"dates": last_n, "codes": codes_sorted})
    write_json(site_path, site)
    log.info('已写入 %s（%d 只）', sdir, len(stocks))

    if args.deploy:
        import subprocess
        r = subprocess.run([_npx_cmd(), 'wrangler', 'deploy'], cwd=args.out,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        log.info('部署: %s', (r.stdout or '').strip().splitlines()[-1] if r.stdout else '')
        return r.returncode
    return 0


if __name__ == '__main__':
    sys.exit(main() or 0)
