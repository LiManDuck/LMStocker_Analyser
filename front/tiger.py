"""把一次全量 Tiger 研究接到静态站，日更沿用已发布的冻结批次。"""
from collections import Counter
import json
from pathlib import Path
import shutil

from config.stock_universe import is_main_board_code
from src.analysis.factor_report import write_json
from src.data.observations import CACHE
from .study import pack

KEYS = ('tiger_capture', 'tiger_strategy')


def validate(summary, rows):
    """确保分支没有截取前十，且同日同股在合计只占一条。"""
    keys = set()
    primary = Counter()
    for row in rows:
        key, code, day = row['key'], row['code'], row['day']
        if (key not in KEYS or not is_main_board_code(code)
                or row['version'] != summary['versions'][key]
                or not summary['start'] <= day <= summary['end']):
            raise ValueError(f'Tiger 信号不在研究范围 {key} {code} {day}')
        if (day, code, key) in keys:
            raise ValueError(f'Tiger 分支内重复信号 {key} {code} {day}')
        keys.add((day, code, key))
        primary[day, code] += int(row['primary'])
        if row.get('start') and row['start'] <= day:
            raise ValueError('Tiger 禁止信号日买入')
    if any(n != 1 for n in primary.values()):
        raise ValueError('Tiger 总表存在重复或漏计')
    for key in ('all', *KEYS):
        selected = [r for r in rows if (r['primary'] if key == 'all' else r['key'] == key)]
        for year, groups in [('', summary['totals']), *summary['years'].items()]:
            subset = [r for r in selected if r['day'].startswith(year)]
            actual = (len(subset), sum(r['win'] is not None for r in subset),
                      sum(r['win'] is True for r in subset))
            if actual != tuple(groups[key][k] for k in ('signals','n','wins')):
                raise ValueError(f'Tiger 逐笔与汇总不一致 {key} {year} {actual}')


def publish(data_root: Path, run: str, cache=CACHE):
    source = cache/'studies'/run
    dest = data_root/'studies'/run
    marker = dest/'summary.json'
    if marker.exists() and (dest/'rows.bin').exists():
        summary = json.loads(marker.read_text())
    elif (source/'summary.json').is_file():
        summary = json.loads((source/'summary.json').read_text())
        rows = json.loads((source/'rows.json').read_text())
        validate(summary, rows)
        codes = {r['code'] for r in rows + summary.get('examples', [])}
        (dest/'quotes').mkdir(exist_ok=True, parents=True)
        for code in sorted(codes):
            if not is_main_board_code(code):
                raise ValueError('非法股票代码')
            name = code+'.bin'
            shutil.copyfile(source/'quotes'/name, dest/'quotes'/name)
        pack(dest/'rows.bin', rows)
        write_json(marker, summary)
    else:
        return None
    return {k: summary[k] for k in ('run','start','end','versions','totals')}
