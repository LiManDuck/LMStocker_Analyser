"""导入已核实的 09:25 竞价成交量。CSV 三列 ts_code,trade_date,vol，数量单位须显式指定。"""
import argparse
import csv
import math
import re
from datetime import datetime

from src.data.observations import database


def ingest(db, rows, unit):
    if unit not in ('shares','hands'):
        raise ValueError(unit)
    values = {}
    for row in rows:
        m = re.fullmatch(r'(\d{6})\.(SH|SZ|BJ)',row['ts_code'])
        if not m:
            raise ValueError('ts_code 应含交易所后缀')
        d = datetime.strptime(row['trade_date'],'%Y%m%d').date()
        n = float(row['vol'])/(100 if unit=='shares' else 1)
        if not math.isfinite(n) or n<=0 or d>datetime.now().date():
            raise ValueError('无效日期或成交量')
        key = m[1],d.isoformat()
        if values.setdefault(key,n)!=n:
            raise ValueError(f'文件内记录冲突 {key}')
    for (c,d),n in values.items():
        old = db.execute("SELECT hands FROM auction_open WHERE code=? AND day=? AND source='verified'",(c,d)).fetchone()
        if old and old[0]!=n:
            raise ValueError(f'已归档数据冲突 {c} {d}')
        db.execute("INSERT OR IGNORE INTO auction_open VALUES(?,?,'092500',?,'verified')",(c,d,n))
    return len(values)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('csv')
    ap.add_argument('--unit',choices=('shares','hands'),required=True)
    args = ap.parse_args()
    with database() as db, open(args.csv,encoding='utf-8-sig') as f:
        print('校验记录数', ingest(db,csv.DictReader(f),args.unit))
