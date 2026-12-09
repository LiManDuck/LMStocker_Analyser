#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""前端站点生成 —— 策略生成器基类与通用工具。"""
import os
import csv
import json
import glob
from typing import Dict, List, Optional, Tuple

import numpy as np


def normalize_stats(obj: Dict) -> Dict:
    """把两种回测 stats.json 归一成统一指标。"""
    if not obj:
        return {}
    # 形式A: 通用 pipeline (test/backtest_<name>_stats.json)
    if 'realized' not in obj:
        m = {
            'total_signals': obj.get('total_signals'),
            'valid': obj.get('valid_signals'),
            'win_rate': obj.get('win_rate'),
            'avg_return_pct': obj.get('avg_return_pct'),
            'median_return_pct': obj.get('median_return_pct'),
            'max_return_pct': obj.get('max_return_pct'),
            'min_return_pct': obj.get('min_return_pct'),
            'sharpe': obj.get('sharpe'),
        }
        if m['win_rate'] is not None and m['win_rate'] <= 1.0:
            m['win_rate'] = round(float(m['win_rate']) * 100, 1)
        return m
    # 形式B: 专项 recall (recall_answer/<dir>/stats.json)
    r = obj.get('realized') or {}
    return {
        'total_signals': obj.get('total_signals') or obj.get('entered'),
        'valid': r.get('valid'),
        'win_rate': round(float(r.get('win_rate', 0)) * 100, 1) if r.get('win_rate') is not None else None,
        'avg_return_pct': r.get('avg_return_pct'),
        'median_return_pct': r.get('median_return_pct'),
        'max_return_pct': r.get('max_return_pct'),
        'min_return_pct': r.get('min_return_pct'),
        'avg_holding_days': r.get('avg_holding_days'),
        'sharpe': r.get('sharpe'),
        'horizons': obj.get('horizons'),
        'per_horizon': obj.get('per_horizon') or {},
        'config': obj.get('config') or {},
        'universe_count': obj.get('universe_count'),
    }


def read_csv_rows(path: str, limit: int = 500) -> Tuple[List[str], List[Dict]]:
    """读 trades.csv -> (columns, rows[dict])。"""
    if not os.path.exists(path):
        return [], []
    with open(path, 'r', encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f)
        cols = reader.fieldnames or []
        rows = []
        for i, row in enumerate(reader):
            if i >= limit:
                break
            rows.append(dict(row))
    return list(cols), rows


def jsonable(obj):
    """把 numpy/NaN 等转成可 JSON 序列化。"""
    if isinstance(obj, dict):
        return {k: jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [jsonable(v) for v in obj]
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating,)):
        v = float(obj)
        return None if (v != v) else v
    if isinstance(obj, float):
        return None if (obj != obj) else obj
    if isinstance(obj, np.ndarray):
        return [jsonable(v) for v in obj.tolist()]
    return obj


def resolve_backtest_stats(obj, repo_root: str) -> Optional[str]:
    """按候选列表解析回测 stats.json 路径。obj 需有 backtest_candidates 属性。"""
    for cand in getattr(obj, 'backtest_candidates', []) or []:
        if cand.startswith('test:'):
            nm = cand[len('test:'):]
            p = os.path.join(repo_root, 'test', 'backtest_%s_stats.json' % nm)
            if os.path.exists(p):
                return p
        else:
            p = os.path.join(repo_root, cand)
            if os.path.exists(os.path.join(p, 'stats.json')):
                return os.path.join(p, 'stats.json')
    return None


def backtest_trades_path(stats_path: str) -> str:
    if os.path.basename(stats_path) == 'stats.json':
        return os.path.join(os.path.dirname(stats_path), 'trades.csv')
    return stats_path.replace('_stats.json', '_trades.csv')


class BuildContext:
    def __init__(self, out_dir, history_map, bench_closes, minute_map, code2name,
                 chart_top=60, backtest_chart_top=30, kline_days=120, repo_root=None,
                 universe_codes=None):
        self.universe_codes = list(universe_codes) if universe_codes else list(history_map.keys())
        self.out_dir = out_dir
        self.history_map = history_map
        self.bench_closes = bench_closes
        self.minute_map = minute_map
        self.code2name = code2name
        self.chart_top = chart_top
        self.backtest_chart_top = backtest_chart_top
        self.kline_days = kline_days
        self.repo_root = repo_root or os.getcwd()

    def asset_dir(self, strategy, kind='charts'):
        d = os.path.join(self.out_dir, 'assets', kind, strategy)
        os.makedirs(d, exist_ok=True)
        return d


