"""补充近两周同花顺热门概念的指数日线、公开成分和个股行情，仅用于大盘展示。"""
import argparse
import json
import math
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from threading import Event
from zoneinfo import ZoneInfo

import requests
from bs4 import BeautifulSoup

from config.stock_universe import is_bj_code, is_main_board_code, symbol_for_code
from front.concept_history import constituents, stock_names, trend
from front.concept_ranks import concept_days
from front.rotation import concept_returns
from scripts import ROOT
from src.data.history_fetcher import local_history
from src.analysis.factor_report import write_json

MARKET = ROOT / 'cache/market'
CACHE = MARKET / 'concept_history'
DETAIL = 'https://q.10jqka.com.cn/gn/detail/code/'
FUNDS = 'https://data.10jqka.com.cn/funds/gnzjl/'


def get(url):
    time.sleep(.28)
    r = requests.get(url, timeout=8, headers={
        'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/145.0.0.0 Safari/537.36',
        'Referer': 'https://q.10jqka.com.cn/'})
    r.raise_for_status()
    return r.content.decode('gb18030', 'replace')


def page(base, number):
    html = get(base + (f'page/{number}/' if number > 1 else ''))
    soup = BeautifulSoup(html, 'lxml')
    info = soup.select_one('.page_info')
    current, count = map(int, info.text.split('/')) if info else (1, 1)
    if current != number or not soup.select_one('tbody tr'):
        raise ValueError('无公开数据或页码不符')
    return soup, count


def catalog():
    mapping = {}
    number = 1
    while True:
        soup, count = page(FUNDS, number)
        for tr in soup.select('tbody tr'):
            cells = tr.select('td')
            code = cells[1].a['href'].rstrip('/').split('/')[-1]
            if re.fullmatch(r'\d{6}', code):
                mapping[cells[1].get_text(strip=True)] = (code, int(cells[7].text))
        if number >= count:
            return mapping
        number += 1


def detail(name, code, number=1):
    soup, pages = page(f'{DETAIL}{code}/', number)
    title = soup.select_one('.board-hq h3')
    if not title or str(title.find(string=True, recursive=False)).strip() != name:
        raise ValueError('概念名称不符')
    return soup, pages


def supplement(name, code, day):
    """资金流表中有些名称在指数目录中缺失，按详情页的真实指数代码补取。"""
    path = CACHE / 'index' / f'{code}.json'
    saved = json.loads(path.read_text()) if path.exists() else {}
    closes = saved.get('closes', {})
    if day in closes and saved.get('name') == name:
        return
    inner = saved.get('index') or detail(name, code)[0].select_one('#clid')['value']
    if not re.fullmatch(r'\d{6}', inner):
        raise ValueError('未知指数代码')
    year = int(day[:4])
    for y in range(year - int(day[5:7] == '01'), year + 1):
        raw = get(f'https://d.10jqka.com.cn/v4/line/bk_{inner}/01/{y}.js')
        rows = json.loads(raw[raw.index('{'):raw.rindex('}') + 1])['data']
        for row in rows.strip(';').split(';'):
            d, _, _, _, close, *_ = row.split(',')
            stamp = datetime.strptime(d, '%Y%m%d').date().isoformat()
            if stamp <= day and math.isfinite(float(close)) and float(close) > 0:
                closes[stamp] = float(close)
    write_json(path, dict(name=name, code=code, index=inner, closes=closes))


def members(name, code, size, day):
    """公开行情页最多五页。按页验证序号、概念和唯一代码，明确记录覆盖数量。"""
    path = CACHE / 'members' / day / f'{code}.json'
    if path.exists():
        saved = json.loads(path.read_text())
        if saved['name'] == name and len(saved['stocks']) == min(50, size):
            return saved
    stocks = {}
    for number in range(1, min(5, math.ceil(size / 10)) + 1):
        soup, pages = detail(name, code, number)
        if pages < min(5, math.ceil(size / 10)):
            raise ValueError('成分总数与行情页数不符')
        for tr in soup.select('.m-pager-box tbody tr'):
            cells = [td.get_text(strip=True) for td in tr.select('td')]
            ticker = cells[1]
            if not re.fullmatch(r'\d{6}', ticker) or ticker in stocks or int(cells[0]) != len(stocks) + 1:
                raise ValueError('个股分页异常')
            stocks[ticker] = cells[2]
    if len(stocks) != min(50, size):
        raise ValueError('公开成分数量异常')
    result = dict(name=name, code=code, index=soup.select_one('#clid')['value'],
                  total=size if pages == math.ceil(size / 10) else None, as_of=day, stocks=stocks)
    write_json(path, result)
    return result


