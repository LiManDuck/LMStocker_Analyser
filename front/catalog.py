"""按策略键、研究批次、版本冻结参数，构建站点时不以当前代码改写旧版。"""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import zlib

from src.analysis.factor_report import write_json
from src.analysis.factor_spec import snapshot
from src.data.observations import CACHE

ARCHIVE=Path(__file__).resolve().parents[1]/'docs/strategies/parameters.json'


def collect(root, supplement=False):
    """只在归档新批次时调用。历史补录与未来批次明确分开。"""
    index={}
    for path in sorted((root/'studies').glob('*/summary.json')):
        data=json.loads(path.read_text())
        if not data.get('params'):
            continue
        for key, tag in data['versions'].items():
            tags=[t for t in data['params'] if t[0]==tag[0]]
            index.setdefault(key,{})[data['run']]={t:data['params'][t] for t in tags}
    for path in sorted((root/'studies').glob('*/*/summary.json')):
        data=json.loads(path.read_text())
        key=path.parent.name
        group={}
        for v in data['versions']:
            params=snapshot(key,v,supplement=supplement)
            if key=='ref_new_stock_drawdown' and supplement:
                params['筛选']['起始根数']=21 if v['tag']=='S1' else 20
            group[v['tag']]=params
        index.setdefault(key,{})[data['run']]=group
    return index


def freeze(root, path=ARCHIVE, *, supplement=False):
    """只追加新批次。已归档键冲突必须换研究编号。"""
    new=collect(root,supplement=supplement)
    archive=json.loads(path.read_text()) if path.exists() else {}
    for key,batches in new.items():
        for run,items in batches.items():
            prev=archive.setdefault(key,{}).get(run)
            if prev is not None:
                if supplement and prev!=items:
                    raise ValueError(f'冻结参数冲突 {key} {run}')
                continue
            archive[key][run]=items
    path.write_text(json.dumps(archive,ensure_ascii=False,indent=2,allow_nan=False)+'\n')


def publish(root, strategies, path=ARCHIVE):
    archive=json.loads(path.read_text()) if path.is_file() else {}
    for item in strategies:
        key=item['name']
        batches={run:versions for run,versions in archive.get(key,{}).items()
                 if (root/'studies'/run/key/'summary.json').is_file()}
        if batches:
            write_json(root/'parameters'/(key+'.json'),batches)
            item['batches']=list(batches)
    for item in strategies:
        if (item.get('research') or {}).get('short'):
            write_market(root,item)


def write_market(root,item,cache=CACHE):
    """三日形态的超额按实际退出日期收盘对照，独立于原始逐笔文件。"""
    run=item['study']
    target=root/'parameters'/(run+'-market.json')
    if not target.exists():
        path=cache/'studies'/(run+'.sqlite3')
        if not path.is_file():
            return
        with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)) as db:
            blob=db.execute("SELECT body FROM prices WHERE code='index'").fetchone()
        if not blob:
            return
        dates,opens,_,_,closes,_=json.loads(zlib.decompress(blob[0]))
        write_json(target,{d:[o,c] for d,o,c in zip(dates,opens,closes) if o>0 and c>0})
    item['exit_benchmark']=target.name


if __name__=='__main__':
    import argparse
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--out',type=Path,default=Path('../LMStocker_front'))
    args=ap.parse_args()
    freeze(args.out/'data')

