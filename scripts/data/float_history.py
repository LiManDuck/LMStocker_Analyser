"""冻结普通主板未复权日线、成交股数与实际换手率，供分时信号和涨停事件复核。"""
import hashlib
import zlib

import numpy as np

from scripts.data.prepare_history import CACHE, SHA, tables
from src.data.minute_archive import DAILY_SOURCE
from src.data.minute_archive import archive


def main():
    if SHA != DAILY_SOURCE:
        raise ValueError('请同步历史日线源指纹')
    path = CACHE/'sources/raw.tar'
    with path.open('rb') as f:
        if hashlib.file_digest(f,'sha256').hexdigest()!=SHA:
            raise ValueError('历史日线源指纹不符')
    count = rows = 0
    with archive() as db, db:
        db.execute('''CREATE TABLE IF NOT EXISTS daily_float(
                   symbol TEXT, source TEXT, body BLOB, PRIMARY KEY(symbol,source)) WITHOUT ROWID''')
        for code,frame in tables(path,r'raw/bars_daily/CN_(?:SSE|SZSE)_((?:60|00)\d{4})\.parquet'):
            frame = frame[frame.date>='2023-05-01'].sort_values('date')
            if frame.empty:
                continue
            data = frame[['open','high','low','close','volume','preclose','turn','isST','tradestatus','adjustflag']].replace('',np.nan).astype(float)
            if frame.date.duplicated().any() or (data.adjustflag.dropna()!=3).any():
                raise ValueError('复权或日期异常 '+code)
            stamp = frame.date.str.replace('-','',regex=False).astype(int)
            blob = np.column_stack((stamp,data.values)).astype('<f8').tobytes()
            db.execute('INSERT OR REPLACE INTO daily_float VALUES(?,?,?)',(code,SHA,zlib.compress(blob,3)))
            count+=1
            rows+=len(data)
        print('普通主板日线',count,rows,flush=True)


if __name__ == "__main__":
    import argparse
    argparse.ArgumentParser(description=__doc__).parse_args()
    main()
