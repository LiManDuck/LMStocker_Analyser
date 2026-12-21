"""仅续算已有选股的后续走势，默认刷新一个自然月。不会重跑筛选或改动原始信号。"""
import argparse
from copy import deepcopy
from datetime import date
import gzip
import json
import logging
from pathlib import Path
from types import SimpleNamespace

from scripts.daily.publish_site import FRONT_DIR,deploy
from config.stock_universe import is_main_board_code,symbol_for_code
from front import desk
from front.build_site import load_benchmark,load_history
from front.study import pack
from src.data.history_fetcher import local_history


def refresh(data,prices,dates,since,opening=False):
    grid={t:i for i,t in enumerate(dates)}
    end=dates[-1]
    if data.get('day','')>end and str(data['day'])[:4].isdigit():
        raise ValueError('报价日期早于原跟踪截止日')
    used=set()
    count=0
    for idx,row in enumerate(data['rows']):
        code,day=row['code'],row['day']
        if day<since or day not in grid or not is_main_board_code(code):
            continue
        h=prices.get(code)
        if not h or day not in h.dates or h.dates[-1]!=end:
            continue
        new=deepcopy(row)
        desk.update_outcome(new,h,dates,grid,end,opening)
        data['rows'][idx]=new
        used.add(code)
        count+=1
    if count:
        data.update(day=end,refresh_from=since)
    return count,used


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--out',type=Path,default=Path(FRONT_DIR))
    ap.add_argument('--offline',action='store_true',help='仅用已同步的本地日线')
    ap.add_argument('--strategies',nargs='+',help='只刷新指定策略名，默认全部已存记录')
    scope=ap.add_mutually_exclusive_group()
    scope.add_argument('--since',type=date.fromisoformat)
    scope.add_argument('--all',action='store_true',help='刷新全部有可用行情的历史')
    ap.add_argument('--deploy',action='store_true')
    args=ap.parse_args()
    root=args.out/'data'
    files={p.parent.name:p for p in root.glob('*/tracking.json')}
    if not files or args.strategies and set(args.strategies)-files.keys():
        ap.error('指定范围缺少跟踪文件')
    datasets={key:desk.read(files[key]) for key in args.strategies or files}
    bench,calendar=load_benchmark(force=not args.offline,offline=args.offline)
    if not calendar:
        raise ValueError('没有交易日历')
    end=calendar[-1]
    since=str(args.since) if args.since else calendar[0] if args.all else desk.month_start(end)
    if since>end:
        ap.error('开始日期晚于最新收盘')
    codes={r['code'] for data in datasets.values() for r in data['rows']
           if since<=r['day']<=end and is_main_board_code(r['code'])}
    print(f'信号日期 {since} 至 {end}，待查 {len(codes)} 只')
    if not codes:
        return
    prices=({c:local_history(symbol_for_code(c),800) for c in codes} if args.offline else
            load_history(sorted(codes),800,force=True))
    current=sum(bool(h and h.dates and h.dates[-1]==end) for h in prices.values())
    if current<.8*len(codes):
        raise ValueError(f'当日报价不完整 {current}/{len(codes)}，保留原记录')
    changes={}
    selected=set()
    for k,data in datasets.items():
        count,used=refresh(data,prices,calendar,since,k=='weak_to_strong')
        if count:
            changes[k]=data
            selected.update(used)
            print(k,count)
    panorama=root/'panorama.bin'
    if panorama.exists():
        view=json.loads(gzip.decompress(panorama.read_bytes()))
        for k,data in changes.items():
            flows=view['flows'].get(k,{})
            for r in data['rows']:
                if r.get('primary',True) and since<=r['day']<=end:
                    for event in flows.get(r['day'],[]):
                        if event[0]==r['code']:
                            event[2]=r.get('latest')
                            event[5:]=[r.get('as_of')]
                            break
        pack(panorama,view)
    desk.write_quotes(root,selected,SimpleNamespace(history_map=prices,bench_dates=calendar,bench_closes=bench))
    for k,data in changes.items():
        desk.write_json(files[k],data)
    if args.deploy and changes and not deploy(str(args.out),logging.getLogger('tracking')):
        raise SystemExit(1)


if __name__=='__main__':
    main()
