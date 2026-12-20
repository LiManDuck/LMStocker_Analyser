"""在本地近期库核对 W1 单波过滤。仅统计主板分钟量价，不筛流通盘和板数。"""
import argparse
from collections import Counter, defaultdict
from datetime import date
import json
import sqlite3
import zlib

from config.stock_universe import is_main_board_code
from src.analysis.strategies.offensive_intraday import wave
from src.analysis.strategies.offensive_intraday.short import CONFIGS
from src.data.observations import DB


def audit(db, start, end):
    by_day = defaultdict(Counter)
    rules = CONFIGS['W1'].rules
    for code, day, blob in db.execute(
            'SELECT code,day,body FROM bars WHERE day BETWEEN ? AND ? ORDER BY day,code', (start, end)):
        if not is_main_board_code(code):
            continue
        stats = by_day[day]
        stats['有记录'] += 1
        result = wave.evaluate(wave.candidates(json.loads(zlib.decompress(blob)), rules), rules)
        if result is None:
            continue
        stats['有效股日'] += 1
        stats['达标股日'] += int(result['cnt'] > 0)
        for item in result['waves']:
            stats['候选'] += 1
            failed = item['rejected']
            if failed:
                stats[failed[0]] += 1
                if len(failed) == 1:
                    stats['仅' + failed[0]] += 1
            else:
                stats['通过'] += 1
    return by_day


def report(by_day):
    total = sum(by_day.values(), Counter())
    if not total['有效股日']:
        raise ValueError('指定日期没有可用的主板分钟行情')
    excluded = ['涨幅不足', '整段量能不足', '上涨分钟量占比低', '波内回撤过深', '尾端回吐过多', '确认期回吐过多']
    columns = ['有记录', '有效股日', '候选', *excluded, '通过', '达标股日']
    print('| 日期 | ' + ' | '.join(columns) + ' |')
    print('|---|' + '---:|' * len(columns))
    for day, s in [*by_day.items(), ('合计', total)]:
        if s['候选'] != s['通过'] + sum(s[k] for k in excluded):
            raise ValueError('拒绝原因与规则未对齐')
        print('| ' + day + ' | ' + ' | '.join(str(s[k]) for k in columns) + ' |')
    print()
    print('仅有一项不满足的候选数按表中六项顺序为 ' + '、'.join(str(total['仅'+k]) for k in excluded) + '。')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--start', type=date.fromisoformat, required=True)
    parser.add_argument('--end', type=date.fromisoformat, required=True)
    args = parser.parse_args()
    with sqlite3.connect(f"file:{DB}?mode=ro", uri=True) as conn:
        report(audit(conn, args.start.isoformat(), args.end.isoformat()))
