"""把腾讯报价中的流通股本估值按实际报价日留档。仅持久化股本，不把盘中行情当收盘。"""
import logging
import math
import time

import requests

from config.stock_universe import symbol_for_code
from .minute_archive import archive


def parse(line, day, wanted):
    parts=line.split('~')
    if len(parts)<46 or parts[2] not in wanted:
        return None
    code,clock=parts[2],parts[30]
    if len(clock)!=14 or not clock.isdigit() or clock[:8]!=day.replace('-','') or clock[8:]<'092500':
        return None
    try:
        price,hands,rate,cap,total=(float(parts[i]) for i in (3,6,38,44,45))
    except ValueError:
        return None
    if not all(map(math.isfinite,(price,hands,rate,cap,total))) or min(price,hands,cap,total)<=0 or cap>total+.01:
        return None
    shares=cap*1e8/price
    implied=hands*10000/shares
    if rate<0 or abs(implied-rate)>max(.025,rate*.015):
        return None
    return code,day,clock,shares,rate,cap,price


def collect(codes,day):
    total=0
    with archive() as db:
        db.execute("""CREATE TABLE IF NOT EXISTS float_snapshot(
          symbol TEXT, day TEXT, clock TEXT, shares REAL, turnover REAL, cap REAL, price REAL,
          PRIMARY KEY(symbol,day)) WITHOUT ROWID""")
        for start in range(0,len(codes),80):
            batch=codes[start:start+80]
            url='https://qt.gtimg.cn/q='+','.join(map(symbol_for_code,batch))
            try:
                response=requests.get(url,timeout=(4,8))
                response.raise_for_status()
            except requests.RequestException as exc:
                logging.warning('流通盘快照跳过一批 %s',type(exc).__name__)
                continue
            text=response.content.decode('gbk',errors='replace')
            rows=[r for line in text.splitlines() if (r:=parse(line,day,batch))]
            with db:
                db.executemany("""INSERT INTO float_snapshot VALUES(?,?,?,?,?,?,?)
                  ON CONFLICT(symbol,day) DO UPDATE SET clock=excluded.clock,shares=excluded.shares,
                  turnover=excluded.turnover,cap=excluded.cap,price=excluded.price
                  WHERE excluded.clock>float_snapshot.clock""",rows)
            total+=len(rows)
            time.sleep(.22)
    print(day,'有效流通股本报价',total,'/',len(codes),flush=True)
    return total


def shares_before(db,code,until):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='float_snapshot'").fetchone():
        return []
    return list(db.execute("SELECT day,shares FROM float_snapshot WHERE symbol=? AND day<=? ORDER BY day DESC LIMIT 100",
                           (code,until)))
