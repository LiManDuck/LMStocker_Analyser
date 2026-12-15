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


def resolve_candidate(cand: str, repo_root: str) -> Optional[str]:
    """解析单个候选 -> stats.json 路径。"""
    if cand.startswith('test:'):
        nm = cand[len('test:'):]
        p = os.path.join(repo_root, 'test', 'backtest_%s_stats.json' % nm)
        return p if os.path.exists(p) else None
    p = os.path.join(repo_root, cand)
    sp = os.path.join(p, 'stats.json')
    return sp if os.path.exists(sp) else None


def resolve_backtest_stats(obj, repo_root: str) -> Optional[str]:
    """按候选列表解析回测 stats.json 路径。obj 需有 backtest_candidates 属性。"""
    for cand in getattr(obj, 'backtest_candidates', []) or []:
        p = resolve_candidate(cand, repo_root)
        if p:
            return p
    return None


def backtest_trades_path(stats_path: str) -> str:
    if os.path.basename(stats_path) == 'stats.json':
        return os.path.join(os.path.dirname(stats_path), 'trades.csv')
    return stats_path.replace('_stats.json', '_trades.csv')


def stock_marks(name: str, vals: Dict, hist, row: Optional[Dict] = None) -> Dict:
    """策略专属的 K 线标注（日期标记 + 横向参考线）。供前端画在 K 线上。"""
    marks, lines = [], []
    v = vals or {}
    r = row or {}
    dates = list(getattr(hist, 'dates', None) or [])
    last = str(dates[-1]) if dates else ''

    def add(date, label, kind='signal'):
        if date:
            marks.append({'date': str(date)[:10], 'label': label, 'kind': kind})

    if name == 'tiger_capture':
        a = v.get('a_date') or r.get('a_date')
        b = v.get('b_date') or r.get('signal_date_b') or r.get('signal_date_') or r.get('signal_date')

        def _vol_tag(d):
            try:
                idx = dates.index(str(d)[:10])
                return ' %.0f万手' % (float(getattr(hist, 'volumes')[idx]) / 1e4)
            except Exception:
                return ''

        add(a, 'A板' + _vol_tag(a))
        add(b or last, 'B板(信号)' + _vol_tag(b or last))
    elif name == 'railroad_strategy':
        add(last, '信号')
    elif name == 'market_regime_strategy':
        add(last, '信号')
    elif name == 'weak_to_strong':
        add(last, '竞价信号')
        yc = v.get('y_close')
        if isinstance(yc, (int, float)):
            lines.append({'label': '昨日收盘', 'value': round(float(yc), 3)})
    elif name == 'bottom_volume_board':
        add(v.get('board_date'), '首板')
        if isinstance(v.get('board_open'), (int, float)):
            lines.append({'label': '首板开盘(止损)', 'value': round(float(v['board_open']), 3)})
        add(last, '信号')
    elif name == 'offensive_intraday':
        for d in str(v.get('window_dates', '')).split(','):
            if d:
                add(d, '窗口')
    elif name.startswith('ref_'):
        # 参考策略：信号日 = 最后一根K线（数据日）；叠加策略自身的参考线
        add(last, '信号')
        _ref_lines = (
            ('ma5', 'MA5'), ('ma10', 'MA10'), ('ma20', 'MA20'), ('ma25', 'MA25'),
            ('ma60', 'MA60'), ('platform_high', '平台高点'), ('platform_low', '平台低点'),
            ('roll_high', '120日高点'), ('half_price', '上影50%'), ('high_max', '上市最高'),
            ('board_open', '首板开盘'), ('y_close', '昨收'), ('r_price', '阻力R'),
        )
        for _k, _lb in _ref_lines:
            _x = v.get(_k)
            if isinstance(_x, (int, float)) and not (isinstance(_x, float) and _x != _x):
                lines.append({'label': _lb, 'value': round(float(_x), 3)})
                if len(lines) >= 3:
                    break
    return {'marks': marks, 'lines': lines}


UNIVERSE_LABEL = {'csi300': '沪深300', 'a_share': '全A股', 'a_share_etf': '全A股+ETF',
                  'main_board': '主板'}


