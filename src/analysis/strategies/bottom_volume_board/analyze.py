#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""底部爆量首板策略 —— 「后续是否启动连板」事后分析（迭代优化工具）。

对每个历史信号（震荡期某日）向后看 horizon 日：
  - 是否启动连板（连续两日涨停）？记录 连板率、启动日、连板高度（几个板）。
  - 有连板：卖出价 = 连板后第一个「非涨停日」的收盘价；收益 = 卖出价/次日开盘 - 1。
  - 无连板：若中途跌破首板开盘价 → 止损（按该价）；否则 horizon 末收盘计（仍持有）。
"""
from typing import Dict, List, Optional
import numpy as np

from .config import BottomVolumeConfig
from .signal import find_signals, _prepare


def analyze_code(code, history, cfg, horizon=30) -> List[Dict]:
    p = _prepare(code, history, cfg)
    if p is None:
        return []
    closes, opens, lows = p['closes'], p['opens'], p['lows']
    lu, dates, n = p['lu'], p['dates'], p['n']
    out = []
    seen_boards = set()
    for sig in find_signals(code, history, cfg, restrict_recent=False):
        sb_key = sig.values.get('board_index')
        if sb_key in seen_boards:
            continue  # 同一次首板只取首个信号（去重）
        seen_boards.add(sb_key)
        t = sig.signal_index
        if t + 2 >= n or opens[t+1] <= 0 or opens[t+1] >= closes[t] * 1.095:
            continue
        entry = float(opens[t+1])
        v = sig.values
        board_open = v['board_open']
        end = min(n - 1, t + horizon)
        # 找连板：从 t+1 开始，第一个 i 满足 lu[i] and lu[i-1]
        lianban_start = -1
        for i in range(t + 1, end + 1):
            if lu[i] and lu[i - 1]:
                lianban_start = i - 1
                break
        rec = dict(v)
        rec.update({'code': code, 'signal_date': sig.signal_date, 'buy_date': dates[t+1], 'buy_price': entry, 'signal_close': round(float(closes[t]), 2)})
        if lianban_start > 0:
            # 连板序列高度
            k = lianban_start
            boards = 0
            while k + 1 <= end and lu[k + 1]:
                boards += 1
                k += 1
            boards += 1
            # 连板结束后第一个非涨停日
            exit_idx = k + 1 if k + 1 <= n - 1 else k
            exit_price = float(closes[exit_idx])
            rec.update({'hit_lianban': True, 'lianban_start_date': dates[lianban_start],
                        'lianban_boards': boards, 'exit_date': dates[exit_idx] if exit_idx < len(dates) else str(exit_idx),
                        'exit_reason': 'lianban_end', 'ret_pct': round((exit_price / entry - 1.0) * 100.0, 2)})
        else:
            # 止损检查
            stop_level = board_open * (1.0 - cfg.break_tolerance_pct / 100.0)
            stop_idx = -1
            for i in range(t + 2, end + 1):
                if float(lows[i]) < stop_level:
                    stop_idx = i
                    break
            if stop_idx > 0:
                rec.update({'hit_lianban': False, 'exit_date': dates[stop_idx], 'exit_reason': 'stop_loss',
                            'ret_pct': round((min(stop_level, float(opens[stop_idx])) / entry - 1.0) * 100.0, 2)})
            else:
                rec.update({'hit_lianban': False, 'exit_date': dates[end] if end < len(dates) else str(end),
                            'exit_reason': 'hold_end', 'ret_pct': round((float(closes[end]) / entry - 1.0) * 100.0, 2)})
        out.append(rec)
    return out


def summarize(records: List[Dict]) -> Dict:
    if not records:
        return {'n': 0}
    hits = [r for r in records if r.get('hit_lianban')]
    rets = np.array([r['ret_pct'] for r in records], dtype=float)
    hit_rets = np.array([r['ret_pct'] for r in hits], dtype=float) if hits else np.array([])
    return {
        'n': len(records), 'hit_lianban': len(hits),
        'hit_rate': round(len(hits) / len(records) * 100, 1),
        'avg_ret': round(float(np.mean(rets)), 2),
        'median_ret': round(float(np.median(rets)), 2),
        'avg_ret_when_hit': round(float(np.mean(hit_rets)), 2) if hits else 0.0,
        'avg_boards': round(float(np.mean([r['lianban_boards'] for r in hits])), 1) if hits else 0.0,
        'stop_loss_n': sum(1 for r in records if r.get('exit_reason') == 'stop_loss'),
    }