def stock_tags(code, day):
    """按个股 F10 反查概念，补全大板块。保留实际采集日期，不写入策略标签。"""
    path = CACHE / 'tags' / f'{code}.json'
    try:
        soup = BeautifulSoup(get(f'https://basic.10jqka.com.cn/{code}/concept.html'), 'lxml')
        if not soup.title or f'({code})' not in soup.title.text or '概念题材' not in soup.title.text:
            return False
        tags = {td['clid']:td.get_text(strip=True) for td in soup.select('td.gnName[clid]')
                if re.fullmatch(r'\d{6}', td['clid'])}
        if not tags and '暂无' not in soup.get_text():
            return False
        write_json(path, dict(as_of=day, tags=tags))
        return True
    except requests.HTTPError as exc:
        if exc.response.status_code in (401, 403, 429):
            raise
        return False
    except (requests.RequestException, ValueError, OSError):
        return False


def refresh_tags(day, limit, workers):
    queue = []
    for code in stock_names(CACHE):
        path = CACHE / 'tags' / f'{code}.json'
        stamp = json.loads(path.read_text())['as_of'] if path.exists() else ''
        if stamp < day:
            queue.append((stamp, code))
    queue.sort()
    ok = failures = tried = 0
    with ThreadPoolExecutor(workers) as pool:
        for i in range(0, min(limit, len(queue)), workers):
            batch = queue[i:min(i+workers, limit)]
            try:
                for done in pool.map(lambda pair: stock_tags(pair[1], day), batch):
                    tried += 1
                    ok += done
                    failures = 0 if done else failures + 1
            except requests.HTTPError as exc:
                print('暂停 F10 更新', exc.response.status_code)
                break
            if failures >= 6:
                print('连续无数据，停止本轮 F10 更新')
                break
            if tried % 100 == 0:
                print('同花顺 F10', tried, ok, flush=True)
    print('个股概念更新', ok, '/', tried, flush=True)


def raw_quote(code, day):
    """新浪日线用于北交所与主板长历史不足的新股，独立保存，页面标识未复权。"""
    path = CACHE / 'raw_prices' / f'{code}.json'
    if path.exists() and day in json.loads(path.read_text()):
        return True
    url = ('https://quotes.sina.cn/cn/api/json_v2.php/CN_MarketDataService.getKLineData'
           f'?symbol={symbol_for_code(code)}&scale=240&ma=no&datalen=24')
    try:
        time.sleep(.3)
        response = requests.get(url, timeout=6)
        response.raise_for_status()
        bars = {r['day']:float(r['close']) for r in response.json() if r['day'] <= day
                and float(r['volume']) > 0 and math.isfinite(float(r['close'])) and float(r['close']) > 0}
        if day in bars:
            write_json(path, bars)
            return True
    except (requests.RequestException, KeyError, TypeError, ValueError, OSError):
        pass
    return False


def quote(code, day, limited):
    """短期前复权日线单独存放，不能覆盖策略使用的 800 日长缓存。"""
    if is_bj_code(code) or is_main_board_code(code):
        return raw_quote(code, day)
    path = CACHE / 'prices' / f'{code}.json'
    if path.exists() and day in json.loads(path.read_text()):
        return True
    if limited.is_set():
        return raw_quote(code, day)
    symbol = symbol_for_code(code)
    url = f'https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param={symbol},day,,,24,qfq'
    try:
        time.sleep(.1)
        r = requests.get(url, headers={'Referer':'https://gu.qq.com/'}, timeout=6)
        if r.status_code in (401, 403, 429, 501):
            limited.set()
            return raw_quote(code, day)
        r.raise_for_status()
        data = r.json()['data'][symbol]
        bars = data.get('qfqday') or data.get('day') or []
        prices = {row[0]:float(row[2]) for row in bars if row[0] <= day and float(row[5]) > 0
                  and math.isfinite(float(row[2])) and float(row[2]) > 0}
        # 不拼接不同复权基准的两次响应。
        if not prices or (path.exists() and max(prices) < max(json.loads(path.read_text()), default='')):
            return False
        write_json(path, prices)
        return day in prices
    except (requests.RequestException, KeyError, IndexError, TypeError, ValueError, OSError):
        return False


