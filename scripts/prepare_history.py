"""准备公开历史交易状态与申万分类。第三方快照只读，使用指定的固定摘要。"""
import argparse
import hashlib
import io
import re
import tarfile
from pathlib import Path

import numpy as np
import pandas as pd
import requests

CACHE = Path(__file__).resolve().parents[1] / 'cache'
URL = "https://github.com/noblechang/a-share-data/releases/download/FREE_DATA_v0/a-share-raw-v0.tar"
SHA = "9e5d9d7386f695f5b255b4d44adb435aec410c5df4276f8db44be111deed0d35"
SW = "https://www.swsresearch.com/swindex/pdf/SwClass2021/StockClassifyUse_stock.xls"


def industry(source=None):
    if source:
        content = source.read_bytes()
    else:
        try:
            r = requests.get(SW, timeout=(10, 60))
        except requests.exceptions.SSLError:
            # 仅复用本次已核对的本地版本，不静默下载未验证的新分类。
            saved = CACHE/'sw_raw.csv'
            if saved.exists() and hashlib.sha256(saved.read_bytes()).hexdigest() == "75584f138f12eee1ea81c7523ca267182af5052af1454d204eb4e51eb6e9e4f0":
                print("证书链不可用，沿用冻结的 2026-12-16 研究分类")
                return
            raise
        r.raise_for_status()
        content = r.content
    df = pd.read_excel(io.BytesIO(content), dtype={"股票代码":str,"行业代码":str}).rename(
        columns={"股票代码":"symbol","行业代码":"industry_code","计入日期":"start_date","更新日期":"update_time"})
    for k in ('start_date', 'update_time'):
        df[k] = pd.to_datetime(df[k], errors="coerce").dt.date
    if df.symbol.nunique() < 4000:
        raise ValueError("申万分类覆盖异常")
    tmp = CACHE/"sw_raw.tmp"
    df.to_csv(tmp, index=False)
    print("申万", len(df), hashlib.sha256(tmp.read_bytes()).hexdigest())
    tmp.replace(CACHE/"sw_raw.csv")


def tables(path, pattern):
    import pyarrow.parquet as pq
    with tarfile.open(path, 'r|') as tar:
        for m in tar:
            match = re.fullmatch(pattern, m.name)
            if match and m.isfile() and m.size < 10_000_000:
                yield match[1], pq.ParquetFile(io.BytesIO(tar.extractfile(m).read())).read().to_pandas()


def history():
    path = CACHE/'sources'/'raw.tar'
    path.parent.mkdir(exist_ok=True)
    if not path.exists():
        with requests.get(URL, stream=True, timeout=(15, 90)) as r:
            r.raise_for_status()
            with path.with_suffix('.part').open('wb') as f:
                for block in r.iter_content(2**20):
                    f.write(block)
        path.with_suffix('.part').replace(path)
    with path.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != SHA:
            raise ValueError("快照指纹不匹配")
    _, index = next(tables(path, r'raw/index_daily/(sh_000300)\.parquet'))
    index = index.sort_values('date').set_index('date').loc["2016-01-01":]
    cols = ['open','high','low','close','volume']
    market = index[cols].astype(float).values
    panels = {}
    for code, frame in tables(path, r'raw/bars_daily/CN_(?:SSE|SZSE)_((?:60|00)\d{4})\.parquet'):
        if frame.empty or frame.date.max() < index.index[0]:
            continue
        if not frame.code.str.endswith(code).all() or frame.date.duplicated().any():
            raise ValueError(code)
        df = frame.set_index('date').reindex(index.index)
        a = df[cols + ['preclose','isST','tradestatus']].replace('',np.nan).astype(float).values
        op,hi,lo,cl,vol,prev,st,trade = a.T
        ok = (trade == 1) & (vol > 0) & (prev > 0) & (lo > 0) & (op > 0) & (cl > 0)
        flags = np.where(np.isnan(trade), 0, np.where(~ok, 1, np.where(st != 0, 2, 3)))
        # 非 ST 正常交易股，以整数分四舍五入估算 10% 上限，上市初期单独排除。
        cents = np.rint(prev*100)
        cap = np.floor((cents*11 + 5)/10)
        flags[(flags == 3) & (np.rint(op*100) >= cap)] = 4
        flags[ok & (np.cumsum(ok) <= 5)] = 5
        # 只利用当日除权参考价构建连续序列，不跨停牌插值。
        factor = np.cumprod(np.where(ok, cl/np.where(ok, prev, 1), 1))
        a[~ok,:5] = np.nan
        a[:,:4] *= (10*factor/cl)[:,None]
        panels[code] = np.column_stack((a[:,:5],flags)).astype('f')
    codes = sorted(panels)
    print(len(codes), len(index), index.index[0],index.index[-1],flush=True)
    np.savez(CACHE/'pit.npz', codes=codes, dates=list(index.index), market=market,
             panel=np.stack([panels[c] for c in codes], axis=1), digest=SHA)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('dataset',choices=['industry','history'])
    CACHE.mkdir(exist_ok=True)
    ap.add_argument('--sw-file', type=Path, help='指定可信来源的申万历史行业工作簿')
    args = ap.parse_args()
    if args.dataset == 'industry':
        industry(args.sw_file)
    elif args.sw_file:
        ap.error('--sw-file 仅用于 industry')
    else:
        history()
