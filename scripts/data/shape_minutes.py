"""走势回顾的冻结原价面板和按候选股日读取的分钟片段。仅手动研究使用。"""
import hashlib
import io
import json
import threading
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

import numpy as np
import requests

from scripts.data.prepare_history import CACHE, SHA, tables
from src.data.minute_archive import STOCK

PANEL = CACHE / 'shape_daily_v1.npz'
DEST = CACHE / 'shape_minutes'


def prepare():
    """复用公开原价包。独立于从 2016 年开始的复权面板，保留整数股和原始昨收。"""
    archive = CACHE / 'sources/raw.tar'
    with archive.open('rb') as stream:
        if hashlib.file_digest(stream, 'sha256').hexdigest() != SHA:
            raise ValueError('原价数据包校验失败')
    _, index = next(tables(archive, r'raw/index_daily/(sh_000300)\.parquet'))
    index = index.sort_values('date')
    days = index.date.to_numpy(dtype=str)
    if list(days) != sorted(set(days)):
        raise ValueError('交易日历异常')
    calendar = {d:i for i,d in enumerate(days)}
    raw = {}
    for code, frame in tables(archive, r'raw/bars_daily/CN_(?:SSE|SZSE)_((?:60|00)\d{4})\.parquet'):
        if frame.empty:
            continue
        if frame.date.duplicated().any() or code in raw or not frame.code.str.endswith(code).all():
            raise ValueError('日线冲突 ' + code)
        frame = frame[frame.date.isin(calendar)]
        cols = ['open','high','low','close','volume','preclose','isST','tradestatus','adjustflag']
        data = frame[cols].replace('',np.nan).astype(float).values
        if not np.all(data[:,8] == 3):
            raise ValueError('要求原价')
        data[:,[0,1,2,3,5]] = np.rint(data[:,[0,1,2,3,5]] * 100)
        data[~np.isfinite(data).all(axis=1)] = 0
        panel = np.zeros((len(days),8),dtype=np.int64)
        panel[frame.date.map(calendar).to_numpy(dtype=int)] = data[:,:8]
        raw[code] = panel
    codes = sorted(raw)
    temp = PANEL.with_suffix('.tmp.npz')
    np.savez(temp, dates=days, codes=codes, raw=np.stack([raw[c] for c in codes]),
             market=index[['open','close']].to_numpy(dtype=float), digest=SHA)
    temp.replace(PANEL)
    print('日线',len(codes),days[0],days[-1],flush=True)


def _range(url, first, last, stopped):
    """只读取指定字节范围。源返回整包、错位或限流时拒绝混用。"""
    if stopped.is_set():
        raise RuntimeError('暂停')
    with requests.get(url, headers={'Range':f'bytes={first}-{last}'}, timeout=(6,24), stream=True) as r:
        if r.status_code == 429:
            stopped.set()
        r.raise_for_status()
        if r.status_code != 206:
            raise ValueError('未返回分段')
        span, size = r.headers['Content-Range'].removeprefix('bytes ').split('/')
        start, end = map(int,span.split('-'))
        total = int(size)
        if not 0 < total < 40_000_000:
            raise ValueError('长度异常')
        expected = (max(0,total-last),total-1) if first=='' else (first,last)
        if (start,end) != expected or len(r.content) != end-start+1:
            raise ValueError('片段错位')
        return start,total,r.content


def read_days(code, wanted, stopped):
    import pyarrow.compute as pc
    import pyarrow.parquet as pq
    market = 'SZ' if code.startswith('00') else 'SH'
    url = f'https://huggingface.co/datasets/{STOCK}/{market}/{code}.parquet'
    offset,n,tail = _range(url,'',24000,stopped)
    stream = io.BytesIO()
    stream.seek(offset)
    stream.write(tail)
    source = pq.ParquetFile(stream)
    cols = ['timestamp','open','high','low','close','volume']
    if source.schema.names[2:8] != cols:
        raise ValueError('分钟列变化')
    groups = []
    for j in range(source.num_row_groups):
        group = source.metadata.row_group(j)
        stat = group.column(2).statistics
        if not any(str(stat.min)[:10] <= d <= str(stat.max)[:10] for d in wanted):
            continue
        pages = [group.column(k) for k in range(2,8)]
        starts = [min(col.dictionary_page_offset or col.data_page_offset,col.data_page_offset)
                  for col in pages]
        end = max(pos+col.total_compressed_size for pos,col in zip(starts,pages))
        pos,size,chunk = _range(url,min(starts),end-1,stopped)
        if size != n:
            raise ValueError('源长度变化')
        stream.seek(pos)
        stream.write(chunk)
        groups.append(j)
    if not groups:
        return {}
    table = source.read_row_groups(groups,columns=cols)
    found = {}
    for d in sorted(wanted):
        start = datetime.fromisoformat(d)
        stamp = table['timestamp']
        day = table.filter(pc.and_(pc.greater_equal(stamp,start),
                                   pc.less(stamp,start+timedelta(days=1))))
        if day.num_rows:
            found[d] = [[t.hour*100+t.minute,round(o*100),round(h*100),round(l*100),
                         round(c*100),int(v)] for t,o,h,l,c,v in zip(*(day[k].to_pylist() for k in cols))]
    return found


def download(pairs, workers=4):
    wanted = defaultdict(set)
    for code,d1,d2 in pairs:
        wanted[code].update((d1,d2))
    stopped = threading.Event()
    DEST.mkdir(exist_ok=True)
    def one(code):
        path = DEST / (code+'.json')
        saved = json.loads(path.read_text()) if path.exists() else {}
        missing = {d for d in wanted[code] if not saved.get(d)}
        if not missing:
            return 'cached'
        if stopped.is_set():
            return 'paused'
        for attempt in range(2):
            try:
                saved.update(read_days(code,missing,stopped))
                tmp = path.with_suffix('.part')
                tmp.write_text(json.dumps(saved,separators=(',',':')))
                tmp.replace(path)
                return 'ok' if all(saved.get(d) for d in missing) else 'missing'
            except (ValueError,KeyError,OSError,RuntimeError) as exc:
                if attempt or stopped.is_set() or getattr(getattr(exc,'response',None),'status_code',0)==404:
                    return type(exc).__name__
                time.sleep(2)
    stats = Counter()
    with ThreadPoolExecutor(workers) as pool:
        for n,status in enumerate(pool.map(one,sorted(wanted)),1):
            stats[status] += 1
            if n%20==0:
                print(n,'/',len(wanted),dict(stats),flush=True)
    print('完成',dict(stats),flush=True)
