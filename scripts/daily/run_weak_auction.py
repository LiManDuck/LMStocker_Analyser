#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""弱转强(竞价) 实时选股 —— 9:25 集合竞价结束后执行。

数据依赖（本策略专用，全部走腾讯，避开东财盘前 push2 限流）：
  1) 日K历史（腾讯 fqkline 缓存 cache/history_deep/）——「前期涨停次数」「昨日绿线」；
  2) 9:25 实时行情（腾讯 qt.gtimg.cn 批量接口）——「今开」「昨收」（开盘/昨收即 9:25 竞价结果价）；
  3) 首笔量代理（腾讯 day/query 的 09:30 那一根）——「量比 = 当前盘前量或今日首笔量 / 前 N 日首笔均量」。

用法：
  python -m scripts.daily.run_weak_auction               # 选股并写前端 data（不部署）
  python -m scripts.daily.run_weak_auction --deploy --email  # 写入后发竞价名单并部署
  python -m scripts.daily.run_weak_auction --dry-run     # 只打印，不写文件

时效依赖报价及历史首笔量可用性。早盘成交量和 09:30 首笔量均保留来源，不能保证在连续竞价前完成。
按首次有效报价的时间选择量源。日线独立研究使用昨日成交量，见 docs/spec。
"""
import os
import sys
import json
import argparse
from pathlib import Path
import logging
from datetime import date, datetime, timedelta

from scripts.daily.publish_site import FRONT_DIR, deploy
os.environ['NO_PROXY'] = '*'
os.environ['no_proxy'] = '*'
for _k in ('HTTP_PROXY', 'HTTPS_PROXY', 'http_proxy', 'https_proxy', 'ALL_PROXY', 'all_proxy'):
    os.environ.pop(_k, None)

try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

import numpy as np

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
    out = {}
    if not codes:
        return out
    syms = [(('sh' if c.startswith('6') else 'sz') + c) for c in codes]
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
                    number = float(v)
                    return number if np.isfinite(number) else None
                except Exception:
                    return None
            out[code] = {
                'name': parts[1], 'price': f(3), 'prev_close': f(4), 'open': f(5),
                'volume': f(6), 'time': parts[30],
            }
    return out


def _auction_volumes(code, today_yyyymmdd):
    """腾讯 day/query 返回今日与之前的 09:30 首笔量代理。

    腾讯 day/query 固定返回最近 5 个交易日（今天 + 前 4 日）；取 09:30 首笔量（手）作代理。
    """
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
            if not np.isfinite(vol) or vol <= 0:
                continue
        except Exception:
            continue
        if ds == str(today_yyyymmdd):
            out['today'] = vol
        elif ds < str(today_yyyymmdd):
            out['prev'].append((ds, vol))
    out['prev'].sort(key=lambda x: x[0])
    return out


def _auction_ratio_map(candidates, cfg):
    """按代码并行取回当日与历史首笔量。"""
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



def _today_bj():
    from datetime import datetime as _dt, timedelta, timezone
    return (_dt.now(timezone.utc) + timedelta(hours=8)).strftime('%Y%m%d')


def expected_previous_day(today, cached_day):
    """连续工作日或跨周末直接验日期，有工作日缺口时另查沪深 300 最近收盘。"""
    prior = date.fromisoformat(today) - timedelta(days=1)
    while prior.weekday() >= 5:
        prior -= timedelta(days=1)
    if cached_day == prior.isoformat():
        return cached_day

    # 个股和基准日线可能同步停在旧日，不能仅凭两份本地缓存判断长假。
    response = _http_get('https://web.ifzq.gtimg.cn/appstock/app/day/query?code=sh000300')
    if response is None or not response.ok:
        return None
    try:
        sessions = response.json()['data']['sh000300']['data']
        last = max((s for s in sessions if s['date'] < today.replace('-', '')),
                   key=lambda s: s['date'], default=None)
        if not last or not last['data'] or not last['data'][-1].startswith('1500 '):
            return None
        return datetime.strptime(last['date'], '%Y%m%d').date().isoformat()
    except (KeyError, AttributeError, TypeError, ValueError):
        return None


def main():
    setup_logging()
    ap = argparse.ArgumentParser()
    ap.add_argument('--universe', default='main_board')
    ap.add_argument('--out', default=FRONT_DIR)
    ap.add_argument('--deploy', action='store_true')
    ap.add_argument('--email', action='store_true', help='写入有效竞价结果后发信，零命中也通知')
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--history-count', type=int, default=800)
    args = ap.parse_args()

    from front.build_site import load_universe, load_benchmark
    from config.stock_universe import symbol_for_code
    from src.data.history_fetcher import local_history
    from src.data.observations import database
    from front.charts import kline_payload
    from front import desk
    from src.analysis.factor_report import write_json
    from src.analysis.strategies.weak_to_strong.config import WeakToStrongConfig
    from src.analysis.strategies.weak_to_strong.signal import (
        _limit_up_flags, _count_limit_up, limit_up_pct_for_code)

    cfg = WeakToStrongConfig()
    recs = load_universe(args.universe)
    codes = [r['code'] for r in recs]
    code2name = {r['code']: r['name'] for r in recs}
    log.info('股票池 %d 只', len(codes))
    hist_map = {c:h for c in codes if (h:=local_history(symbol_for_code(c),args.history_count))}
    log.info('日K缓存: %d 只', len(hist_map))

    today = datetime.strptime(_today_bj(), "%Y%m%d").date().isoformat()
    previous_day = max((h.dates[-1] for h in hist_map.values() if h.dates), default=None)
    if not previous_day or previous_day >= today:
        log.error('竞价需前一收盘日的日线快照，终止以免错用当天数据')
        return 1
    expected = expected_previous_day(today, previous_day)
    bench_closes, bench_dates = load_benchmark('csi300', count=args.history_count, offline=True)
    bench_day = bench_dates[-1] if bench_dates else None
    if not expected or previous_day != expected or bench_day != expected:
        log.error('昨收日核验失败，应为 %s，个股 %s，基准 %s。保留原名单，不发布',
                  expected or '无法确认', previous_day, bench_day)
        return 1
    log.info('竞价日 %s，已核对主板与沪深 300 昨收日 %s', today, expected)
    if sum(bool(h.dates) and h.dates[-1] == previous_day for h in hist_map.values()) < .8 * len(codes):
        log.error("上一收盘日覆盖不足，保留已有快照")
        return 1
    # 1) 用日K历史预筛：前期强 + 昨日绿线
    pre = []
    strong = 0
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
        strong += 1
        if cfg.require_green_y and not (closes[-1] < opens[-1]):
            continue
        pre.append((c, c5, c10))
    log.info('前期强 + 昨日绿线 预筛: %d 只', len(pre))
    # 仅凭预筛为空不能确认今天开市，另查一只主板报价校验日期。
    probe = [c for c, _, _ in pre] or codes[:1]

    # 2) 9:25 实时行情（腾讯批量接口，避免东财盘前快照限流）
    import time
    for attempt in range(4):
        quotes = {c:q for c,q in _tencent_quotes(probe).items()
                  if q['time'][:8]==_today_bj() and len(q['time'])>=14 and q['time'][8:14]>='092500'
                  and (q.get('open') or 0)>0 and (q.get('prev_close') or 0)>0}
        if len(quotes)>=.8*len(probe):
            break
        if args.dry_run or not '0925' <= datetime.now().strftime('%H%M') < '0930':
            break
        if attempt<3:
            time.sleep(8)
    if not probe or len(quotes)<.8*len(probe):
        log.error("有效当日报价仅 %d/%d，不覆盖已有记录", len(quotes),len(probe))
        return 1
    if not args.dry_run:
        with database() as db:
            db.executemany("INSERT OR IGNORE INTO auction_open VALUES(?,?,?,?,'snapshot')", [
                (c,today,q['time'][8:14],q['volume']) for c,q in quotes.items()
                if q['time'][8:14]<'093000' and (q.get('volume') or 0)>0])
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
    observed = preopen_count = 0
    for c, c5, c10, q, open_up in pending:
        info = av_map.get(c) or {}
        previous = dict(info.get("prev") or [])
        dates = hist_map[c].dates[-cfg.vol_avg_days:]
        samples = [previous.get(d.replace("-", "")) for d in dates]
        if not all(samples[-2:]):
            continue
        prev_vols = [v for v in samples if v and v > 0]
        # 历史请求可能跨过 09:30。按报价时钟选量源，禁止把随后到达的首笔量写进盘前信号。
        preopen = q['time'][8:14] < '093000'
        volume_source = '盘前快照' if preopen else '09:30 首笔代理'
        today_vol = q.get('volume') if preopen else info.get('today')
        if today_vol is None or today_vol <= 0 or len(prev_vols) < 2:
            continue
        avg_vol = sum(prev_vols) / len(prev_vols)
        if avg_vol <= 0:
            continue
        observed += 1
        preopen_count += int(preopen)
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
            # 追加今日竞价一根（只画竞价价，盘口数量不能作为全天量）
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

    bench = None
    if bench_dates and bench_closes is not None:
        n = 120
        bench = {'name': '沪深300', 'dates': [str(x) for x in bench_dates[-n:]],
                 'close': [round(float(x), 3) for x in bench_closes[-n:]]}

    funnel = dict(pool=len(codes), strong=strong, green=len(pre), quoted=len(quotes) if pre else 0,
                  gap=len(pending), observed=observed, preopen=preopen_count, proxy=observed-preopen_count,
                  passed=len(stocks), min_gap=cfg.open_up_pct, min_ratio=cfg.vol_ratio)
    note = (f"主板 {len(codes)} 只 → 前期强 {strong} → 昨收阴线 {len(pre)} → 有效报价 {funnel['quoted']} "
            f"→ 高开 ≥{cfg.open_up_pct:g}% 且未封板 {len(pending)} → 可算量比 {observed} "
            f"→ 量比 ≥{cfg.vol_ratio:g} 倍 {len(stocks)}。"
            f"盘前快照 {preopen_count}，09:30 首笔代理 {observed-preopen_count}，分母为前期首笔均量。")
    log.info('%s', note)
    sel = {
        'strategy': 'weak_to_strong', 'display': '弱转强(竞价)',
        'scan_date': today, 'count': len(stocks), 'stocks': stocks,
        'expected_previous_day': expected, 'actual_previous_day': previous_day,
        'kind': 'selection', 'benchmark': bench, 'source': 'auction_live', 'version': '竞价 v3',
        'note': note, 'funnel': funnel,
        'generated_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
    }
    if args.dry_run:
        print(json.dumps({'scan_date': today, 'count': len(stocks),
                          'stocks': [{'code': s['code'], 'name': s['name'],
                                      'detail': s['detail']} for s in stocks]}, ensure_ascii=False, indent=1))
        return 0

    sdir = Path(args.out)/"data"/"weak_to_strong"
    site_path = sdir.parent/"site.json"
    site = desk.read(site_path)
    if not any(x.get("name") == "weak_to_strong" for x in site.get("strategies", [])):
        log.error("请先构建含弱转强的站点，保留已有快照")
        return 1
    from config.concepts import classify_boards
    from src.data.observations import board_map
    from src.data.selection_store import store
    with database() as db:
        themes=classify_boards(board_map(db,today))
    for stock in stocks:
        stock.update(themes.get(stock['code'],{}))
    sel['themes']=desk.aggregate(stocks)
    store('weak_to_strong',[(today,'history',sel)])
    desk.archive(sdir, sel, today)
    write_json(sdir/"selection.json", sel)
    hist_dates = desk.track_auction(sdir, sel)
    for s in site.get('strategies', []):
        if s.get('name') == 'weak_to_strong':
            s['selection_count'] = len(stocks)
            s['selection_date'] = today
            s['source'] = sel['source']
            s['version'] = sel['version']
            s['history_dates'] = hist_dates
            s['history_total'] = len(hist_dates)
    site['generated_at'] = sel['generated_at']
    write_json(site_path, site)
    log.info('已写入 %s（%d 只）', sdir, len(stocks))

    # 发本次已落盘的竞价快照，避免部署等待或从站点读到旧的收盘结果。
    mailed = True
    if args.email:
        try:
            from src.notification.daily_digest import send_auction_digest
            mailed = send_auction_digest(sel)
        except Exception:
            log.exception('竞价邮件异常')
            mailed = False
        log.info('竞价邮件%s，%s 共 %d 只', '已提交' if mailed else '发送失败', today, len(stocks))
    published = not args.deploy or deploy(args.out,log)
    return 0 if mailed and published else 1


if __name__ == '__main__':
    sys.exit(main() or 0)
