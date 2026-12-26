"""将一次冻结研究导出为按需读取的静态分片。"""
import argparse
from contextlib import closing
import gzip
import json
import sqlite3
import zlib
from pathlib import Path

from src.analysis.factor_report import write_json
from src.data.observations import CACHE


def pack(path, obj):
    body = json.dumps(obj, allow_nan=False, ensure_ascii=False, separators=(",", ":")).encode()
    path.parent.mkdir(exist_ok=True, parents=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(gzip.compress(body, compresslevel=5, mtime=0))
    tmp.replace(path)


def export(run, out, price_run=None):
    root = CACHE / "studies" / run
    out = out / "data" / "studies" / run
    if not (root / "names.json").exists():
        raise ValueError("研究未完成或缺少名称映射")
    with closing(sqlite3.connect(root.parent / (run + ".sqlite3"))) as db:
        if price_run:
            source = out.parent / price_run
            sample = next(source.glob("*/summary.json"), None)
            digest = json.loads(db.execute("SELECT body FROM meta WHERE key='digest'").fetchone()[0])
            if not sample or json.loads(sample.read_text())["digest"] != digest:
                raise ValueError("研究行情指纹不一致，不可复用分片")
            shards = {code for code, in db.execute("SELECT code FROM prices WHERE code != 'index'")}
            if not (source/"index.json").exists() or any(not (source/"quotes"/(s+".bin")).exists() for s in shards):
                raise ValueError("共用的行情分片缺失")
        else:
            # 独立短期研究只发布有逐笔信号的股票切片，完整股票池仍冻结于本地。
            limited=db.execute("SELECT 1 FROM meta WHERE key='signal_start'").fetchone()
            query="SELECT code,body FROM prices"
            if limited:
                query+=" WHERE code='index' OR code IN (SELECT DISTINCT code FROM signals)"
            for code, blob in db.execute(query):
                dates, op, high, low, close, volume = json.loads(zlib.decompress(blob))
                if code == "index":
                    write_json(out / "index.json", {"dates": dates, "close": close, "name": "沪深300"})
                else:
                    # 逐只按需下载，避免打开一只股票时同时解压数十只股票的完整历史。
                    pack(out / "quotes" / (code + ".bin"), [dates, op, high, low, close, volume])
        names = json.loads((root / "names.json").read_text())
        diagnostics = root / "diagnostics.json"
        cases = json.loads(diagnostics.read_text()) if diagnostics.exists() else {}
        for summary in root.glob("*/summary.json"):
            key = summary.parent.name
            result = json.loads(summary.read_text())
            if result.get('signal_start') and result.get('coverage'):
                result.update(minute_dates=[result['start'],result['end']],minute_days=sum(result['coverage'].values()))
            if price_run:
                result["price_run"] = price_run
            if key in cases:
                result["diagnostics"] = cases[key]
            for version in result["versions"]:
                tag = version["tag"]
                for year in version["years"]:
                    file = f"{tag}-{year}"
                    rows = json.loads((summary.parent / (file + ".json")).read_text())
                    details = {(day, c): json.loads(d) for day, c, d in db.execute(
                        "SELECT day,code,details FROM signals WHERE strategy=? AND version=? AND day BETWEEN ? AND ?",
                        (key, tag, year+"-01-01", year+"-12-31"))}
                    for row in rows:
                        row["name"] = names.get(row["code"], "")
                        row["values"] = details[row["day"], row["code"]]
                    pack(out / key / (file + ".bin"), rows)
            write_json(out / key / "summary.json", result)



if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("run")
    ap.add_argument("--out", type=Path, default=Path("../LMStocker_front"))
    ap.add_argument("--price-run", help="与已有研究的日线指纹相同时复用其行情分片")
    args = ap.parse_args()
    export(args.run, args.out, args.price_run)
