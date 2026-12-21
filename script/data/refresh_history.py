#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""刷新缓存中的全A股深历史数据到最新（count=800）。

分块拉取 + 块间暂停，避免腾讯接口限流。已缓存的不重复拉取(缓存未过期时秒级)。
"""
import sys, asyncio, os, time
os.environ['NO_PROXY'] = '*'
for k in ('HTTP_PROXY','HTTPS_PROXY','http_proxy','https_proxy','ALL_PROXY','all_proxy'):
    os.environ.pop(k, None)
from config.stock_universe import get_universe_stocks
from src.data.history_fetcher import DeepHistoryFetcher

def main():
    recs = get_universe_stocks(['a_share'], include_bj=False, as_dataframe=False)
    codes = [r['code'] for r in recs]
    print('universe:', len(codes))
    fetcher = DeepHistoryFetcher(max_concurrent=20, count=800)
    CHUNK = 300
    ok = {}
    t0 = time.time()
    for i in range(0, len(codes), CHUNK):
        chunk = codes[i:i+CHUNK]
        hm = asyncio.run(fetcher.fetch_many(chunk))
        ok.update(hm)
        print('chunk %d-%d: got %d, cumulative %d/%d (%.0fs)' % (
            i, i+len(chunk)-1, len(hm), len(ok), len(codes), time.time()-t0))
        if i + CHUNK < len(codes):
            time.sleep(3)
    # 第二遍：补漏
    missing = [c for c in codes if c not in ok]
    if missing:
        print('retrying', len(missing), 'missing...')
        for i in range(0, len(missing), CHUNK):
            chunk = missing[i:i+CHUNK]
            hm = asyncio.run(fetcher.fetch_many(chunk))
            ok.update(hm)
            if i + CHUNK < len(missing):
                time.sleep(3)
    print('DONE: %d/%d cached (%.0fs)' % (len(ok), len(codes), time.time()-t0))

if __name__ == "__main__":
    import argparse
    argparse.ArgumentParser(description=__doc__).parse_args()
    main()

