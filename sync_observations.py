"""手动增量同步主板概念、流通股本快照、腾讯 09:30 首笔量代理和新浪 1 分钟线。"""
import argparse
import json
import logging
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from zoneinfo import ZoneInfo

import requests

from config.stock_universe import symbol_for_code
from src.data.observations import CACHE, database, save_observations


def fetch(kind, code):
    symbol = "sh000300" if code=="sh000300" and kind=="bars" else symbol_for_code(code)
    if kind == "boards":
        url = "https://emweb.securities.eastmoney.com/PC_HSF10/CoreConception/PageAjax?code=" + symbol.upper()
    elif kind == "bars":
        url = ("https://quotes.sina.cn/cn/api/json_v2.php/CN_MarketDataService.getKLineData"
               f"?symbol={symbol}&scale=1&ma=no&datalen=1970")
    else:
        url = "https://web.ifzq.gtimg.cn/appstock/app/day/query?code=" + symbol
    response = requests.get(url, timeout=(4, 10))
    response.raise_for_status()
    data = response.json()
    if kind == "boards":
        labels = [r["BOARD_NAME"] for r in data["ssbk"] if r["SECURITY_CODE"] == code]
        if len(labels) < 2:
            return None
        # 首项行业，其余含地域、风格和概念，不能视作纯题材分类。
        return labels[0], list(dict.fromkeys(t for t in labels[1:] if "Ⅱ" not in t and "Ⅲ" not in t))
    out = {}
    if kind == "auction":
        for day in data["data"][symbol]["data"]:
            for row in day["data"]:
                parts = row.split()
                if parts[0] == "0930":
                    out[datetime.strptime(day["date"], "%Y%m%d").date().isoformat()] = float(parts[2])
                    break
    else:
        fields = ("open", "close", "high", "low", "volume", "amount")
        for row in data or []:
            date, hhmm = row["day"][:10], row["day"][11:16].replace(":", "")
            if date not in out:
                out[date] = {key: [] for key in ("times", *fields)}
            out[date]["times"].append(hhmm)
            for key in fields:
                out[date][key].append(float(row.get(key) or 0))
    return out


def sync(kind, codes, day, workers):
    def one(code):
        time.sleep(0.32)
        try:
            return code, fetch(kind, code)
        except (ValueError, KeyError, TypeError, IndexError, requests.RequestException) as exc:
            logging.debug("%s %s %s", kind, code, exc)
            return code, None

    with database() as db, ThreadPoolExecutor(max_workers=workers) as pool:
        done = {c for c, in db.execute(f"SELECT code FROM {kind} WHERE day=?", (day,))}
        if kind=='bars':
            done={c for c, in db.execute('SELECT code FROM bars WHERE day=? AND n>=230',(day,))}
        pending = [c for c in codes if c not in done]
        print(kind, "待同步", len(pending), "已覆盖", len(set(codes) & done), flush=True)
        ok = fails = 0
        for start in range(0, len(pending), 32):
            for code, rows in pool.map(one, pending[start:start + 32]):
                if rows:
                    save_observations(db, kind, code, rows, day)
                    ok += 1
                    fails = 0
                else:
                    fails += 1
            db.commit()
            if fails >= 16:
                raise RuntimeError(f"{kind} 连续 {fails} 次无数据，暂停同步，已有记录保留")
            if start % 320 == 0:
                print(kind, "进度", start, "有效响应", ok, flush=True)
        print(kind, "有效响应", ok, "未取到", len(pending) - ok, flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("kind", choices=["boards", "auction", "bars", "float"])
    ap.add_argument("--limit", type=int)
    ap.add_argument("--all-shares", action="store_true", help="采集股票名录全部市场，策略仍限主板")
    ap.add_argument("--workers", type=int, choices=range(1, 6), default=3)
    args = ap.parse_args()
    universe = json.loads((CACHE / "a_share_list.json").read_text())
    codes = sorted({r["code"] for r in universe if args.all_shares or r["code"].startswith(("00", "60"))})
    # 均匀遍历沪深，避免部分下载时全部落在同一代码区间。
    codes.sort(key=lambda c: c[::-1])
    selected = codes[:args.limit]
    if args.kind in ("bars","float"):
        from src.data.float_snapshot import collect
        count=collect(selected,datetime.now(ZoneInfo("Asia/Shanghai")).date().isoformat())
        if args.kind=="float":
            raise SystemExit(0 if count else 1)
    if args.kind=="bars":
        selected = ["sh000300", *selected]
    sync(args.kind, selected, datetime.now(ZoneInfo("Asia/Shanghai")).date().isoformat(), args.workers)
