#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""tiger 策略 live 选股：用 live 配置(va40+成交额≥3亿)扫全池缓存深历史，
列出最近 recent_days(3) 个交易日内触发 B 信号的股票(次日开盘买入)。"""
import os, sys
from pathlib import Path
root = Path(__file__).resolve().parents[2]
os.chdir(root)
sys.path.insert(0,str(root))
os.environ['NO_PROXY'] = '*'
for _k in ('HTTP_PROXY','HTTPS_PROXY','http_proxy','https_proxy','ALL_PROXY','all_proxy'):
    os.environ.pop(_k, None)
sys.stdout.reconfigure(encoding='utf-8')
import numpy as np
from config.stock_universe import get_strategy_stocks
from src.data.history_fetcher import fetch_deep_history_sync
from src.analysis.strategies.tiger_strategy.strategy import TigerStrategy
from src.analysis.strategies.tiger_strategy.signal import find_signals

s = TigerStrategy(); cfg = s._build_config()
print(f"live 配置: pc={cfg.first_change_pct} va={cfg.volume_avg_days} vm={cfg.volume_mult} "
      f"min_avg_turnover={cfg.min_avg_turnover/1e8:g}亿 recent_days={cfg.recent_days} "
      f"washout={cfg.washout_mode}({cfg.washout_min_drawdown_pct}%) bottom_q={cfg.bottom_quantile}")

records = get_strategy_stocks(['main_board'], include_bj=False, as_dataframe=False)
records = [r for r in records if not str(r['code']).startswith('688')]
name_map = {r['code']: r['name'] for r in records}
codes = [r['code'] for r in records]
print(f"股票池: {len(codes)} 只 (沪深主板)，拉取深历史(缓存)…")
hm = fetch_deep_history_sync(codes, max_concurrent=20)
print(f"深历史: {len(hm)}/{len(codes)} 只成功")

# 数据截至日
last_date = '?'
for h in hm.values():
    if getattr(h, 'dates', None):
        last_date = h.dates[-1]; break
print(f"数据截至: {last_date}  (recent_days={cfg.recent_days} 窗口)")

hits = []
for code, hist in hm.items():
    sigs = find_signals(code, hist, cfg, restrict_recent=True)
    if not sigs:
        continue
    best = max(sigs, key=lambda x: x.score)
    v = best.values
    b_idx = best.signal_index
    closes = np.asarray(hist.closes, dtype=float)
    opens = np.asarray(hist.opens, dtype=float) if getattr(hist,'opens',None) is not None else closes.copy()
    dates = list(getattr(hist,'dates',None) or [])
    n = len(closes)
    last_close = float(closes[-1]) if n else 0.0
    # 买入 = B+1 开盘
    buy_date, buy_price, ret = '', 0.0, None
    if b_idx + 1 < n:
        buy_date = dates[b_idx+1] if b_idx+1 < len(dates) else ''
        buy_price = float(opens[b_idx+1])
        if buy_price > 0:
            ret = (last_close - buy_price) / buy_price * 100.0
    else:
        buy_date = '明日开盘'
    hits.append({
        'code': code, 'name': name_map.get(code,''), 'b_date': best.signal_date,
        'a_date': v.get('a_date'), 'vol_ratio': best.score,
        'a_close': v.get('a_close'), 'b_close': v.get('b_close'),
        'b_chg': v.get('b_change'), 'buy_date': buy_date, 'buy_price': buy_price,
        'last_close': last_close, 'ret': ret,
    })

hits.sort(key=lambda x: x['vol_ratio'], reverse=True)
print(f"\n========== tiger live 命中: {len(hits)} 只 (最近 {cfg.recent_days} 交易日触发 B) ==========")
print(f"{'#':>3} {'代码':<7} {'名称':<12} {'B日(触发)':<12} {'买入日':<12} {'买入价':>8} {'现价':>8} {'浮盈%':>8} {'量比':>6} {'A日':<12}")
for i, h in enumerate(hits, 1):
    ret_s = f"{h['ret']:+.2f}%" if h['ret'] is not None else '   -'
    bp_s = f"{h['buy_price']:.2f}" if h['buy_price']>0 else '-'
    print(f"{i:>3} {h['code']:<7} {h['name'][:12]:<12} {h['b_date']:<12} {h['buy_date']:<12} {bp_s:>8} {h['last_close']:>8.2f} {ret_s:>8} {h['vol_ratio']:>6.2f} {h['a_date']:<12}")
print("="*70)