def version_note(name: str, tag: str, raw: Dict) -> str:
    """把回测版本的配置翻译成一句可读的语义说明（前端展示）。"""
    cfg = (raw.get('config') or raw.get('tiger_capture_config')
           or raw.get('railroad_config') or {})
    ret = raw.get('return_config') or {}
    uni = tag.split('__')[0] if '__' in tag else ''
    bits = []
    if uni:
        bits.append('股票池=%s' % UNIVERSE_LABEL.get(uni, uni))
    if name == 'tiger_capture':
        bits.append('双涨停间隔=%s~%s日' % (cfg.get('min_interval_days', '?'), cfg.get('max_interval_days', '?')))
        bits.append('破位容差=%s%%' % cfg.get('break_tolerance_pct', '?'))
        if cfg.get('mid_high_tolerance_pct') is not None:
            bits.append('中间高点容差=%s%%' % cfg.get('mid_high_tolerance_pct'))
        if cfg.get('sideways_lookback'):
            bits.append('横盘%s日/振幅%s%%' % (cfg.get('sideways_lookback'), cfg.get('sideways_range_pct')))
        if cfg.get('exclude_yiziban'):
            bits.append('剔除一字板')
        bits.append('回撤止损=%s%%' % cfg.get('drop_exit_pct', '?'))
        if cfg.get('drop_green_exit_pct') is not None:
            bits.append('阴线止损=%s%%' % cfg.get('drop_green_exit_pct'))
    elif name == 'railroad_strategy':
        bits.append('RPS120+RPS250≥%s' % cfg.get('rps_sum_min', '?'))
        bits.append('20日最大回撤≤%s' % cfg.get('max_drawdown_20d', '?'))
        bits.append('距250日高≥%s' % cfg.get('close_to_250d_high_min', '?'))
        bits.append('信号去重=%s日' % cfg.get('signal_dedup_bars', '?'))
        if ret:
            bits.append('买入=%s / 卖出=%s' % (ret.get('buy_mode', '?'), ret.get('sell_mode', '?')))
    elif name == 'market_regime_strategy':
        bits.append('信号阈值=%s' % cfg.get('signal_threshold', '?'))
        bits.append('退出=%s' % cfg.get('exit_mode', '?'))
        bits.append('最大持有=%s日' % cfg.get('max_hold_days', '?'))
        bits.append('去重=%s日' % cfg.get('dedup_days', '?'))
    elif name == 'weak_to_strong':
        bits.append('高开≥%s%%' % cfg.get('open_up_pct', '?'))
        bits.append('量比≥%s' % cfg.get('vol_ratio', '?'))
        bits.append('持有=%s日' % cfg.get('max_hold_days', '?'))
        bits.append('退出=%s' % cfg.get('exit_mode', '?'))
    elif name.startswith('ref_'):
        from src.analysis.strategies.registry import get_strategy
        st = get_strategy(name)
        if st:
            bits.append('参考策略: %s' % (st.description or st.display_name or name))
        if raw.get('total_signals') is not None:
            wr = raw.get('win_rate')
            try:
                wr = float(wr)
                wr = wr * 100 if wr <= 1 else wr
                bits.append('信号%d · 胜率%.1f%%' % (int(raw.get('total_signals', 0)), wr))
            except Exception:
                pass
    else:
        for k in ('signal_threshold', 'open_up_pct', 'max_hold_days', 'exit_mode', 'max_drawdown_20d'):
            if cfg.get(k) is not None:
                bits.append('%s=%s' % (k, cfg.get(k)))
    return ' | '.join(bits) if bits else tag


