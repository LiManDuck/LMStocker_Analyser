#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""底部爆量涨停首板(震荡埋伏) 策略 —— 选股 / 事后连板分析。

用法：
  # 当日选股（当前处于震荡埋伏期的票）
  python run_bottom_volume_recall.py --mode select --universe main_board

  # 历史事后分析（选了之后有没有启动连板，用于迭代参数）
  python run_bottom_volume_recall.py --mode analyze --universe main_board --horizon 30
"""
import os
import sys
import json
import argparse
import logging
from datetime import datetime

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
from config.stock_universe import get_strategy_stocks
from src.data.history_fetcher import fetch_deep_history_sync
from src.analysis.strategies.bottom_volume_board.config import BottomVolumeConfig
from src.analysis.strategies.bottom_volume_board.signal import find_signals
from src.analysis.strategies.bottom_volume_board.analyze import analyze_code, summarize


def main():
    os.makedirs(os.path.dirname(LOG_CONFIG['file']), exist_ok=True)
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s',
                        handlers=[logging.StreamHandler(sys.stdout)])
    ap = argparse.ArgumentParser()
    ap.add_argument('--universe', default='main_board')
    ap.add_argument('--mode', default='analyze', choices=['select', 'analyze'])
    ap.add_argument('--horizon', type=int, default=30)
    ap.add_argument('--limit', type=int, default=None)
    ap.add_argument('--history-count', type=int, default=800)
    ap.add_argument('--price-max', type=float, default=50.0)
    ap.add_argument('--vol-mult', type=float, default=2.0)
    ap.add_argument('--out', default='src/analysis/strategies/bottom_volume_board/recall_answer')
    args = ap.parse_args()

    cfg = BottomVolumeConfig(price_max=args.price_max, vol_mult=args.vol_mult)
    recs = get_strategy_stocks([args.universe], as_dataframe=False)
    codes = [r['code'] for r in recs]
    code2name = {r['code']: r['name'] for r in recs}
    if args.limit:
        codes = codes[:args.limit]
    logging.info('股票池: %d 只', len(codes))
    hm = fetch_deep_history_sync(codes, max_concurrent=20, count=args.history_count)
    logging.info('深历史: %d 只', len(hm))

    os.makedirs(args.out, exist_ok=True)
    if args.mode == 'select':
        sel = []
        for code, h in hm.items():
            sigs = find_signals(code, h, cfg, restrict_recent=True)
            if sigs:
                s = max(sigs, key=lambda x: x.score)
                sel.append({'code': code, 'name': code2name.get(code, ''), **s.values})
        sel.sort(key=lambda x: x['vol_ratio'], reverse=True)
        out = {'generated_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'), 'count': len(sel),
               'config': cfg.to_dict(), 'stocks': sel}
        with open(os.path.join(args.out, 'selection.json'), 'w', encoding='utf-8') as f:
            json.dump(out, f, ensure_ascii=False, indent=1)
        print('\n[OK] 当日选股 %d 只 -> %s/selection.json' % (len(sel), args.out))
        for s in sel[:20]:
            print('  %s %s 首板%s 量比%.1f 维持%.1f 后%d日 涨%.1f%% 现价%.2f' % (
                s['code'], s['name'], s['board_date'], s['vol_ratio'], s['sustain_ratio'],
                s['days_after'], s['gain_since_board'], s['price']))
        return 0

    # analyze：全部历史信号 + 后续连板
    all_recs = []
    for code, h in hm.items():
        rs = analyze_code(code, h, cfg, horizon=args.horizon)
        for r in rs:
            r['name'] = code2name.get(code, '')
        all_recs.extend(rs)
    summ = summarize(all_recs)
    out = {'generated_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
           'horizon': args.horizon, 'config': cfg.to_dict(), 'summary': summ,
           'records': sorted(all_recs, key=lambda x: x['signal_date'], reverse=True)}
    with open(os.path.join(args.out, 'analyze_%s_h%d.json' % (args.universe, args.horizon)), 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, indent=1)

    print('\n' + '=' * 96)
    print('底部爆量首板 事后连板分析（horizon=%d, 量比>=%.1f, 价<%.0f）' % (args.horizon, args.vol_mult, args.price_max))
    print('-' * 96)
    if summ.get('n', 0) == 0:
        print('无信号')
    else:
        print('信号 %d | 启动连板 %d (连板率 %.1f%%) | 总平均 %+.2f%% 中位 %+.2f%% | 连板时平均 %+.2f%% 平均%.1f板 | 止损 %d' % (
            summ['n'], summ['hit_lianban'], summ['hit_rate'], summ['avg_ret'], summ['median_ret'],
            summ['avg_ret_when_hit'], summ['avg_boards'], summ['stop_loss_n']))
    print('=' * 96)
    hits = [r for r in all_recs if r.get('hit_lianban')]
    if hits:
        print('\n启动连板的样本（前15）:')
        for r in sorted(hits, key=lambda x: x['ret_pct'], reverse=True)[:15]:
            print('  %s %s 信号%s -> 连板%s %d板 收益%+.2f%%' % (
                r['code'], r['name'], r['signal_date'], r['lianban_start_date'], r['lianban_boards'], r['ret_pct']))
    print('[OK] 明细 -> %s/analyze_%s_h%d.json' % (args.out, args.universe, args.horizon))
    return 0


if __name__ == '__main__':
    sys.exit(main() or 0)
