#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""底部爆量首板策略 —— 参数迭代扫描（找最优过滤组合）。"""
import os, sys, json, itertools, logging
os.environ['NO_PROXY'] = '*'
os.environ['no_proxy'] = '*'
for _k in ('HTTP_PROXY','HTTPS_PROXY','http_proxy','https_proxy','ALL_PROXY','all_proxy'):
    os.environ.pop(_k, None)

from config.config import LOG_CONFIG
from config.stock_universe import get_strategy_stocks
from src.data.history_fetcher import fetch_deep_history_sync
from src.analysis.strategies.bottom_volume_board.config import BottomVolumeConfig
from src.analysis.strategies.bottom_volume_board.analyze import analyze_code, summarize


def main():
    logging.basicConfig(level=logging.WARNING)
    recs = get_strategy_stocks(['main_board'], as_dataframe=False)
    codes = [r['code'] for r in recs]
    code2name = {r['code']: r['name'] for r in recs}
    hm = fetch_deep_history_sync(codes, max_concurrent=20, count=800)
    print('stocks:', len(hm))

    variants = []
    for vm, sus, bp, mg, mda in itertools.product([2.0, 3.0, 4.0], [1.0, 1.5], [0.9, 0.5], [30.0, 15.0], [30, 8]):
        variants.append(dict(vol_mult=vm, vol_sustain=sus, bottom_pos_max=bp, max_gain_pct=mg, max_days_after=mda))

    rows = []
    for cfgd in variants:
        cfg = BottomVolumeConfig(**cfgd)
        all_recs = []
        for code, h in hm.items():
            all_recs.extend(analyze_code(code, h, cfg, horizon=30))
        s = summarize(all_recs)
        s['cfg'] = cfgd
        rows.append(s)

    rows.sort(key=lambda x: (x['hit_rate'], x['avg_ret']), reverse=True)
    print('%-6s %-6s %-6s %-6s %-5s | %5s %5s %8s %8s %8s' % ('volm', 'sus', 'bpos', 'mgain', 'mda', 'n', 'hit%', 'avg', 'med', 'hit_avg'))
    for s in rows[:18]:
        c = s['cfg']
        print('%-6.1f %-6.1f %-6.2f %-6.1f %-5d | %5d %5.1f %+8.2f %+8.2f %+8.2f' % (
            c['vol_mult'], c['vol_sustain'], c['bottom_pos_max'], c['max_gain_pct'], c['max_days_after'],
            s['n'], s['hit_rate'], s['avg_ret'], s['median_ret'], s['avg_ret_when_hit']))
    out = os.path.join('src/analysis/strategies/bottom_volume_board/recall_answer', 'sweep.json')
    with open(out, 'w', encoding='utf-8') as f:
        json.dump(rows, f, ensure_ascii=False, indent=1)
    print('[OK]', out)


if __name__ == "__main__":
    import argparse
    argparse.ArgumentParser(description=__doc__).parse_args()
    main()