class BuildContext:
    def __init__(self, out_dir, history_map, bench_closes, minute_map, code2name,
                 chart_top=60, backtest_chart_top=30, kline_days=120, repo_root=None,
                 universe_codes=None, bench_dates=None):
        self.universe_codes = list(universe_codes) if universe_codes else list(history_map.keys())
        self.out_dir = out_dir
        self.history_map = history_map
        self.bench_closes = bench_closes
        self.bench_dates = list(bench_dates or [])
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
    def _bench_payload(self):
        """基准指数（大盘）序列，供 K 线叠加对比。"""
        try:
            bd = list(getattr(self.ctx, 'bench_dates', None) or [])
            bc = self.ctx.bench_closes
            if not bd or bc is None or len(bd) != len(bc):
                return None
            n = max(30, self.ctx.kline_days)
            return {'name': '沪深300', 'dates': [str(x) for x in bd[-n:]],
                    'close': [round(float(x), 3) for x in bc[-n:]]}
        except Exception:
            return None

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

    def build_selection(self, allow_fallback: bool = True) -> Dict:
        results = self.compute_selection()
        if not results:
            if not allow_fallback:
                return {'strategy': self.name, 'display': self.display, 'scan_date': None,
                        'count': 0, 'stocks': [], 'kind': 'selection', 'note': '当日无信号'}
            return self._selection_from_history()
        top = results[:self.ctx.chart_top]
        stocks = []
        from front.charts import kline_payload
        for i, r in enumerate(top):
            hist = self.ctx.history_map.get(r.code)
            vals = r.values or {}
            stocks.append({
                'rank': i + 1,
                'code': r.code,
                'name': self.ctx.code2name.get(r.code, ''),
                'price': round(float(np.asarray(hist.closes)[-1]), 2) if hist is not None and len(hist.closes) else 0.0,
                'score': round(float(r.score), 3),
                'detail': r.detail or '',
                'values': {k: jsonable(v) for k, v in list(vals.items())[:24]},
                'kline': kline_payload(hist, days=self.ctx.kline_days,
                                       ma_periods=getattr(self, 'ma_periods', None)),
                'intraday': [],
                **stock_marks(self.name, vals, hist),
            })
        return {
            'strategy': self.name,
            'display': self.display,
            'scan_date': None,
            'count': len(results),
            'stocks': stocks,
            'kind': 'selection',
            'benchmark': self._bench_payload(),
        }

    def _selection_from_history(self) -> Dict:
        """当前无实时信号时，回退展示回测里最近的历史信号。"""
        from front.charts import kline_payload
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
        uni = set(self.ctx.universe_codes)
        dated = [(d, row) for d, row in dated if str(row.get('code', '')).zfill(6) in uni]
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
        stocks = []
        for i, (d, row) in enumerate(picked):
            code = str(row.get('code', '')).zfill(6)
            hist = self.ctx.history_map.get(code)
            rv = row.get('ret_pct') or row.get('forward_return_pct') or ''
            stocks.append({
                'rank': i + 1, 'code': code, 'name': row.get('name', ''),
                'price': round(float(np.asarray(hist.closes)[-1]), 2) if hist is not None and len(hist.closes) else 0.0,
                'score': None, 'detail': '历史信号日 %s · 回测收益 %s%%' % (d, rv),
                'values': {k: jsonable(v) for k, v in list((row or {}).items())[:24]},
                'kline': kline_payload(hist, days=self.ctx.kline_days,
                                       ma_periods=getattr(self, 'ma_periods', None)),
                'intraday': [], 'is_historical': True,
                **stock_marks(self.name, row or {}, hist, row=row),
            })
        return {'strategy': self.name, 'display': self.display,
                'scan_date': picked[0][0] if picked else None, 'count': len(stocks),
                'stocks': stocks, 'kind': 'selection', 'is_historical': True,
                'benchmark': self._bench_payload(),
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

    def _load_version(self, stats_path: str) -> Optional[Dict]:
        from front.charts import kline_payload
        base_dir = os.path.dirname(stats_path)
        try:
            with open(stats_path, 'r', encoding='utf-8') as f:
                raw = json.load(f)
        except Exception:
            return None
        stats = normalize_stats(raw)
        if os.path.basename(stats_path) == 'stats.json':
            trades_path = os.path.join(base_dir, 'trades.csv')
            tag = os.path.basename(base_dir)
        else:
            trades_path = stats_path.replace('_stats.json', '_trades.csv')
            tag = 'test'
        columns, rows = read_csv_rows(trades_path, limit=400)
        def _ret(row):
            try:
                return float(row.get('ret_pct') or row.get('forward_return_pct') or -1e9)
            except Exception:
                return -1e9
        from front.charts import kline_window_payload
        ranked = sorted(rows, key=_ret, reverse=True)
        # 前 N 行（按收益降序）生成「围绕交易日期」的 K 线窗口，用于展示买卖点。
        # 注意不能再用「最近 120 天」——历史交易的日期会落在窗口之外。
        for row in rows:
            row['signal_date_'] = (row.get('signal_date') or row.get('signal_date_b')
                                   or row.get('a_date') or row.get('buy_date') or '')
            row['kline'] = None
        for row in ranked[:self.ctx.backtest_chart_top]:
            code = str(row.get('code', '')).zfill(6)
            hist = self.ctx.history_map.get(code)
            if hist is None:
                continue
            sig = row.get('signal_date_') or ''
            end_d = (row.get('exit_date') or row.get('sell_date') or row.get('buy_date') or '')
            if not end_d:
                # 火车轨等按 fN 卖出：取最长持有期对应的卖出日
                for k in ('f10_sell_date', 'f5_sell_date', 'f3_sell_date', 'f2_sell_date', 'f1_sell_date'):
                    if row.get(k):
                        end_d = row[k]
                        break
            kp = kline_window_payload(hist, sig, end_d or sig, pad_before=25, pad_after=10,
                                      ma_periods=getattr(self, 'ma_periods', None))
            if kp:
                row['kline'] = kp
        return {'tag': tag, 'label': tag, 'note': version_note(self.name, tag, raw),
                'stats': jsonable(stats), 'columns': columns, 'rows': jsonable(rows)}

    def build_backtest(self) -> Dict:
        versions = []
        for cand in (self.backtest_candidates or []):
            sp = resolve_candidate(cand, self.ctx.repo_root)
            if not sp:
                continue
            v = self._load_version(sp)
            if v:
                versions.append(v)
        if not versions:
            return {'strategy': self.name, 'display': self.display, 'available': False,
                    'versions': [], 'stats': {}, 'columns': [], 'rows': [], 'kind': 'backtest'}
        best = versions[0]
        return {
            'strategy': self.name,
            'display': self.display,
            'available': True,
            'versions': versions,
            'stats': best['stats'],
            'columns': best['columns'],
            'rows': best['rows'],
            'benchmark': self._bench_payload(),
            'kind': 'backtest',
        }