class BaseGenerator:
    """通用策略生成器：选股用 registry 的 compute()，回测读 recall/test 产物。"""

    name = ''
    display = ''
    # 回测产物候选（按优先级），支持 'test:<name>' 与相对 repo 的 recall 目录
    backtest_candidates: List[str] = []
    # 选股用的策略名（默认=name）
    strategy_name = ''

    def __init__(self, ctx: BuildContext):
        self.ctx = ctx
        self.sname = self.strategy_name or self.name

    # ---------- 选股 ----------
    def compute_selection(self) -> List:
        from src.analysis.strategies.registry import get_strategy
        s = get_strategy(self.sname)
        if s is None:
            return []
        out = []
        for code in self.ctx.universe_codes:
            hist = self.ctx.history_map.get(code)
            if hist is None:
                continue
            try:
                r = s.compute(code, hist, self.ctx.bench_closes)
            except Exception:
                r = None
            if r is not None:
                out.append(r)
        out.sort(key=lambda r: r.score, reverse=True)
        return out

    def build_selection(self) -> Dict:
        results = self.compute_selection()
        if not results:
            return self._selection_from_history()
        top = results[:self.ctx.chart_top]
        stocks = []
        from front.charts import render_kline
        cdir = self.ctx.asset_dir(self.name, 'charts')
        for i, r in enumerate(top):
            hist = self.ctx.history_map.get(r.code)
            png = os.path.join(cdir, '%s.png' % r.code)
            ok = render_kline(r.code, self.ctx.code2name.get(r.code, ''), hist, png,
                              days=self.ctx.kline_days,
                              title_suffix='评分 %.2f' % r.score)
            vals = r.values or {}
            stocks.append({
                'rank': i + 1,
                'code': r.code,
                'name': self.ctx.code2name.get(r.code, ''),
                'price': round(float(np.asarray(hist.closes)[-1]), 2) if hist is not None and len(hist.closes) else 0.0,
                'score': round(float(r.score), 3),
                'detail': r.detail or '',
                'values': {k: jsonable(v) for k, v in list(vals.items())[:14]},
                'chart': 'assets/charts/%s/%s.png' % (self.name, r.code) if ok else '',
                'intraday': [],
            })
        return {
            'strategy': self.name,
            'display': self.display,
            'scan_date': None,
            'count': len(results),
            'stocks': stocks,
            'kind': 'selection',
        }

    def _selection_from_history(self) -> Dict:
        """当前无实时信号时，回退展示回测里最近的历史信号。"""
        from front.charts import render_kline
        src = self.load_backtest_source()
        if not src:
            return {'strategy': self.name, 'display': self.display, 'scan_date': None,
                    'count': 0, 'stocks': [], 'kind': 'selection',
                    'note': '当前无实时信号，且无回测数据可回退'}
        _sp, columns, rows = src
        dated = []
        for row in rows:
            d = row.get('signal_date') or row.get('signal_date_b') or row.get('buy_date') or ''
            if d:
                dated.append((d, row))
        dated.sort(key=lambda x: x[0], reverse=True)
        seen, picked = set(), []
        for d, row in dated:
            key = (str(row.get('code', '')).zfill(6), d)
            if key in seen:
                continue
            seen.add(key)
            picked.append((d, row))
            if len(picked) >= self.ctx.chart_top:
                break
        cdir = self.ctx.asset_dir(self.name, 'charts')
        stocks = []
        for i, (d, row) in enumerate(picked):
            code = str(row.get('code', '')).zfill(6)
            hist = self.ctx.history_map.get(code)
            png = os.path.join(cdir, '%s_%s.png' % (code, d.replace('-', '')))
            ok = render_kline(code, row.get('name', ''), hist, png, days=self.ctx.kline_days,
                              title_suffix='历史信号 %s' % d)
            rv = row.get('ret_pct') or row.get('forward_return_pct') or ''
            stocks.append({
                'rank': i + 1, 'code': code, 'name': row.get('name', ''),
                'price': round(float(np.asarray(hist.closes)[-1]), 2) if hist is not None and len(hist.closes) else 0.0,
                'score': None, 'detail': '历史信号日 %s · 回测收益 %s%%' % (d, rv),
                'values': {}, 'chart': 'assets/charts/%s/%s_%s.png' % (self.name, code, d.replace('-', '')) if ok else '',
                'intraday': [], 'is_historical': True,
            })
        return {'strategy': self.name, 'display': self.display,
                'scan_date': picked[0][0] if picked else None, 'count': len(stocks),
                'stocks': stocks, 'kind': 'selection', 'is_historical': True,
                'note': '当前无实时信号，以下为该策略回测中最近的历史信号（仅供参考，非今日选股）'}

    # ---------- 回测 ----------
    def load_backtest_source(self):
        stats_path = self.locate_backtest()
        if not stats_path:
            return None
        base_dir = os.path.dirname(stats_path)
        with open(stats_path, 'r', encoding='utf-8') as f:
            raw = json.load(f)
        columns, rows = read_csv_rows(backtest_trades_path(stats_path), limit=400)
        return stats_path, columns, rows

    def locate_backtest(self) -> Optional[str]:
        return resolve_backtest_stats(self, self.ctx.repo_root)
        return None

    def build_backtest(self) -> Dict:
        stats_path = self.locate_backtest()
        if not stats_path:
            return {'strategy': self.name, 'display': self.display, 'available': False,
                    'stats': {}, 'columns': [], 'rows': [], 'kind': 'backtest'}
        base_dir = os.path.dirname(stats_path)
        with open(stats_path, 'r', encoding='utf-8') as f:
            raw = json.load(f)
        stats = normalize_stats(raw)
        # 两种命名：recall 目录用 trades.csv；test/ 用 backtest_<name>_trades.csv
        if os.path.basename(stats_path) == 'stats.json':
            trades_path = os.path.join(base_dir, 'trades.csv')
        else:
            trades_path = stats_path.replace('_stats.json', '_trades.csv')
        columns, rows = read_csv_rows(trades_path, limit=400)
        tag = os.path.basename(base_dir) if os.path.basename(stats_path) == 'stats.json' else 'test'
        # 回测结果 K 线（按收益降序取前 N）
        from front.charts import render_kline
        cdir = self.ctx.asset_dir(self.name, 'backtest_charts')
        def _ret(row):
            try:
                return float(row.get('ret_pct') or row.get('forward_return_pct') or -1e9)
            except Exception:
                return -1e9
        ranked = sorted(rows, key=_ret, reverse=True)
        chart_map = {}
        for row in ranked:
            code = str(row.get('code', '')).zfill(6)
            if code in chart_map:
                continue
            if len(chart_map) >= self.ctx.backtest_chart_top:
                break
            hist = self.ctx.history_map.get(code)
            if hist is None:
                continue
            sd = row.get('signal_date') or row.get('signal_date_b') or row.get('buy_date') or ''
            # 信号日标记（相对切片位置）
            markers = []
            try:
                dates = list(getattr(hist, 'dates', None) or [])
                n = len(dates)
                start = max(0, n - max(self.ctx.kline_days, 30))
                if sd in dates:
                    rel = dates.index(sd) - start
                    if rel >= 0:
                        markers.append({'index': rel, 'kind': 'signal', 'tag': 'S', 'label': '信号'})
            except Exception:
                markers = []
            png = os.path.join(cdir, '%s_%s.png' % (code, str(sd).replace('-', '')))
            rv = row.get('ret_pct') or row.get('forward_return_pct') or ''
            ok = render_kline(code, row.get('name', ''), hist, png, days=self.ctx.kline_days,
                              title_suffix='回测 收益%s%%' % rv, markers=markers)
            if ok:
                chart_map[code] = 'assets/backtest_charts/%s/%s_%s.png' % (self.name, code, str(sd).replace('-', ''))
        for row in rows:
            code = str(row.get('code', '')).zfill(6)
            row['chart'] = chart_map.get(code, '')
        return {
            'strategy': self.name,
            'display': self.display,
            'available': True,
            'source': tag,
            'stats': jsonable(stats),
            'columns': columns,
            'rows': jsonable(rows),
            'kind': 'backtest',
        }
