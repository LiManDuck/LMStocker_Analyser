#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""横截面 RPS（相对价格强度）计算。

陶博士 SXHCG1 要求 RPS120 + RPS250 > 185，其中 RPS 为该股票 N 日回报在
**全市场所有股票**中的百分位排名（0~100，越高越强）。RPS 是截面指标，
必须对全市场股票在同一交易日排名，无法用单只股票自身数据近似
（旧实现 _rps_approximate 用 sigmoid 映射是错误的，已废弃为无截面数据时的兜底）。

本模块：
  - compute_rps_matrix(history_map, periods): 以全市场并集交易日历为全局索引，
    构建 (codes × dates) 收盘矩阵，逐日对有效股票的 N 日回报做百分位排名，得 RPS 矩阵。
  - make_rps_lookup(...): 生成查找函数 (code, date_str) -> (rps_p1, rps_p2, ...)，
    供 signal.find_signals / check_latest 使用。

对齐方式（关键正确性保证）：
    以全市场并集交易日历为全局索引。股票 c 在全局日 gj 的 N 日回报 =
    close_mat[c, gj] / close_mat[c, gj-N] - 1（停牌/缺失=NaN，该日不参与排名）。
    这保证不同股票的回报基于**同一日历区间**，截面可比。
    （若用各股票自身 local index-N，停牌股的区间会错位，截面不可比。）
"""
import numpy as np
from typing import Dict, Tuple, Callable, List


def compute_rps_matrix(history_map: Dict, periods: Tuple[int, ...] = (120, 250)):
    """构建全市场横截面 RPS 矩阵。

    Args:
        history_map: {code: StockHistory}（需含 closes 与 dates）
        periods: RPS 周期元组，如 (120, 250)

    Returns:
        all_dates: List[str] 全局交易日历（升序）
        date_to_idx: Dict[str, int]  日期 -> 全局下标
        code_to_ci: Dict[str, int]   代码 -> 矩阵行下标
        rps_matrices: Dict[int, np.ndarray]  period -> (n_codes × (n_dates - period)) 百分位(0~100)
    """
    if not history_map:
        return [], {}, {}, {}
    # 1. 全局交易日历（全市场并集）
    all_dates_set = set()
    for hist in history_map.values():
        ds = getattr(hist, 'dates', None)
        if ds:
            all_dates_set.update(ds)
    all_dates = sorted(all_dates_set)
    date_to_idx = {d: i for i, d in enumerate(all_dates)}
    codes = list(history_map.keys())
    code_to_ci = {c: i for i, c in enumerate(codes)}
    n_codes = len(codes)
    n_dates = len(all_dates)
    if n_dates == 0:
        return [], {}, {}, {}

    # 2. 收盘矩阵 (codes × dates)，停牌/缺失 = NaN
    close_mat = np.full((n_codes, n_dates), np.nan, dtype=float)
    for ci, code in enumerate(codes):
        hist = history_map[code]
        ds = getattr(hist, 'dates', None)
        cs = getattr(hist, 'closes', None)
        if ds is None or cs is None:
            continue
        gidx = np.array([date_to_idx[d] for d in ds if d in date_to_idx], dtype=int)
        closes_arr = np.asarray(cs, dtype=float)
        if len(gidx) == len(closes_arr) and len(gidx):
            close_mat[ci, gidx] = closes_arr

    # 3. 逐 period：回报矩阵 + 逐日百分位排名
    rps_matrices: Dict[int, np.ndarray] = {}
    for p in periods:
        if n_dates <= p:
            rps_matrices[p] = np.full((n_codes, 0), np.nan)
            continue
        denom = close_mat[:, :-p]
        with np.errstate(divide='ignore', invalid='ignore'):
            ret_mat = np.where(denom > 0, close_mat[:, p:] / denom - 1.0, np.nan)
        # close_mat 含 NaN -> ret_mat 对应 NaN（停牌股不参与该日排名）
        rps_mat = np.full_like(ret_mat, np.nan)
        n_cols = ret_mat.shape[1]
        for j in range(n_cols):
            col = ret_mat[:, j]
            valid = ~np.isnan(col)
            nv = int(valid.sum())
            if nv < 20:  # 样本太少不排名（保持 NaN）
                continue
            vals = col[valid]
            # 百分位排名 0~100：argsort 的 argsort 给 0..n-1 序，/(n-1)*100
            order = vals.argsort(kind='mergesort')
            ranks = np.empty(nv, dtype=float)
            ranks[order] = np.arange(nv, dtype=float)
            pcts = ranks / (nv - 1) * 100.0
            out_col = np.full(n_codes, np.nan)
            out_col[valid] = pcts
            rps_mat[:, j] = out_col
        rps_matrices[p] = rps_mat
    return all_dates, date_to_idx, code_to_ci, rps_matrices


def make_rps_lookup(all_dates: List[str], date_to_idx: Dict[str, int],
                    code_to_ci: Dict[str, int], rps_matrices: Dict[int, np.ndarray],
                    periods: Tuple[int, ...] = (120, 250)) -> Callable:
    """生成 (code, date_str) -> tuple(rps_p1, rps_p2, ...) or None 的查找函数。

    rps_mat 的列 j 对应全局日 j+p（回报 = close[j+p]/close[j]-1）。
    故全局日 gj 的 RPS 取自列 gj-p。
    """
    def lookup(code: str, date_str: str):
        ci = code_to_ci.get(code)
        if ci is None:
            return None
        gj = date_to_idx.get(date_str)
        if gj is None:
            return None
        out = []
        for p in periods:
            mat = rps_matrices.get(p)
            if mat is None or mat.shape[1] == 0:
                return None
            col = gj - p
            if col < 0 or col >= mat.shape[1]:
                return None
            v = mat[ci, col]
            if np.isnan(v):
                return None
            out.append(float(v))
        return tuple(out)
    return lookup
