#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""股票主数据（代码/名称/板块/行业/股本）与日度快照（换手率/成交额/市值）。

数据源（交易所官方列表，比东财 push2 更稳定）：
  - 上交所: ak.stock_info_sh_name_code('主板A股' / '科创板')
  - 深交所: ak.stock_info_sz_name_code('A股列表')，含「板块」「所属行业」「A股总股本/流通股本」

存储（无数据库，纯 JSON，贴合"非实时、仅量化选股"）：
  - cache/stock_master.json          —— 股票主表（板块/行业/股本/上市日期），每日同步
  - cache/snapshot/<YYYY-MM-DD>.json —— 当日快照（现价/涨跌幅/换手率/成交额/总市值/流通市值）

换手率/成交额/市值来自东财实时快照 ak.stock_zh_a_spot_em（若限流可用备用源）。
"""
import os
import json
import time
import logging
from datetime import datetime
from typing import Dict, List, Optional

logger = logging.getLogger(__name__)

MASTER_PATH = 'cache/stock_master.json'
SNAPSHOT_DIR = 'cache/snapshot'
A_SHARE_LIST_PATH = 'cache/a_share_list.json'


def _col(df, *names):
    for n in names:
        if n in df.columns:
            return n
    return df.columns[0]


def build_master_from_exchanges() -> List[Dict]:
    """从交易所官方列表构建股票主表（code/name/market/board/industry/shares/list_date）。"""
    import akshare as ak
    records: Dict[str, Dict] = {}

    # 上交所主板 + 科创板
    for board, sym in (('主板', '主板A股'), ('科创板', '科创板')):
        try:
            df = ak.stock_info_sh_name_code(symbol=sym)
            ccol, ncol = _col(df, '证券代码'), _col(df, '证券简称')
            dcol = _col(df, '上市日期') if '上市日期' in df.columns else None
            for _, r in df.iterrows():
                code = str(r[ccol]).strip().zfill(6)
                rec = records.setdefault(code, {'code': code, 'market': 'sh', 'board': board,
                                                'name': str(r[ncol]).strip(), 'industry': ''})
                if dcol:
                    rec['list_date'] = str(r[dcol])[:10]
        except Exception as e:
            logger.warning('上交所%s列表失败: %s', board, e)

    # 深交所 A股列表（含板块/行业/股本）；SSL 偶发 EOF，多试几次
    df = None
    for _i in range(4):
        try:
            df = ak.stock_info_sz_name_code(symbol='A股列表')
            break
        except Exception as e:
            logger.warning('深交所列表第 %d 次失败: %s', _i + 1, str(e)[:90])
            time.sleep(3)
    try:
        if df is None:
            raise RuntimeError('深交所列表多次获取失败')
        ccol, ncol = _col(df, 'A股代码'), _col(df, 'A股简称')
        bcol = _col(df, '板块') if '板块' in df.columns else None
        icol = _col(df, '所属行业') if '所属行业' in df.columns else None
        tcol = _col(df, 'A股总股本') if 'A股总股本' in df.columns else None
        fcol = _col(df, 'A股流通股本') if 'A股流通股本' in df.columns else None
        dcol = _col(df, 'A股上市日期') if 'A股上市日期' in df.columns else None
        for _, r in df.iterrows():
            code = str(r[ccol]).strip().zfill(6)
            rec = records.setdefault(code, {'code': code, 'market': 'sz',
                                            'board': str(r[bcol]).strip() if bcol else '',
                                            'name': str(r[ncol]).strip(), 'industry': ''})
            if icol:
                rec['industry'] = str(r[icol]).strip()
            if tcol:
                try:
                    rec['total_shares'] = float(str(r[tcol]).replace(',', ''))
                except Exception:
                    pass
            if fcol:
                try:
                    rec['float_shares'] = float(str(r[fcol]).replace(',', ''))
                except Exception:
                    pass
            if dcol:
                rec['list_date'] = str(r[dcol])[:10]
    except Exception as e:
        logger.warning('深交所列表失败: %s', e)

    return sorted(records.values(), key=lambda x: x['code'])


def save_master(records: List[Dict]) -> str:
    """保存主表。**合并旧数据并做数量校验**，避免部分交易所抓取失败时把好数据覆盖成残缺数据。"""
    os.makedirs(os.path.dirname(MASTER_PATH), exist_ok=True)

    # 读旧主表
    old_recs: Dict[str, Dict] = {}
    if os.path.exists(MASTER_PATH):
        try:
            with open(MASTER_PATH, 'r', encoding='utf-8') as f:
                for r in (json.load(f).get('records') or []):
                    c = str(r.get('code', '')).zfill(6)
                    if c:
                        old_recs[c] = r
        except Exception:
            old_recs = {}

    # 合并：新数据优先，旧数据补缺
    merged: Dict[str, Dict] = dict(old_recs)
    for r in records:
        c = str(r.get('code', '')).zfill(6)
        if not c:
            continue
        old = merged.get(c) or {}
        rec = dict(old)
        rec.update({k: v for k, v in r.items() if v not in (None, '', [])})
        rec['code'] = c
        merged[c] = rec

    old_n, new_n, merged_n = len(old_recs), len(records), len(merged)
    if old_n and new_n < old_n * 0.8:
        logger.warning('主表本次仅取到 %d 只(旧 %d 只)，疑似某交易所抓取失败；已合并为 %d 只，避免覆盖丢失',
                       new_n, old_n, merged_n)

    final = sorted(merged.values(), key=lambda x: x['code'])
    payload = {'updated_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'), 'records': final}
    with open(MASTER_PATH, 'w', encoding='utf-8') as f:
        json.dump(payload, f, ensure_ascii=False)

    # 全A列表缓存：同样合并旧缓存，绝不缩小
    a_list: Dict[str, str] = {}
    if os.path.exists(A_SHARE_LIST_PATH):
        try:
            with open(A_SHARE_LIST_PATH, 'r', encoding='utf-8') as f:
                for s in json.load(f):
                    c = str(s.get('code', '')).zfill(6)
                    n = s.get('name', '')
                    if c:
                        a_list[c] = n
        except Exception:
            pass
    for r in final:
        c, n = r['code'], r.get('name', '')
        if n or c not in a_list:
            a_list[c] = n or a_list.get(c, '')
    with open(A_SHARE_LIST_PATH, 'w', encoding='utf-8') as f:
        json.dump([{'code': c, 'name': n} for c, n in sorted(a_list.items())], f, ensure_ascii=False)
    logger.info('主表保存: 本次 %d 只 + 旧 %d 只 -> 合并 %d 只', new_n, old_n, merged_n)
    return MASTER_PATH


def load_master() -> Dict[str, Dict]:
    if not os.path.exists(MASTER_PATH):
        return {}
    with open(MASTER_PATH, 'r', encoding='utf-8') as f:
        data = json.load(f)
    return {r['code']: r for r in data.get('records', [])}


def fetch_snapshot_em() -> Optional[List[Dict]]:
    """东财实时快照：现价/涨跌幅/换手率/成交额/总市值/流通市值。"""
    try:
        import akshare as ak
        df = ak.stock_zh_a_spot_em()
        if df is None or df.empty:
            return None
        rows = []
        for _, r in df.iterrows():
            code = str(r.get('代码', '')).zfill(6)
            if not code:
                continue
            def g(k):
                try:
                    return float(r[k])
                except Exception:
                    return None
            rows.append({
                'code': code, 'name': str(r.get('名称', '')),
                'price': g('最新价'), 'change_pct': g('涨跌幅'),
                'turnover_rate': g('换手率'), 'amount': g('成交额'),
                'total_mv': g('总市值'), 'float_mv': g('流通市值'),
                'volume': g('成交量'), 'pe': g('市盈率-动态'), 'pb': g('市净率'),
            })
        return rows
    except Exception as e:
        logger.warning('东财快照失败: %s', e)
        return None


def save_snapshot(rows: List[Dict], date: Optional[str] = None) -> str:
    date = date or datetime.now().strftime('%Y-%m-%d')
    os.makedirs(SNAPSHOT_DIR, exist_ok=True)
    path = os.path.join(SNAPSHOT_DIR, '%s.json' % date)
    payload = {'date': date, 'updated_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
               'rows': rows}
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(payload, f, ensure_ascii=False)
    return path


AMOUNT_HISTORY_PATH = 'cache/market/amount_history.json'


def record_market_amount(rows: List[Dict], date: Optional[str] = None) -> Optional[float]:
    """从当日快照汇总全市场成交额，追加到 cache/market/amount_history.json（供大盘成交额曲线）。"""
    date = date or datetime.now().strftime('%Y-%m-%d')
    total = 0.0
    n = 0
    for r in rows or []:
        a = r.get('amount')
        if a:
            try:
                total += float(a)
                n += 1
            except Exception:
                pass
    if n == 0 or total <= 0:
        return None
    os.makedirs(os.path.dirname(AMOUNT_HISTORY_PATH), exist_ok=True)
    data = {}
    if os.path.exists(AMOUNT_HISTORY_PATH):
        try:
            with open(AMOUNT_HISTORY_PATH, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except Exception:
            data = {}
    rows_ = data.get('rows') or {}
    rows_[date] = round(total, 0)
    data = {'rows': rows_}
    with open(AMOUNT_HISTORY_PATH, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False)
    return round(total, 0)


def sync_all() -> Dict:
    """同步主表 + 当日快照。"""
    result = {'master': 0, 'snapshot': 0}
    try:
        records = build_master_from_exchanges()
        if records:
            save_master(records)
            result['master'] = len(records)
    except Exception as e:
        logger.exception('主表同步失败: %s', e)
    try:
        rows = fetch_snapshot_em()
        if rows:
            save_snapshot(rows)
            result['snapshot'] = len(rows)
    except Exception as e:
        logger.exception('快照同步失败: %s', e)
    return result
