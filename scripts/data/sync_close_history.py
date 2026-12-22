"""收盘主板日线与沪深 300。首次强刷，自动补拉时只请求尚未覆盖当日的股票。"""
import argparse
import asyncio
from datetime import datetime
from zoneinfo import ZoneInfo

from scripts import ROOT
from config.stock_universe import get_strategy_stocks, symbol_for_code
from src.data.history_fetcher import DeepHistoryFetcher, local_history


def last_day(symbol):
    h = local_history(symbol, 1)
    return h.dates[-1] if h and h.dates else ''


async def sync(codes, day, only_missing=False):
    """以实际落盘日期为准，接口返回的旧缓存不能计入当日覆盖。"""
    fetcher = DeepHistoryFetcher(max_concurrent=10, count=800, force=True, stop_on_limit=True)
    if not only_missing or last_day('sh000300') != day:
        await fetcher.fetch_benchmark('sh000300')
    benchmark = last_day('sh000300')
    print('沪深300', benchmark or '缺失', '目标', day, '响应', dict(fetcher.responses), flush=True)
    if benchmark != day or fetcher.blocked:
        return False

    pending = [c for c in codes if not only_missing or last_day(symbol_for_code(c)) != day]
    print('主板待采集', len(pending), '/', len(codes), flush=True)
    interrupted = False
    for i in range(0, len(pending), 200):
        if i:
            await asyncio.sleep(1)
        batch = pending[i:i+200]
        results = await fetcher.fetch_many(batch)
        fresh = sum(h.dates[-1] == day for h in results.values() if h.dates)
        if fetcher.blocked or (len(batch) >= 100 and not fresh):
            interrupted = True
            print('暂停本轮请求，本批覆盖', fresh, '/', len(batch), '累计响应', dict(fetcher.responses), flush=True)
            break

    coverage = sum(last_day(symbol_for_code(c)) == day for c in codes)
    print('主板收盘', day, '落盘覆盖', coverage, '/', len(codes),
          '累计响应', dict(fetcher.responses), flush=True)
    # 即使中断发生在后段，也给尚未处理的代码一次补采机会。
    return bool(codes) and coverage >= .8 * len(codes) and (only_missing or not interrupted)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--universe', default='main_board')
    parser.add_argument('--only-missing', action='store_true', help='只补缺少当天日线的股票和基准')
    args = parser.parse_args()
    now = datetime.now(ZoneInfo('Asia/Shanghai'))
    if now.strftime('%H%M') < '1505':
        parser.error('收盘日线需在上海时间 15:05 后采集')
    ranges = [r.strip() for r in args.universe.split(',') if r.strip()]
    codes = [s['code'] for s in get_strategy_stocks(ranges, include_bj=False, as_dataframe=False)]
    return 0 if asyncio.run(sync(codes, now.date().isoformat(), args.only_missing)) else 1


if __name__ == '__main__':
    raise SystemExit(main())
