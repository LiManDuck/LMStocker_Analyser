"""补齐早期历史用于跨期复核。仅存研究缓存，不拼接不同复权基准。"""
import argparse
import json
import time
import zlib
from concurrent.futures import ThreadPoolExecutor

import requests

from config.stock_universe import get_strategy_stocks, symbol_for_code
from src.data.history_fetcher import DeepHistoryFetcher, local_history
from src.data.observations import CACHE

ROOT = CACHE / "earlier"
FIELDS = ("dates", "opens", "closes", "highs", "lows", "volumes")


def fetch(symbol):
    path = ROOT / (symbol + ".z")
    if path.exists():
        return "cached"
    h = local_history(symbol)
    if not h or h.dates[0] > "2023-09-10":
        return "short"
    time.sleep(.28)
    url = ("https://web.ifzq.gtimg.cn/appstock/app/fqkline/get"
           f"?param={symbol},day,2020-01-01,2023-09-20,960,qfq")
    try:
        r = requests.get(url, timeout=(5, 12))
        r.raise_for_status()
        parsed = DeepHistoryFetcher()._parse_klines(r.text, symbol)
        if not parsed:
            return "missing"
        body = json.dumps(dict(zip(FIELDS, parsed)), separators=(",", ":"), allow_nan=False)
        tmp = path.with_suffix(".tmp")
        tmp.write_bytes(zlib.compress(body.encode(), 3))
        tmp.replace(path)
        return "fetched"
    except (ValueError, requests.RequestException):
        return "failed"


def prepend(symbol, h):
    path = ROOT / (symbol + ".z")
    if not path.exists():
        return h
    import numpy as np
    from bisect import bisect_left
    from src.data.history_fetcher import StockHistory
    data = json.loads(zlib.decompress(path.read_bytes()))
    cut = bisect_left(data["dates"], h.dates[0])
    matches = dict(zip(data["dates"][cut:], data["closes"][cut:]))
    prices = [(c, matches[d]) for d,c in zip(h.dates[:40], h.closes[:40]) if d in matches]
    # 复权因子会随时间变化。缺交叠或价差超过千分之一，保留原段。
    if not cut or len(prices) < 3 or any(abs(a/b-1) > .001 for a,b in prices):
        return h
    return StockHistory(code=h.code, dates=data["dates"][:cut]+h.dates,
                        **{f: np.r_[data[f][:cut], getattr(h, f)] for f in FIELDS[1:]})


if __name__ == "__main__":
    from collections import Counter
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--workers", type=int, default=4, choices=range(1, 7))
    args = ap.parse_args()
    ROOT.mkdir(exist_ok=True, parents=True)
    symbols = ["sh000300"] + [symbol_for_code(r["code"]) for r in get_strategy_stocks(as_dataframe=False)]
    counts = Counter()
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for start in range(0, len(symbols), 40):
            batch = Counter(pool.map(fetch, symbols[start:start + 40]))
            counts.update(batch)
            if start % 400 == 0:
                print(start, counts, flush=True)
            if batch["failed"] + batch["missing"] >= 30:
                raise RuntimeError("多数请求无数据，暂停并保留已有缓存")
    print(counts)

