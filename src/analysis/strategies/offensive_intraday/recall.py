#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""进攻型分时策略回测报告生成器（含 1 分钟分时图内嵌）。

落盘：v1_回测报告.md、trades.csv、stats.json、.images/（1分钟分时图）。
"""
import os
import csv
import json
from datetime import datetime
from typing import Dict, List, Optional

import numpy as np

from src.visualization.candlestick import plot_candlestick
from .backtest import OffensiveIntradayBacktester, OiTrade, OiStats, DEFAULT_HORIZONS
from .formula import extract_pulses


CHART_TOP = 40


def _safe_name(code, date):
    return "%s_%s" % (str(code).replace('/', '_'), str(date).replace('/', '-'))


def write_stats_json(stats, cfg, out_dir, total_codes, total_days):
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, 'stats.json')
    obj = {
        'generated_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'universe_count': total_codes,
        'minute_days': total_days,
        'config': cfg.to_dict(),
        'horizons': stats.horizons,
        'total_signals': stats.total_signals,
        'entered': stats.entered,
        'closed': stats.closed,
        'still_holding': stats.still_holding,
        'realized': stats.realized,
        'per_horizon': stats.per_horizon,
    }
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
    return path


def write_trades_csv(ranked, stats, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, 'trades.csv')
    with open(path, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f)
        header = ['code', 'name', 'signal_date', 'score', 'n_pulses', 'total_amp_pct',
                  'raise_ratio', 'window_ret_pct', 'window_dates', 'buy_date', 'buy_price',
                  'exit_date', 'exit_price', 'exit_reason', 'holding_days', 'ret_pct',
                  'max_gain_pct', 'max_dd_pct']
        header += ['fwd_%d_ret_pct' % T for T in stats.horizons]
        w.writerow(header)
        for t in ranked:
            row = [t.code, t.name, t.signal_date, '%.2f' % t.score, t.n_pulses,
                   '%.2f' % t.total_amp_pct, '%.2f' % t.raise_ratio, '%.2f' % t.window_ret_pct,
                   t.window_dates, t.buy_date, '%.4f' % t.buy_price, t.exit_date,
                   '%.4f' % t.exit_price, t.exit_reason, t.holding_days,
                   '%.4f' % t.ret_pct, '%.4f' % t.max_gain_pct, '%.4f' % t.max_dd_pct]
            for T in stats.horizons:
                v = t.forward.get(T)
                row.append('' if v is None else '%.4f' % v)
            w.writerow(row)
    return path


def write_chart(t, minute_days, chart_dir, cfg):
    """用窗口内 1 分钟数据画分时图（标注脉冲峰）。"""
    if not minute_days:
        return ''
    win_dates = [d for d in t.window_dates.split(',') if d]
    if not win_dates:
        return ''
    dates, opens, highs, lows, closes, vols = [], [], [], [], [], []
    for d in win_dates:
        day = minute_days.get(d)
        if not day:
            continue
        times = day.get('times') or []
        for i in range(len(times)):
            dates.append('%s %s' % (d[5:], times[i]))
            opens.append(float(day['open'][i]))
            highs.append(float(day['high'][i]))
            lows.append(float(day['low'][i]))
            closes.append(float(day['close'][i]))
            vols.append(float(day['volume'][i]))
    if len(closes) < 5:
        return ''
    os.makedirs(chart_dir, exist_ok=True)
    base = _safe_name(t.code, t.signal_date)
    png = os.path.join(chart_dir, base + '.png')
    title = '%s %s  弱转强进攻型分时  收益%+.2f%%' % (t.code, t.name, t.ret_pct)
    hp = '脉冲%d次 总拉升%.1f%% 抬高比%.2f 强弱分%.1f' % (t.n_pulses, t.total_amp_pct, t.raise_ratio, t.score)
    # 标注脉冲峰
    markers = []
    try:
        all_closes = np.array(closes, dtype=float)
        pulses = extract_pulses(all_closes, cfg.pulse_min_pct, cfg.reversal_pct)
        for p in pulses:
            if 0 <= p.peak_idx < len(dates):
                markers.append({'index': p.peak_idx, 'kind': 'signal', 'tag': 'P',
                                'label': '脉冲%+.1f%%' % p.amp_pct, 'price': p.peak_price})
    except Exception:
        pass
    try:
        plot_candlestick(dates, opens, highs, lows, closes, vols,
                         title=title, markers=markers, out_path=png, ma_lines=[],
                         figsize=(14, 7), marker_style='below_axis', hyperparams=hp)
        return '.images/' + base + '.png'
    except Exception as e:
        print('   chart fail %s: %s' % (t.code, e))
        return ''


def _f(t, T):
    v = t.forward.get(T)
    return '-' if v is None else '%+.2f%%' % v


def _conclusion(stats, cfg):
    r = stats.realized
    if not r or r.get('valid', 0) == 0:
        return '无信号, 无法评估.'
    med = r.get('median_return_pct', 0)
    win = r.get('win_rate', 0)
    if win >= 0.55 and med > 0:
        verdict = '进攻型分时信号胜率与中位收益均较优, 有效性较好.'
    elif win >= 0.5:
        verdict = '进攻型分时信号胜率约五成、收益一般(中位 %+.2f%%), 需优化.' % med
    else:
        verdict = '进攻型分时信号胜率与收益均一般, 有效性不足, 需调整公式/阈值.'
    return verdict


def write_report(ranked, stats, cfg, out_dir, total_codes, total_days, chart_list, version='v1'):
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, '%s_回测报告.md' % version)
    L = [
        '# 进攻型分时策略 %s 回测报告（1分钟脉冲）' % version,
        '',
        '- 生成时间: %s' % datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        '- 股票池: %d 只, 分钟数据覆盖: %d 个交易日' % (total_codes, total_days),
        '- 总信号数: %d' % stats.total_signals,
        '',
        '## 策略规则',
        '1. 数据：1 分钟K线（新浪为主，约9个交易日；东财为备），窗口 %d 个交易日。' % cfg.window_days,
        '2. 脉冲：1分钟「低点->高点」拉升 >= %.1f 个点 = 1 次进攻型分时；ZigZag 反转阈值 %.1f%%。' % (cfg.pulse_min_pct, cfg.reversal_pct),
        '3. 进攻型结构：逐波抬高（下一次高点更高 + 回落低点更高）；窗口内脉冲数 >= %d、抬高比例 >= %.2f。' % (cfg.min_pulses, cfg.min_raise_ratio),
        '4. 强弱分 = %.1f*脉冲数 + %.1f*总拉升%% + %.1f*抬高比例（用于排序）。' % (cfg.weight_n, cfg.weight_amp, cfg.weight_struct),
        '5. 买入：信号日次日开盘；卖出：%s。' % ('固定持有 %d 日' % cfg.max_hold_days if getattr(cfg, 'exit_mode', 'fixed_hold') == 'fixed_hold' else '盘中跌-%.1f%%止损' % cfg.drop_exit_pct),
        '',
        '> **数据限制**：免费 1 分钟数据仅约最近 9 个交易日（新浪）/5 个（东财），故本回测窗口远小于「近一年」；如需长历史需付费分钟数据源。',
        '',
        '## 配置',
        '~~~json',
        json.dumps(cfg.to_dict(), ensure_ascii=False, indent=2),
        '~~~',
        '',
        '## 卖出统计（相对信号日次日开盘买入价）',
        '| 指标 | 数值 |',
        '|:--|--:|',
    ]
    r = stats.realized
    if r:
        L += [
            '| 信号数 | %d |' % r.get('valid', 0),
            '| 胜率 | %.0f%% |' % (r.get('win_rate', 0) * 100),
            '| 平均收益 | %+.2f%% |' % r.get('avg_return_pct', 0),
            '| 中位收益 | %+.2f%% |' % r.get('median_return_pct', 0),
            '| 最大盈利 / 最大亏损 | %+.2f%% / %+.2f%% |' % (r.get('max_return_pct', 0), r.get('min_return_pct', 0)),
            '| 超+10%% / 超+20%% | %.0f%% / %.0f%% |' % (r.get('gt10_pct', 0) * 100, r.get('gt20_pct', 0) * 100),
            '| 平均持有 / 中位持有(交易日) | %.1f / %.1f |' % (r.get('avg_holding_days', 0), r.get('median_holding_days', 0)),
            '| 夏普 | %.3f |' % r.get('sharpe', 0),
        ]
    L += ['', '## 各观察期收盘涨幅（相对买入价）',
          '| 观察期(交易日) | 有效 | 胜率 | 平均 | 中位 | 超+10% |',
          '|:--|--:|--:|--:|--:|--:|']
    for T in stats.horizons:
        p = stats.per_horizon.get(T, {})
        L.append('| %d | %d | %.0f%% | %+.2f%% | %+.2f%% | %.0f%% |' % (
            T, p.get('valid', 0), p.get('win_rate', 0) * 100, p.get('avg_return_pct', 0),
            p.get('median_return_pct', 0), p.get('gt10_pct', 0) * 100))
    L += ['', '## 结论', _conclusion(stats, cfg), '',
          '## 股票清单（按强弱分降序，全部 %d 只；另见 trades.csv）' % len(ranked),
          '| 排名 | 代码 | 名称 | 信号日 | 强弱分 | 脉冲数 | 总拉升 | 抬高比 | 窗口涨幅 | 买入日 | 收益 |',
          '|--:|:--|:--|:--|--:|--:|--:|--:|--:|:--|--:|']
    for i, t in enumerate(ranked):
        L.append('| %d | %s | %s | %s | %.1f | %d | %.1f%% | %.2f | %+.2f%% | %s | %+.2f%% |' % (
            i + 1, t.code, t.name, t.signal_date, t.score, t.n_pulses, t.total_amp_pct,
            t.raise_ratio, t.window_ret_pct, t.buy_date, t.ret_pct))
    L += ['', '## 逐笔明细与分时图（按强弱分降序，前 %d 只）' % len(chart_list)]
    for i, (t, img) in enumerate(chart_list):
        L += [
            '### %d. %s %s — 强弱分 %.1f　收益 %+.2f%%' % (i + 1, t.code, t.name, t.score, t.ret_pct),
            '',
            '- 信号日: %s　窗口: %s' % (t.signal_date, t.window_dates),
            '- 脉冲 %d 次　总拉升 %.1f%%　抬高比 %.2f　窗口涨幅 %+.2f%%' % (t.n_pulses, t.total_amp_pct, t.raise_ratio, t.window_ret_pct),
            '- 买入: %s @ %.2f　卖出: %s @ %.2f（%s）' % (t.buy_date, t.buy_price, t.exit_date, t.exit_price, t.exit_reason),
            '',
            '![%s %s](%s)' % (t.code, t.name, img),
            '',
        ]
    L += ['', '_注: 涨幅均相对买入价, 未扣交易成本; 仅供参考, 不构成投资建议._', '']
    with open(path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(L))
    return path


def generate_report(minute_map, daily_map, code2name, cfg, out_dir, version='v1', chart_top=CHART_TOP, horizons=None):
    bt = OffensiveIntradayBacktester(cfg, horizons=horizons)
    trades, stats = bt.run(minute_map, daily_map, code2name)
    ranked = sorted(trades, key=lambda t: t.score, reverse=True)
    os.makedirs(out_dir, exist_ok=True)
    chart_dir = os.path.join(out_dir, '.images')
    import shutil
    if os.path.exists(chart_dir):
        shutil.rmtree(chart_dir)
    os.makedirs(chart_dir, exist_ok=True)
    chart_list = []
    for t in ranked[:chart_top]:
        md = minute_map.get(t.code)
        try:
            img = write_chart(t, md, chart_dir, cfg)
            if img:
                chart_list.append((t, img))
        except Exception as e:
            print('   chart fail %s: %s' % (t.code, e))
    print('charts written: %d' % len(chart_list))
    n_days = max((len(d) for d in minute_map.values()), default=0)
    write_report(ranked, stats, cfg, out_dir, len(minute_map), n_days, chart_list, version)
    write_trades_csv(ranked, stats, out_dir)
    write_stats_json(stats, cfg, out_dir, len(minute_map), 0)
    return ranked, stats
