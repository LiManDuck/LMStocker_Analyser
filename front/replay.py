"""显式回放与真实选股分开保存。日更只滚动观察价格，不触发参考策略。"""
from collections import defaultdict
import gzip
import json

from config.stock_universe import is_main_board_code
from .study import pack


def replayed(directory):
    path=directory/'replay.bin'
    return json.loads(gzip.decompress(path.read_bytes())) if path.exists() else {}


def persist(directory,days,day,version):
    from src.data.selection_store import load,store
    key=directory.name
    current=load(key,'replay')
    old=replayed(directory)
    if old and not current:
        store(key,((d,'replay',r) for d,r in old.items()))
        current=old
    current={d:r for d,r in current.items() if d<day and r.get('version')==version}
    current.update({d:r for d,r in days.items() if d<day})
    store(key,((d,'replay',r) for d,r in current.items()),refresh=True)
    pack(directory/'replay.bin',load(key,'replay'))


def save(directory,days):
    if not days:
        return
    existing=replayed(directory)
    existing.update(days)
    pack(directory/'replay.bin',existing)


def import_study(root,key,summary,calendar,limit,ctx):
    """复用该策略已公开的冻结信号和原排名，不依赖本地研究数据库。"""
    run=summary['run']
    chosen=next(v for v in summary['versions'] if v['tag']==summary['selected'])
    dates=[d for d in calendar if summary['start']<=d<=summary['end']][-limit:]
    if not dates:
        return
    hits=defaultdict(list)
    for year in chosen['years']:
        if year<dates[0][:4] or year>dates[-1][:4]:
            continue
        file=root/'studies'/run/key/(chosen['tag']+'-'+year+'.bin')
        for row in json.loads(gzip.decompress(file.read_bytes())):
            d,c=row['day'],row['code']
            if d<dates[0] or d>dates[-1] or not is_main_board_code(c):
                continue
            h=ctx.history_map.get(c)
            price=float(h.closes[h.dates.index(d)]) if h and d in h.dates else None
            hits[d].append(dict(code=c,name=row.get('name') or ctx.code2name.get(c,''),
                                rank=row['rank'],score=row['score'],signal_date=d,price=price,
                                values=row.get('values',{}),detail=chosen['note']))
    days={}
    for d in dates:
        items=sorted(hits[d],key=lambda s:s['rank'])
        days[d]=dict(strategy=key,version=chosen['tag'],source='frozen',scan_date=d,stocks=items,count=len(items),
                     note=f"取自 {run} 冻结研究，保留原始前十名。属于事后回放，未参与日更选股。")
    save(root/key,days)


def frames(directory,day):
    """一天默认一份，真实同版记录与盘前快照优先，异版原件可手动切回。"""
    snapshots={}
    for path in (directory/'history').glob('????-??-??.json'):
        if path.stem>day:
            continue
        data=json.loads(path.read_text())
        if not data.get('is_historical') and (data.get('scan_date') or path.stem)==path.stem:
            snapshots[path.stem]=data
    replay=replayed(directory)
    for d in sorted(set(snapshots)|set(replay),reverse=True):
        if d>day:
            continue
        recorded=snapshots.get(d)
        calc=replay.get(d)
        # 正式竞价保留原始快照，同日日线另有独立观察入口。
        if recorded and recorded.get('source')=='auction_live':
            yield d,'history',recorded
            daily=directory/'daily'/(d+'.json')
            if daily.exists():
                yield d,'daily',json.loads(daily.read_text())
            elif calc:
                yield d,'replay',calc
        elif calc and (not recorded or recorded.get('version')!=calc['version'] or
                       recorded.get('source') not in ('daily','auction_live')):
            yield d,'replay',calc
            if recorded and (recorded.get('version')!=calc['version'] or recorded.get('source')!='replay'):
                yield d,'history',recorded
        elif recorded:
            yield d,'history',recorded
        # 盘前原件缺失时，允许在收盘名单旁独立查看首笔量模拟，不能顶替主记录。
        if directory.name=='weak_to_strong' and recorded and recorded.get('source')=='daily':
            path=directory/'auction_replay'/(d+'.json')
            if path.is_file():
                proxy=json.loads(path.read_text())
                if (proxy.get('strategy')==directory.name and proxy.get('scan_date')==d
                        and proxy.get('source')=='replay'):
                    yield d,'auction_replay',proxy
