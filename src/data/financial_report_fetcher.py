import akshare as ak
import pandas as pd
import json
import os
import logging
from datetime import date
from typing import Dict, Optional

logger = logging.getLogger(__name__)

_financial_cache: Optional[Dict[str, Dict]] = None
_cache_date: Optional[str] = None

CACHE_DIR = './cache/financial_reports'


def get_financial_data_map(target_codes=None) -> Dict[str, Dict]:
    """
    获取财报数据映射表。
    返回: {股票代码: {'roe': float|None, 'profit_growth': float|None}}

    Args:
        target_codes: 财报过滤白名单(可迭代代码集合)。
            - None：读取沪深300成分股(向后兼容，使用文件缓存)
            - 给定集合：按该集合过滤(扩展股票池时使用，不走 csi300 文件缓存)
    """
    global _financial_cache, _cache_date
    today = date.today().isoformat()

    if target_codes is None and _financial_cache is not None and _cache_date == today:
        return _financial_cache

    cache_file = os.path.join(CACHE_DIR, f'financial_{today}.json')
    if target_codes is None and os.path.exists(cache_file):
        try:
            with open(cache_file, 'r', encoding='utf-8') as f:
                _financial_cache = json.load(f)
                _cache_date = today
                logger.info(f"从文件缓存加载财报数据，共{len(_financial_cache)}条")
                return _financial_cache
        except Exception:
            pass

    _financial_cache = _fetch_from_akshare(target_codes)
    _cache_date = today

    if target_codes is None:
        os.makedirs(CACHE_DIR, exist_ok=True)
        with open(cache_file, 'w', encoding='utf-8') as f:
            json.dump(_financial_cache, f, ensure_ascii=False)
        _cleanup_old_cache()
    return _financial_cache


def _fetch_from_akshare(target_codes=None) -> Dict[str, Dict]:
    """从 akshare 获取 ROE（年报）和净利润增长率（最新季报），按 target_codes 过滤"""
    target_codes = _load_target_codes(target_codes)
    roe_map = _fetch_roe(target_codes)
    growth_map = _fetch_profit_growth(target_codes)

    result = {}
    for code in target_codes:
        roe = roe_map.get(code)
        growth = growth_map.get(code)
        if roe is not None or growth is not None:
            result[code] = {'roe': roe, 'profit_growth': growth}

    logger.info(f"财报数据: ROE覆盖{len(roe_map)}只, 增长率覆盖{len(growth_map)}只 (目标池{len(target_codes)}只)")
    return result


def _load_target_codes(target_codes=None) -> set:
    """
    加载财报过滤白名单。
    - target_codes 为 None：读取沪深300成分股代码集合(向后兼容)
    - target_codes 为可迭代：规整为 6 位代码集合(扩展股票池时使用)
    """
    if target_codes is not None:
        try:
            return {str(c).strip().zfill(6) for c in target_codes}
        except Exception:
            return set()
    try:
        with open('./data/csi300_stocks.json', 'r', encoding='utf-8') as f:
            data = json.load(f)
        return {s['code'] for s in data['stocks']}
    except Exception:
        return set()


def _fetch_roe(target_codes: set) -> Dict[str, float]:
    """获取年报ROE，回退: 20251231 -> 20250630"""
    for report_date in ['20251231', '20250630']:
        try:
            logger.info(f"正在获取{report_date}年报ROE...")
            df = ak.stock_yjbb_em(date=report_date)
            if df is not None and not df.empty:
                roe_map = {}
                for _, row in df.iterrows():
                    code = str(row['股票代码']).zfill(6)
                    if target_codes and code not in target_codes:
                        continue
                    roe_val = row.get('净资产收益率')
                    if pd.notna(roe_val) and -100 < float(roe_val) < 200:
                        roe_map[code] = float(roe_val)
                logger.info(f"成功获取{report_date} ROE: {len(roe_map)}只")
                return roe_map
        except Exception as e:
            logger.warning(f"获取{report_date}年报失败: {e}")
    return {}


def _fetch_profit_growth(target_codes: set) -> Dict[str, float]:
    """获取最新季报净利润增长率，回退: 20260331 -> 20251231 -> 20250930"""
    for report_date in ['20260331', '20251231', '20250930']:
        try:
            logger.info(f"正在获取{report_date}净利润增长率...")
            df = ak.stock_yjbb_em(date=report_date)
            if df is not None and not df.empty:
                growth_map = {}
                for _, row in df.iterrows():
                    code = str(row['股票代码']).zfill(6)
                    if target_codes and code not in target_codes:
                        continue
                    val = row.get('净利润-同比增长')
                    if pd.notna(val):
                        growth_map[code] = float(val)
                logger.info(f"成功获取{report_date}增长率: {len(growth_map)}只")
                return growth_map
        except Exception as e:
            logger.warning(f"获取{report_date}季报失败: {e}")
    return {}


def _cleanup_old_cache():
    """清理7天前的缓存文件"""
    if not os.path.exists(CACHE_DIR):
        return
    today = date.today()
    for f in os.listdir(CACHE_DIR):
        if not f.startswith('financial_') or not f.endswith('.json'):
            continue
        try:
            date_str = f.replace('financial_', '').replace('.json', '')
            file_date = date.fromisoformat(date_str)
            if (today - file_date).days > 7:
                os.remove(os.path.join(CACHE_DIR, f))
        except (ValueError, OSError):
            pass
