"""读取固定公开分钟快照的近期行组，只取沪深主板样本和 510300 指数代理，隔离正式数据。"""
import argparse
import uuid
import hashlib
import io
import json
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from src.data.minute_archive import archive, ingest
import requests

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT/'cache/minute_validation'
STOCK = 'neigezhu/china-a-share-1min-ohlcv/resolve/ba589a11534825044fe5a6b84838f50ba8d8d188/data/stock_1m'
FUND = 'neigezhu/china-etf-1min-ohlcv/resolve/4b7e48c1e8265cc7d25baee55879dd5bbb24f74d/data/etf_1m'


def download(code, host='huggingface.co'):
    import pyarrow.parquet as pq
    dest = WORK/(code+'.parquet')
    if dest.exists():
        return code, 'cached'
    base = FUND if code=='510300' else STOCK
    exchange = 'SZ' if code.startswith('00') else 'SH'
    url = f'https://{host}/datasets/{base}/{exchange}/{code}.parquet'
    for attempt in range(2):
        try:
            r = requests.get(url, headers={'Range':'bytes=-4100000'},timeout=(8,20))
            r.raise_for_status()
            buf = io.BytesIO()
            if r.status_code == 206:
                total = int(r.headers['Content-Range'].split('/')[-1])
                if not 0 < total < 40_000_000:
                    raise ValueError('size')
                buf.seek(total-len(r.content))
            offset = buf.tell()
            buf.write(r.content)
            buf.seek(0)
            src = pq.ParquetFile(buf)
            chosen = []
            for i in range(src.num_row_groups):
                g = src.metadata.row_group(i)
                col = g.column(2)
                if min(col.dictionary_page_offset or col.data_page_offset,col.data_page_offset)>=offset:
                    chosen.append(i)
            if not chosen:
                raise ValueError('short suffix')
            frame = src.read_row_groups(chosen, columns=['timestamp','open','high','low','close','volume']).to_pandas()
            frame = frame[frame.timestamp.between('2023-08-25','2026-08-07',inclusive='left')]
            if frame.empty or not frame.timestamp.is_monotonic_increasing or frame.timestamp.duplicated().any():
                raise ValueError('empty or unordered')
            temp = dest.with_suffix('.'+uuid.uuid4().hex+'.tmp')
            frame.to_parquet(temp,index=False,compression='zstd')
            temp.replace(dest)
            return code, (len(frame),str(frame.timestamp.min()),str(frame.timestamp.max()))
        except (requests.RequestException,ValueError,OSError) as exc:
            error=type(exc).__name__+' '+str(exc).split('http')[0][:50]
            if isinstance(exc,ValueError) or getattr(getattr(exc,'response',None),'status_code',0) in (404,429):
                break
            time.sleep(1+attempt*2)
    return code,'failed '+error


def import_files(codes):
    with archive() as db:
        total = 0
        for c in codes:
            file = WORK/(c+'.parquet')
            if file.exists():
                total += ingest(db,FUND if c=='510300' else STOCK,c,file)
        print('新增入库',total,'行',flush=True)
        print('分钟档案',db.execute('SELECT count(*),sum(rows),min(first_day),max(last_day) FROM instruments').fetchone())


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--import-only',action='store_true')
    ap.add_argument('--reverse',action='store_true')
    ap.add_argument('--mirror',action='store_true',help='改用 hf-mirror.com，相同提交号')
    ap.add_argument('--skip',type=int,default=0)
    ap.add_argument('--count',type=int,default=160)
    args=ap.parse_args()
    WORK.mkdir(exist_ok=True,parents=True)
    with sqlite3.connect(f'file:{ROOT}/cache/studies/main-r2-20261215.sqlite3?mode=ro',uri=True) as db:
        codes=[c for c, in db.execute('SELECT code FROM prices') if c.startswith(('00','60'))]
    codes.sort(key=lambda c:hashlib.sha256(('intraday-v1-'+c).encode()).hexdigest())
    wanted=['510300',*codes[:args.count]]
    if args.import_only:
        import_files(wanted)
        raise SystemExit
    (WORK/'universe.json').write_text(json.dumps(wanted))
    if args.reverse:
        wanted.reverse()
    host = 'hf-mirror.com' if args.mirror else 'huggingface.co'
    with ThreadPoolExecutor(5) as pool:
        for i,(code,status) in enumerate(pool.map(lambda c:download(c,host),wanted[args.skip:])):
            print(i,code,status,flush=True)

    import_files(wanted)
