"""沪深300自身 A0–A4 同预热条件复核，不替换原批次个股结果。"""
import argparse
from collections import defaultdict
from contextlib import closing
from pathlib import Path
import sqlite3

import numpy as np

from scripts.study.run_astra_study import performance
from scripts.study.run_factor_study import STUDIES
from src.analysis.astra import Panel, features
from src.analysis.factor_report import PERIODS, write_json
from src.analysis.reliability import block_win


def compare(panel, periods):
    samples = defaultdict(list)
    for i, f in features(panel, stop=len(panel.dates)-6):
        day = panel.dates[i]
        exit_day = panel.dates[i+6]
        if day < '2017' or not np.isfinite(f['slope']):
            continue
        if day >= PERIODS[periods[-1]][1]:
            break
        for p in periods:
            lo, hi = PERIODS[p]
            if lo <= day and exit_day < hi:
                trend, strength, width = f['index']
                ret = (panel.market[i+6,3]/panel.market[i+1,0]-1)*100
                for j, flag in enumerate([True, trend, strength, width, trend and width]):
                    if flag:
                        samples[p,j].append((day, ret))
    result = {}
    for p in periods:
        days = [d for d,_ in samples[p,0]]
        for j in range(5):
            rows = samples[p,j]
            result[f'{p}-A{j}'] = {
                **performance(rows),
                'block95':block_win([{'day':d,'5':[None,r]} for d,r in rows],days),
                'start':rows[0][0] if rows else None,
                'end':rows[-1][0] if rows else None,
            }
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--base', default='main-r2-20261215')
    args = parser.parse_args()
    with closing(sqlite3.connect(f'file:{STUDIES}/{args.base}.sqlite3?mode=ro',uri=True)) as db:
        result = compare(Panel.snapshot(db), ['train','validation','test'])
    result.update(compare(Panel.historical(), ['early']))
    write_json(args.output, result)