def update(day, workers, tag_limit):
    benchmark = local_history('sh000300', 60)
    calendar = [d for d in benchmark.dates if d <= day] if benchmark else []
    if not calendar:
        raise ValueError('缺少交易日历')
    snapshots = [json.loads(p.read_text()) for p in sorted(MARKET.glob('concept_rank_*.json'))[-22:]]
    # 收盘采集早于日 K 全量刷新。此处仅用于圈定下载范围，发布仍以完整交易日历为准。
    if day > calendar[-1] and any(x.get('date') == day for x in snapshots):
        calendar.append(day)
    changes = concept_returns(calendar, MARKET / 'concept_index')
    by_day = concept_days(snapshots, calendar, changes)
    try:
        mapping = catalog()
    except (requests.RequestException, ValueError, IndexError, AttributeError) as exc:
        print('概念目录不可用，保留历史成员', exc)
        mapping = {}
    for name, (code, _) in mapping.items():
        if name not in changes and len(changes) >= 100:
            try:
                supplement(name, code, day)
            except (requests.RequestException, ValueError, TypeError, IndexError, KeyError) as exc:
                print('指数日线未更新', name, exc)
    extra = concept_returns(calendar, CACHE / 'index')
    columns, series = trend(calendar, by_day, {**extra, **changes})
    groups, _ = constituents(CACHE, day, series)
    todo = [name for name in series if name in mapping and (
        name in columns[-1]['top'] or not groups[name]['code'])]

    def refresh(name):
        try:
            members(name, *mapping[name], day)
            return True
        except (requests.RequestException, ValueError, TypeError, IndexError, KeyError) as exc:
            print('保留原成分', name, exc)
            return False

    with ThreadPoolExecutor(workers) as pool:
        print('板块成分', sum(pool.map(refresh, todo)), '/', len(todo), flush=True)
    if tag_limit:
        refresh_tags(day, tag_limit, workers)
    groups, _ = constituents(CACHE, day, series)
    codes = sorted({c for g in groups.values() for c in g['codes']
                    if not is_main_board_code(c) or not (ROOT / f'cache/history_deep/{symbol_for_code(c)}.json').exists()})
    limited = Event()
    with ThreadPoolExecutor(4) as pool:
        print('补充个股行情', sum(pool.map(lambda c: quote(c, day, limited), codes)), '/', len(codes))
    print(day, '交易日', len(columns), '上榜概念', len(series),
          '可查成员', sum(bool(g['codes']) for g in groups.values()))
    return 0 if groups and all(g['codes'] for g in groups.values()) else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--workers', type=int, choices=(1, 2, 3), default=2)
    ap.add_argument('--tag-limit', type=int, default=300, help='增量更新最旧的个股 F10 条数，0 跳过')
    ap.add_argument('--refresh-bj', action='store_true', help='补取北交所股票名录')
    args = ap.parse_args()
    now = datetime.now(ZoneInfo('Asia/Shanghai'))
    if now.weekday() >= 5 or now.strftime('%H%M') < '1505':
        print('仅在工作日收盘后更新，保留缓存')
        return 0
    if args.refresh_bj:
        import akshare as ak
        frame = ak.stock_info_bj_name_code()
        names = dict(zip(frame['证券代码'].map(str), frame['证券简称']))
        if len(names) >= 100:
            write_json(CACHE / 'bj.json', names)
    return update(now.date().isoformat(), args.workers, max(0, args.tag_limit))


if __name__ == '__main__':
    raise SystemExit(main())
