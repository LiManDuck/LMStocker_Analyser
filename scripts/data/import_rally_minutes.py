"""只为放量急拉回放准备独立的分钟补充库。无 --fetch 时完全离线。"""
import argparse
from collections import Counter
import hashlib
import json
import zlib

from config.stock_universe import get_strategy_stocks
from scripts import ROOT

REVISION = '872912736ee7ff2925d3cb4dc382838877505d9f'
URL = f'https://huggingface.co/datasets/dwjoeikr/cn-ashare-1min/resolve/{REVISION}/data/1m/recent'
FILES = {
    'SH_202611': '0dc9ededd662ca1d4d8597c5ac08cb70ce6f047f421a15fcfefaf113dad27521',
    'SH_202612': '6c7c0b158e011e8af696ee702703a6d42c642a9c7a6bf3192256e7980bd8878a',
    'SZ_202611': '253eca9b787f703a236bfc4a1615dfac5d5bf1d4962aa16015ea7b82d635a46f',
    'SZ_202612': '6ad71e6cd3f46dbf94773568e5dafa52b76f361df900e351b93c491993ecca00',
}
CACHE = ROOT/'cache'/'rapid_source'


def source(key, fetch):
    target = CACHE/f'data_1m_recent_{key}.parquet'
    if fetch and not target.exists():
        import requests
        CACHE.mkdir(parents=True, exist_ok=True)
        temp = target.with_suffix('.tmp')
        with requests.get(URL+'/'+key.replace('_','/')+'.parquet', stream=True, timeout=(10,60)) as r:
            r.raise_for_status()
            with temp.open('wb') as f:
                for chunk in r.iter_content(1024**2):
                    f.write(chunk)
        with temp.open('rb') as f:
            if hashlib.file_digest(f, 'sha256').hexdigest()!=FILES[key]:
                raise ValueError('下载校验失败 '+key)
        temp.replace(target)
    with target.open('rb') as f:
        if hashlib.file_digest(f,'sha256').hexdigest()!=FILES[key]:
            raise ValueError('快照校验失败 '+key)
    return target


def prepare(fetch=False):
    import pyarrow.parquet as pq
    import numpy as np
    from datetime import date
    from src.analysis.strategies.volume_rally import EXTRA, CLOCK
    codes = {r['code'] for r in get_strategy_stocks(as_dataframe=False)}
    EXTRA.mkdir(parents=True,exist_ok=True)
    counts=Counter()
    for key in FILES:
        table=pq.read_table(source(key,fetch),filters=[('date','>=',date(2026,11,30))])
        frame=table.to_pandas()
        frame=frame.loc[frame.symbol.str[2:].isin(codes)].sort_values(['symbol','date','minute'])
        for symbol,rows in frame.groupby('symbol',sort=False):
            code=symbol[2:]
            for day,g in rows.groupby('date',sort=False):
                if len(g)!=241 or g.minute.tolist()!=list(CLOCK):
                    continue
                # 无成交时成交额为零，单一成交价可精确还原。多价缺额不猜测。
                cash=g.value_fen.to_numpy(float,copy=True)
                vol=g.shares.to_numpy(float)
                bad=np.isnan(cash)
                if (bad & (vol>0) & (g.high.to_numpy()!=g.low.to_numpy())).any():
                    continue
                cash[bad]=(vol*g.close.to_numpy())[bad]
                if not np.isfinite(cash+vol).all():
                    continue
                saved={k:g[k].to_list() for k in ('close','high','low','open')}
                saved.update(volume=vol.tolist(),amount=cash.tolist())
                file=EXTRA/str(day)/(code+'.z')
                file.parent.mkdir(parents=True,exist_ok=True)
                payload=zlib.compress(json.dumps(saved,allow_nan=False,separators=(',',':')).encode(),1)
                temp=file.with_suffix('.tmp')
                temp.write_bytes(payload)
                temp.replace(file)
                counts[str(day)]+=1
        print(key,sorted(counts.items()),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fetch',action='store_true')
    prepare(parser.parse_args().fetch)
