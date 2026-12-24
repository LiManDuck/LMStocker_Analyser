"""补充同花顺概念指数日线，按指数代码保存收盘，失败保留旧数据。"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import json
import math
import time
from zoneinfo import ZoneInfo

from src.analysis.factor_report import write_json
from src.data.observations import CACHE

ROOT = CACHE/'market'/'concept_index'


def fetch(pair, day):
    import akshare as ak
    name,code=pair
    path=ROOT/(code+'.json')
    saved=json.loads(path.read_text()) if path.exists() else {}
    closes=saved.get('closes',{})
    if day in closes:
        return 'cached'
    time.sleep(.35)
    try:
        frame=ak.stock_board_concept_index_ths(symbol=name,start_date=f'{int(day[:4])-1}1201',
                                               end_date=day.replace('-',''))
        update={str(d)[:10]:float(c) for d,c in zip(frame['日期'],frame['收盘价'])
                if str(d)[:10]<=day and math.isfinite(float(c)) and float(c)>0}
        if not update:
            return 'empty'
        closes.update(update)
        write_json(path,dict(name=name,code=code,closes=closes))
        return 'ok' if day in closes else 'stale'
    except Exception as exc:
        return type(exc).__name__


def main():
    import akshare as ak
    from collections import Counter
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--workers',type=int,choices=(1,2,3),default=2)
    ap.add_argument('--limit',type=int)
    ap.add_argument('--require-today', action='store_true', help='收盘任务要求目标日覆盖至少 80%')
    args=ap.parse_args()
    now=datetime.now(ZoneInfo('Asia/Shanghai'))
    day=now.date().isoformat()
    if now.strftime('%H%M')<'1505':
        from datetime import timedelta
        day=(now.date()-timedelta(days=1)).isoformat()
    frame=ak.stock_board_concept_name_ths()
    pairs=[(str(r['name']),str(r['code'])) for _,r in frame.iterrows() if str(r['code']).isdigit()]
    if not pairs:
        raise ValueError('概念指数清单为空')
    pairs = pairs[:args.limit]
    stats=Counter()
    with ThreadPoolExecutor(args.workers) as pool:
        for i,state in enumerate(pool.map(lambda p:fetch(p,day),pairs),1):
            stats[state]+=1
            if i%20==0:
                print('指数',i,dict(stats),flush=True)
    fresh = stats['cached'] + stats['ok']
    print(day, '目标日覆盖', fresh, '/', len(pairs), dict(stats), flush=True)
    if args.require_today:
        return 0 if pairs and fresh >= .8 * len(pairs) else 1
    return 0 if fresh + stats['stale'] else 1


if __name__=='__main__':
    raise SystemExit(main())
