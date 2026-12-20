"""主策略选股的不可变版本归档。按交易日、来源和参数版本索引，包括确实扫描过的空日。"""
import hashlib
import json
import sqlite3
import zlib
from contextlib import closing

from .observations import CACHE

DB=CACHE/'selections.sqlite3'


def connect(path):
    path.parent.mkdir(parents=True,exist_ok=True)
    db=sqlite3.connect(path,timeout=30)
    db.executescript("""
        PRAGMA journal_mode=WAL;
        PRAGMA foreign_keys=ON;
        CREATE TABLE IF NOT EXISTS frames(
            id INTEGER PRIMARY KEY, strategy TEXT NOT NULL, day TEXT NOT NULL, kind TEXT NOT NULL,
            version TEXT NOT NULL, source TEXT NOT NULL, digest TEXT NOT NULL, count INTEGER NOT NULL,
            active INTEGER DEFAULT 1, body BLOB NOT NULL, created TEXT DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(strategy,day,kind,digest));
        CREATE INDEX IF NOT EXISTS frames_by_version ON frames(strategy,version,day);
        CREATE UNIQUE INDEX IF NOT EXISTS current_frame ON frames(strategy,day,kind) WHERE active=1;
        CREATE TABLE IF NOT EXISTS hits(
            frame INTEGER REFERENCES frames(id), code TEXT NOT NULL, rank INTEGER, score REAL,
            day_rank INTEGER, rolling_rank INTEGER, PRIMARY KEY(frame,code));
        CREATE INDEX IF NOT EXISTS hits_by_code ON hits(code,frame);
    """)
    return db


def store(key,items,path=DB,*,refresh=False):
    """事务切换当前回放；旧版及真实盘前记录均保留。"""
    with closing(connect(path)) as db, db:
        if refresh:
            db.execute("UPDATE frames SET active=0 WHERE strategy=? AND kind='replay'",(key,))
        for d,kind,item in items:
            body={k:v for k,v in item.items() if k not in ('benchmark','generated_at')}
            raw=json.dumps(body,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()
            digest=hashlib.sha256(raw).hexdigest()
            ident=(key,d,kind)
            db.execute('UPDATE frames SET active=0 WHERE strategy=? AND day=? AND kind=? AND active=1',ident)
            current=db.execute('SELECT id FROM frames WHERE strategy=? AND day=? AND kind=? AND digest=?',
                               (*ident,digest)).fetchone()
            if current:
                db.execute('UPDATE frames SET active=1 WHERE id=?',current)
                continue
            stocks=body.get('stocks',[])
            pk=db.execute('''INSERT INTO frames(strategy,day,kind,version,source,digest,count,body)
                            VALUES (?,?,?,?,?,?,?,?)''',
                          (*ident,body.get('version') or '旧版',body.get('source') or 'legacy',digest,
                           len(stocks),zlib.compress(raw))).lastrowid
            db.executemany('INSERT INTO hits VALUES(?,?,?,?,?,?)',
                [(pk,s['code'],s.get('rank',i),s.get('score'),s.get('day_rank'),s.get('rolling_rank'))
                 for i,s in enumerate(stocks,1)])


def load(key,kind,path=DB):
    if not path.exists():
        return {}
    with closing(connect(path)) as db:
        return {d:json.loads(zlib.decompress(raw)) for d,raw in db.execute(
            'SELECT day,body FROM frames WHERE strategy=? AND kind=? AND active=1 ORDER BY day',(key,kind))}

