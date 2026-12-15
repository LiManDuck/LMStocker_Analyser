#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
股票池（股票范围）配置模块。

将原来"仅沪深300"的股票池抽象为可选范围：
    - a_share  : 全A股（上证主板 + 深证主板 + 创业板 + 科创板），默认不含北交所
    - csi300   : 沪深300成分股
    - csi500   : 中证500成分股（中小盘，开发任务2 阶段1 实验 C）
    - csi1000  : 中证1000成分股（小盘，开发任务2 阶段1 实验 C）
    - star50   : 科创50成分股
    - etf      : 精选主流ETF清单

策略通过 get_strategy_stocks(ranges) 取主板交集，采集通过 get_universe_stocks 取池，
即"上证+深圳+科创 + 精选ETF"，与开发任务1要求一致。

同时提供统一的 symbol_for_code()，把 6 位股票/ETF 代码映射成腾讯行情接口需要的
带市场前缀符号（sh/sz/bj），修复旧代码 startswith('6') 逻辑对 ETF(588/510 等)的误判。
"""
import os
import json
import logging
from typing import List, Dict, Optional, Iterable

logger = logging.getLogger(__name__)

# === 可选股票范围 ===
UNIVERSE_RANGES = ['main_board', 'a_share', 'csi300', 'csi500', 'csi1000', 'star50', 'etf']

# 默认股票池：沪深主板（10%涨跌停），排除创业板(30x)/科创板(68x)/北交所
# —— 因为这些 20% 涨跌停的板块大部分市场参与者无权限购买，策略默认只做主板的票
DEFAULT_UNIVERSE = ['main_board']

# === 精选主流ETF清单（宽基 + 主流行业，约30只） ===
# 选取规模大、流动性好的代表性ETF；细分/小规模行业ETF刻意不纳入以降低噪音
ETF_CURATED: List[Dict[str, str]] = [
    {'code': '510300', 'name': '沪深300ETF'},
    {'code': '510500', 'name': '中证500ETF'},
    {'code': '510050', 'name': '50ETF'},
    {'code': '510310', 'name': '沪深300ETF易方达'},
    {'code': '512100', 'name': '中证1000ETF'},
    {'code': '512660', 'name': '军工ETF'},
    {'code': '512760', 'name': '半导体ETF'},
    {'code': '512010', 'name': '医药ETF'},
    {'code': '512800', 'name': '银行ETF'},
    {'code': '512000', 'name': '券商ETF'},
    {'code': '512690', 'name': '酒ETF'},
    {'code': '515790', 'name': '光伏ETF'},
    {'code': '515030', 'name': '新能源车ETF'},
    {'code': '515050', 'name': '5GETF'},
    {'code': '516160', 'name': '新能源ETF'},
    {'code': '588000', 'name': '科创50ETF'},
    {'code': '588050', 'name': '科创50ETF易方达'},
    {'code': '159915', 'name': '创业板ETF'},
    {'code': '159901', 'name': '深100ETF'},
    {'code': '159949', 'name': '创业板50ETF'},
    {'code': '159920', 'name': '沪深300ETF嘉实'},
    {'code': '159939', 'name': '信息技术ETF'},
    {'code': '513100', 'name': '纳指ETF'},
    {'code': '513500', 'name': '标普500ETF'},
    {'code': '513050', 'name': '中概互联ETF'},
    {'code': '511260', 'name': '国债ETF'},
    {'code': '511990', 'name': '华宝添益'},
    {'code': '511880', 'name': '银华日利'},
    {'code': '159001', 'name': '货币ETF'},
]


def symbol_for_code(code) -> str:
    """
    6位股票/ETF代码 → 腾讯行情接口带市场前缀符号。

    映射规则：
        sh (上海): 60xxxx(主板) 688xxx/689xxx(科创板) 5xxxxx(沪市ETF/基金)
        sz (深圳): 00xxxx(主板,含002中小板) 30xxxx(创业板) 15xxxx(深市ETF/LOF,如159/150)
        bj (北交所): 43xxxx 83xxxx 87xxxx 88xxxx 920xxx
        兜底: sz

    修复旧逻辑 startswith('6')→sh else sz 对 588xxx(科创ETF)等沪市ETF的误判。
    """
    code = str(code).strip().zfill(6)
    # 北交所优先判断（8/4/920 开头）
    if code.startswith(('43', '83', '87', '88', '920')):
        return f'bj{code}'
    # 沪市：60主板 / 68科创板 / 5开头(ETF/基金)
    if code.startswith(('60', '68', '5')):
        return f'sh{code}'
    # 深市：00主板 / 30创业板 / 15开头(ETF/LOF)
    if code.startswith(('00', '30', '15')):
        return f'sz{code}'
    return f'sz{code}'  # 兜底


def market_of_code(code) -> str:
    """返回代码所属市场简写 sh/sz/bj。"""
    return symbol_for_code(code)[:2]


def is_bj_code(code) -> bool:
    """判断是否为北交所代码。"""
    code = str(code).strip().zfill(6)
    return code.startswith(('43', '83', '87', '88', '920'))


def is_main_board_code(code) -> bool:
    """判断是否为主板（10% 涨跌停）股票代码。

    主板 = 沪主板(60xxxx，非科创板688) + 深主板(00xxxx，非创业板300)。
    排除 20% 涨跌停的创业板(30x)/科创板(68x) 与北交所。
    """
    code = str(code).strip()
    if not code.isdigit():
        return False
    code = code.zfill(6)
    if is_bj_code(code):
        return False
    return len(code) == 6 and code.isdigit() and code.startswith(('60', '00'))


def _load_csi300_local() -> List[Dict[str, str]]:
    """从本地 data/csi300_stocks.json 读取沪深300成分股。"""
    local_file = './data/csi300_stocks.json'
    if os.path.exists(local_file):
        try:
            with open(local_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
            return [{'code': str(s['code']).zfill(6), 'name': s.get('name', '')}
                    for s in data.get('stocks', [])]
        except Exception as e:
            logger.warning(f"读取本地沪深300列表失败: {e}")
    return []


def _fetch_csi300_online() -> List[Dict[str, str]]:
    """在线获取沪深300成分股（akshare 备用）。"""
    try:
        import akshare as ak
        df = ak.index_stock_cons(symbol="000300")
        if df is not None and not df.empty:
            # akshare 返回列名：品种代码 / 品种名称
            code_col = '品种代码' if '品种代码' in df.columns else df.columns[0]
            name_col = '品种名称' if '品种名称' in df.columns else df.columns[1]
            return [{'code': str(c).zfill(6), 'name': str(n)}
                    for c, n in zip(df[code_col].tolist(), df[name_col].tolist())]
    except Exception as e:
        logger.warning(f"在线获取沪深300成分股失败: {e}")
    return []


def _fetch_star50_online() -> List[Dict[str, str]]:
    """在线获取科创50成分股（akshare，指数代码 000688）。"""
    try:
        import akshare as ak
        df = ak.index_stock_cons(symbol="000688")
        if df is not None and not df.empty:
            code_col = '品种代码' if '品种代码' in df.columns else df.columns[0]
            name_col = '品种名称' if '品种名称' in df.columns else df.columns[1]
            return [{'code': str(c).zfill(6), 'name': str(n)}
                    for c, n in zip(df[code_col].tolist(), df[name_col].tolist())]
    except Exception as e:
        logger.warning(f"在线获取科创50成分股失败: {e}")
    return []


def _fetch_index_cons_online(index_symbol: str, label: str = '') -> List[Dict[str, str]]:
    """在线获取任意指数成分股（akshare index_stock_cons）。

    index_symbol 例：'000905'(中证500) / '000852'(中证1000) / '000300'(沪深300)。
    用于扩展股票池到中小盘（开发任务2 阶段1 实验 C）。
    """
    try:
        import akshare as ak
        df = ak.index_stock_cons(symbol=index_symbol)
        if df is not None and not df.empty:
            code_col = '品种代码' if '品种代码' in df.columns else df.columns[0]
            name_col = '品种名称' if '品种名称' in df.columns else df.columns[1]
            return [{'code': str(c).zfill(6), 'name': str(n)}
                    for c, n in zip(df[code_col].tolist(), df[name_col].tolist())]
    except Exception as e:
        logger.warning(f"在线获取{label or index_symbol}成分股失败: {e}")
    return []


# 全A股列表本地缓存（在线获取失败时回退；网络通畅时刷新）
A_SHARE_CACHE = 'cache/a_share_list.json'


def _fetch_a_share_online(include_bj: bool = False) -> List[Dict[str, str]]:
    """获取全A股列表：优先本地缓存(秒级)，缓存缺失才在线获取并写缓存。"""
    # 优先本地缓存（避免 akshare 网络抖动拖慢选股）
    if os.path.exists(A_SHARE_CACHE):
        try:
            with open(A_SHARE_CACHE, 'r', encoding='utf-8') as f:
                cached = json.load(f)
            if not include_bj:
                cached = [s for s in cached if not is_bj_code(s['code'])]
            if cached:
                return cached
        except Exception:
            pass
    stocks: List[Dict[str, str]] = []
    try:
        import akshare as ak
        df = ak.stock_info_a_code_name()
        if df is None or df.empty:
            raise RuntimeError('akshare 返回空')
        # 兼容不同版本列名
        code_col = 'code' if 'code' in df.columns else df.columns[0]
        name_col = 'name' if 'name' in df.columns else df.columns[1]
        for c, n in zip(df[code_col].tolist(), df[name_col].tolist()):
            code = str(c).strip().zfill(6)
            stocks.append({'code': code, 'name': str(n)})
        # 写本地缓存
        if stocks:
            os.makedirs(os.path.dirname(A_SHARE_CACHE), exist_ok=True)
            try:
                with open(A_SHARE_CACHE, 'w', encoding='utf-8') as f:
                    json.dump(stocks, f, ensure_ascii=False)
            except Exception:
                pass
        return stocks if include_bj else [r for r in stocks if not is_bj_code(r["code"])]
    except Exception as e:
        logger.warning(f"在线获取全A股列表失败: {e}")
        # 回退本地缓存
        if os.path.exists(A_SHARE_CACHE):
            try:
                with open(A_SHARE_CACHE, 'r', encoding='utf-8') as f:
                    cached = json.load(f)
                if not include_bj:
                    cached = [s for s in cached if not is_bj_code(s['code'])]
                logger.info(f"使用本地缓存全A股列表: {len(cached)} 只")
                return cached
            except Exception as e2:
                logger.warning(f"读取本地缓存失败: {e2}")
    return stocks


# 名称关键词排除：过滤掉名称里带这些关键词的标的（如期货公司，避免拉入期货相关内容）
NAME_EXCLUDE_KEYWORDS = ['期货']


def _to_records(raw: Iterable[Dict], type_tag: str) -> List[Dict[str, str]]:
    """统一打上 market / type 标签，并按名称关键词排除。"""
    records = []
    for item in raw:
        code = str(item.get('code', '')).strip()
        if not code.isdigit():
            continue
        code = code.zfill(6)
        name = str(item.get('name', '') or '')
        if any(kw in name for kw in NAME_EXCLUDE_KEYWORDS):
            continue
        records.append({
            'code': code,
            'name': name,
            'market': market_of_code(code),
            'type': type_tag,
        })
    return records


def get_universe_stocks(ranges: Optional[List[str]] = None,
                        include_bj: bool = False,
                        as_dataframe: bool = True):
    """
    根据 ranges 拉取并合并股票池。

    Args:
        ranges: 范围名列表，取值见 UNIVERSE_RANGES；None 时用 DEFAULT_UNIVERSE
        include_bj: a_share 是否包含北交所（默认 False）
        as_dataframe: True 返回 pandas.DataFrame[code,name,market,type]，
                      False 返回 list[dict]

    Returns:
        DataFrame 或 list[dict]
    """
    if ranges is None:
        ranges = list(DEFAULT_UNIVERSE)

    seen = set()
    merged: List[Dict[str, str]] = []

    for r in ranges:
        if r == 'main_board':
            logger.info("拉取主板股票列表(排除创业板/科创板/北交所)...")
            _all = _fetch_a_share_online(include_bj=False)
            raw = [s for s in _all if is_main_board_code(s['code'])]
            logger.info(f"  main_board: {len(raw)} 只")
        elif r == 'a_share':
            logger.info("拉取全A股列表...")
            raw = _fetch_a_share_online(include_bj=include_bj)
            logger.info(f"  a_share: {len(raw)} 只")
        elif r == 'csi300':
            raw = _load_csi300_local() or _fetch_csi300_online()
            logger.info(f"  csi300: {len(raw)} 只")
        elif r == 'star50':
            raw = _fetch_star50_online()
            logger.info(f"  star50: {len(raw)} 只")
        elif r == 'csi500':
            raw = _fetch_index_cons_online('000905', '中证500')
            logger.info(f"  csi500: {len(raw)} 只")
        elif r == 'csi1000':
            raw = _fetch_index_cons_online('000852', '中证1000')
            logger.info(f"  csi1000: {len(raw)} 只")
        elif r == 'etf':
            raw = list(ETF_CURATED)
            logger.info(f"  etf: {len(raw)} 只")
        else:
            logger.warning(f"未知股票范围: {r}，跳过")
            continue

        for rec in _to_records(raw, type_tag=('etf' if r == 'etf' else 'stock')):
            if rec['code'] in seen:
                continue
            seen.add(rec['code'])
            merged.append(rec)

    logger.info(f"股票池合并完成: {len(merged)} 只 (ranges={ranges}, include_bj={include_bj})")

    if not as_dataframe:
        return merged

    import pandas as pd
    return pd.DataFrame(merged, columns=['code', 'name', 'market', 'type'])


def get_universe_codes(ranges: Optional[List[str]] = None,
                       include_bj: bool = False) -> List[str]:
    """便捷方法：只返回股票代码列表。"""
    records = get_universe_stocks(ranges, include_bj, as_dataframe=False)
    return [r['code'] for r in records]

def get_strategy_stocks(ranges=None, include_bj=False, as_dataframe=True):
    """策略仅取所选范围与沪深主板的交集，采集仍调用 get_universe_stocks。"""
    records = get_universe_stocks(ranges, include_bj=False, as_dataframe=False)
    stocks = [r for r in records if r['type'] == 'stock' and is_main_board_code(r['code'])]
    if not as_dataframe:
        return stocks
    import pandas as pd
    return pd.DataFrame(stocks, columns=['code', 'name', 'market', 'type'])
