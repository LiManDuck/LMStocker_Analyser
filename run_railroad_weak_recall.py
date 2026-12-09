#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""顺向火车轨 走弱卖出回测。

在火车轨信号(5硬条件)基础上，买入(B+1开盘)后不再机械持有 N 日，而是：
  - 走弱卖出：收盘价跌破 20 日线(MA20) 即卖出；
  - 可选：盘中跌破昨收 -stop_pct% 止损；
  - 最长持有 max_hold 交易日。

股票与 ETF 分别测算排序。

用法：
  python run_railroad_weak_recall.py --universe main_board --exit-ma 20 --stop-pct 8 --max-hold 60
"""
import os, sys, json, argparse, logging
import numpy as np

try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass
os.environ['NO_PROXY'] = '*'
os.environ['no_proxy'] = '*'
for _k in ('HTTP_PROXY','HTTPS_PROXY','http_proxy','https_proxy','ALL_PROXY','all_proxy'):
    os.environ.pop(_k, None)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config.config import LOG_CONFIG
from config.stock_universe import get_universe_stocks, ETF_CURATED
from src.data.history_fetcher import fetch_deep_history_sync
from src.analysis.strategies.trailroad_strategy.config import RailroadConfig
from src.analysis.strategies.trailroad_strategy.signal import find_signals
from src.analysis.strategies.trailroad_strategy.rps import compute_rps_matrix, make_rps_lookup


def weak_exit_backtest(history_map, code2name, cfg, rps_lookup, exit_ma=20, stop_pct=8.0, max_hold=60):
    rows = []
    for code, hist in history_map.items():
        try:
            sigs = find_signals(code, hist, cfg, restrict_recent=False, rps_lookup=rps_lookup)
        except Exception:
            sigs = []
        if not sigs:
            continue
        closes = np.asarray(hist.closes, dtype=float)
        opens = np.asarray(hist.opens, dtype=float) if getattr(hist, 'opens', None) is not None else closes.copy()
        lows = np.asarray(hist.lows, dtype=float) if getattr(hist, 'lows', None) is not None else closes.copy()
        dates = list(getattr(hist, 'dates', None) or [])
        n = len(closes)
        for sig in sigs:
            b = sig.signal_index
            bi = b + 1
            if bi >= n:
                continue
            bp = float(opens[bi]) if opens[bi] > 0 else float(closes[bi])
            if bp <= 0:
                continue
            exit_idx = bi
            reason = 'weak'
            for t in range(bi + 1, min(n, bi + max_hold + 1)):
                if stop_pct > 0 and closes[t - 1] > 0 and float(lows[t]) <= closes[t - 1] * (1 - stop_pct / 100.0):
                    exit_idx = t
                    reason = 'stop'
                    break
                if t >= exit_ma:
                    ma = float(np.mean(closes[t - exit_ma:t]))
                    if closes[t] < ma:
                        exit_idx = t
                        reason = 'weak'
                        break
            else:
                exit_idx = min(n - 1, bi + max_hold)
                reason = 'hold_end'
            ret = (closes[exit_idx] / bp - 1.0) * 100.0
            rows.append({
                'code': code, 'name': code2name.get(code, ''),
                'signal_date': sig.signal_date, 'buy_date': dates[bi], 'buy_price': round(bp, 3),
                'exit_date': dates[exit_idx], 'exit_reason': reason, 'holding_days': exit_idx - bi,
                'ret_pct': round(ret, 2), 'score': round(sig.score, 2),
            })
    return rows


def stat(rows):
    if not rows:
        return {'n': 0}
    rets = np.array([r['ret_pct'] for r in rows])
    holds = [r['holding_days'] for r in rows]
    return {
        'n': len(rows),
        'win_rate': round(float(np.mean(rets > 0)) * 100, 1),
        'avg_return_pct': round(float(np.mean(rets)), 2),
        'median_return_pct': round(float(np.median(rets)), 2),
        'max_return_pct': round(float(np.max(rets)), 2),
        'min_return_pct': round(float(np.min(rets)), 2),
        'avg_holding_days': round(float(np.mean(holds)), 1),
        'gt20_pct': round(float(np.mean(rets > 20)) * 100, 1),
    }


def main():
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
    logger = logging.getLogger(__name__)
    ap = argparse.ArgumentParser()
    ap.add_argument('--universe', default='main_board')
    ap.add_argument('--exit-ma', type=int, default=20)
    ap.add_argument('--stop-pct', type=float, default=8.0)
    ap.add_argument('--max-hold', type=int, default=60)
    ap.add_argument('--history-count', type=int, default=800)
    ap.add_argument('--limit', type=int, default=None)
    ap.add_argument('--out', default='src/analysis/strategies/trailroad_strategy/recall_answer/weak_exit')
    args = ap.parse_args()

    cfg = RailroadConfig(enable_turnover_filter=False)

    results = {}
    # 股票
    recs = get_universe_stocks([args.universe], as_dataframe=False)
    codes = [r['code'] for r in recs]
    code2name = {r['code']: r['name'] for r in recs}
    if args.limit:
        codes = codes[:args.limit]
    logger.info('股票池: %d 只', len(codes))
    hm = fetch_deep_history_sync(codes, max_concurrent=20, count=args.history_count)
    logger.info('深历史: %d 只, 算 RPS...', len(hm))
    ad, di, ci, rm = compute_rps_matrix(hm, (cfg.rps_120_days, cfg.rps_250_days))
    lookup = make_rps_lookup(ad, di, ci, rm, (cfg.rps_120_days, cfg.rps_250_days))
    stock_rows = weak_exit_backtest(hm, code2name, cfg, lookup, args.exit_ma, args.stop_pct, args.max_hold)
    results['stock'] = stat(stock_rows)

    # ETF（单独测算）
    etf_codes = [e['code'] for e in ETF_CURATED]
    etf_names = {e['code']: e['name'] for e in ETF_CURATED}
    etf_hm = fetch_deep_history_sync(etf_codes, max_concurrent=20, count=args.history_count)
    ad2, di2, ci2, rm2 = compute_rps_matrix(etf_hm, (cfg.rps_120_days, cfg.rps_250_days))
    lookup2 = make_rps_lookup(ad2, di2, ci2, rm2, (cfg.rps_120_days, cfg.rps_250_days))
    etf_rows = weak_exit_backtest(etf_hm, etf_names, cfg, lookup2, args.exit_ma, args.stop_pct, args.max_hold)
    results['etf'] = stat(etf_rows)

    print('\n' + '=' * 90)
    print('顺向火车轨 走弱卖出回测 (卖出: 收盘跌破MA%d / 止损-%.1f%% / 最长%d日)' % (args.exit_ma, args.stop_pct, args.max_hold))
    print('-' * 90)
    for k, s in results.items():
        if s.get('n', 0) == 0:
            print('%-6s 无信号' % k)
            continue
        print('%-6s 信号%4d  胜率%5.1f%%  平均%+6.2f%%  中位%+6.2f%%  平均持有%4.1f日  超20%%占%4.1f%%' % (
            k, s['n'], s['win_rate'], s['avg_return_pct'], s['median_return_pct'],
            s['avg_holding_days'], s['gt20_pct']))
    print('=' * 90)

    os.makedirs(args.out, exist_ok=True)
    with open(os.path.join(args.out, 'weak_exit_%s_ma%d.json' % (args.universe, args.exit_ma)), 'w', encoding='utf-8') as f:
        json.dump({'config': {'exit_ma': args.exit_ma, 'stop_pct': args.stop_pct, 'max_hold': args.max_hold},
                   'stock': results['stock'], 'etf': results['etf'],
                   'stock_rows': stock_rows, 'etf_rows': etf_rows}, f, ensure_ascii=False, indent=1)
    logger.info('结果已写 %s', args.out)
    return 0


if __name__ == '__main__':
    sys.exit(main() or 0)
