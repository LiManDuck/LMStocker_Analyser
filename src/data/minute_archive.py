"""独立的历史分钟档案。原价按日存储，和近期 bars 的行情、复权日线分离。"""
import hashlib
import sqlite3
import zlib
from contextlib import contextmanager

import numpy as np

from .observations import CACHE

DB = CACHE/'minute_history.sqlite3'
FIELDS = ('times','open','high','low','close','volume')


@contextmanager
def archive(path=DB):
    path.parent.mkdir(parents=True,exist_ok=True)
    db = sqlite3.connect(path, timeout=30)
    try:
        db.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS instruments(
            source TEXT, symbol TEXT, digest TEXT, first_day TEXT, last_day TEXT, rows INTEGER,
            PRIMARY KEY(source,symbol));
        CREATE TABLE IF NOT EXISTS minutes(
            source TEXT, symbol TEXT, day TEXT, n INTEGER, body BLOB,
            PRIMARY KEY(source,symbol,day)) WITHOUT ROWID;
        CREATE INDEX IF NOT EXISTS minute_days ON minutes(day,symbol);
        """)
        yield db
    finally:
        db.close()


def ingest(db, source, symbol, file):
    """一个标的一个事务。重导同文件跳过，不用截断下载覆盖更长的历史。"""
    import pandas as pd
    digest = hashlib.sha256(file.read_bytes()).hexdigest()
    old = db.execute('SELECT digest,first_day,last_day,rows FROM instruments WHERE source=? AND symbol=?',
                     (source,symbol)).fetchone()
    if old and old[0]==digest:
        return 0
    frame = pd.read_parquet(file)
    ts = frame.timestamp
    if (frame.empty or ts.isna().any() or ts.duplicated().any() or not ts.is_monotonic_increasing
            or (ts.dt.second!=0).any() or ts.dt.tz is not None):
        raise ValueError(f'{symbol} 时间轴异常')
    day = ts.values.astype('datetime64[D]')
    clock = (ts.dt.hour*100+ts.dt.minute).to_numpy()
    values = np.column_stack((clock,frame[list(FIELDS[1:])].to_numpy())).astype('<f8')
    if not np.isfinite(values).all() or (values[:,1:]<0).any():
        raise ValueError(f'{symbol} 无效行情')
    if old and (str(day[0])>old[1] or str(day[-1])<old[2] or len(day)<old[3]):
        raise ValueError(f'{symbol} 拒绝缩短历史')
    starts = np.r_[0, np.flatnonzero(day[1:]!=day[:-1])+1, len(day)]
    rows = [(source,symbol,str(day[i]),int(j-i),zlib.compress(values[i:j].tobytes(),1))
            for i,j in zip(starts,starts[1:])]
    with db:
        db.executemany('INSERT OR REPLACE INTO minutes VALUES(?,?,?,?,?)',rows)
        db.execute('INSERT OR REPLACE INTO instruments VALUES(?,?,?,?,?,?)',
                   (source,symbol,digest,str(day[0]),str(day[-1]),len(frame)))
    return len(frame)


def historical_minutes(db, source, symbol, first='', last='9999'):
    """返回分钟字典，键为交易日期。原始时钟、未复权 OHLC 和成交股数。"""
    result = {}
    rows = db.execute('SELECT day,n,body FROM minutes WHERE source=? AND symbol=? AND day BETWEEN ? AND ? ORDER BY day',
                      (source,symbol,first,last))
    for day,n,blob in rows:
        data = np.frombuffer(zlib.decompress(blob),dtype='<f8').reshape(n,len(FIELDS))
        result[day] = dict(zip(FIELDS,data.T))
        result[day]['times'] = [str(t).zfill(4) for t in data[:,0].astype(int).tolist()]
    return result

