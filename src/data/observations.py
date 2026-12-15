"""有日期的补充行情。分钟按股票、交易日独立压缩，板块只用于展示。"""
import json
import sqlite3
import zlib
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / "cache"
DB = CACHE / "observations.sqlite3"


@contextmanager
def database(path=DB):
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=30)
    try:
        db.executescript("""
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS bars(
                code TEXT, day TEXT, n INTEGER, body BLOB, PRIMARY KEY(code,day));
            CREATE TABLE IF NOT EXISTS boards(
                code TEXT, day TEXT, industry TEXT, tags TEXT, PRIMARY KEY(code,day));
            CREATE TABLE IF NOT EXISTS auction(
                code TEXT, day TEXT, volume REAL, PRIMARY KEY(code,day));
            CREATE TABLE IF NOT EXISTS auction_open(
                code TEXT, day TEXT, clock TEXT, hands REAL, source TEXT, PRIMARY KEY(code,day,source));
            CREATE INDEX IF NOT EXISTS auction_day ON auction(day,code);
        """)
        with db:
            yield db
    finally:
        db.close()


def save_observations(db, kind, code, data, day):
    if kind == "boards":
        industry, tags = data
        db.execute("INSERT OR REPLACE INTO boards VALUES(?,?,?,?)",
                   (code, day, industry, json.dumps(tags, ensure_ascii=False)))
    elif kind == "auction":
        db.executemany("INSERT OR REPLACE INTO auction VALUES(?,?,?)",
                       [(code, d, v) for d, v in data.items() if v > 0])
    elif kind == "bars":
        for d, bars in data.items():
            n = len(bars["times"])
            if n < 230 or bars["times"][-1] != "1500":
                continue
            blob = zlib.compress(json.dumps(bars, separators=(",", ":"), allow_nan=False).encode())
            db.execute("""INSERT INTO bars VALUES(?,?,?,?) ON CONFLICT(code,day)
                          DO UPDATE SET n=excluded.n,body=excluded.body WHERE excluded.n>=bars.n""",
                       (code, d, n, blob))
    else:
        raise ValueError(kind)


def minute_series(db, code, until=None, recent=None):
    from .minute_fetcher import load_minute_days
    until = until or "9999-12-31"
    days = {d: b for d, b in (load_minute_days(code) or {}).items() if d <= until}
    for day, blob in db.execute(
            "SELECT day,body FROM bars WHERE code=? AND day<=? ORDER BY day DESC LIMIT ?",
            (code, until, recent or -1)):
        days[day] = json.loads(zlib.decompress(blob))
    return {d: days[d] for d in sorted(days)[-(recent or len(days)):]}


def board_map(db, as_of):
    rows = db.execute("""SELECT code,day,industry,tags FROM boards JOIN
                         (SELECT code,max(day) AS day FROM boards WHERE day<=? GROUP BY code)
                         USING(code,day)""", (as_of,))
    return {c: {"as_of": d, "industry": i, "concepts": json.loads(t)} for c, d, i, t in rows}


def auctions(db):
    result = {}
    for code, day, volume in db.execute("SELECT code,day,volume FROM auction"):
        result.setdefault(code, {})[day] = volume
    return result
