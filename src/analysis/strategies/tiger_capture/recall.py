#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""tiger_capture 回测报告生成器。

对回测结果(CaptureTrade 列表 + CaptureStats)落盘:
  - total_analysis.md  (配置 + 各 horizon 统计 + 涨幅分布 + 结论 + 逐笔 Top 表)
  - trades.csv         (全部信号逐笔)
  - stats.json         (统计汇总)
"""
import os
import csv
import json
from datetime import datetime
from typing import Dict, List, Optional

from .backtest import CaptureTrade, CaptureStats


TABLE_TOP = 100


def write_stats_json(stats, cfg, out_dir, total_codes):
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, 'stats.json')
    obj = {
        'generated_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'universe_count': total_codes,
        'tiger_capture_config': cfg.to_dict(),
        'horizons': stats.horizons,
        'total_signals': stats.total_signals,
        'entered': stats.entered,
        'per_horizon': stats.per_horizon,
        'max_gain_stats': stats.max_gain_stats,
    }
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
    return path


def write_trades_csv(ranked, stats, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, 'trades.csv')
    with open(path, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f)
        header = ['code', 'name', 'signal_date_b', 'a_date', 'interval',
                  'break_pct', 'b_change_pct', 'buy_date', 'buy_price']
        header += ['fwd_{}_ret_pct'.format(T) for T in stats.horizons]
        header += ['max_gain_120_pct', 'max_dd_120_pct']
        w.writerow(header)
        for t in ranked:
            row = [t.code, t.name, t.signal_date, t.a_date, t.interval,
                   '{:.2f}'.format(t.break_pct), '{:.2f}'.format(t.b_change),
                   t.buy_date, '{:.4f}'.format(t.buy_price)]
            for T in stats.horizons:
                v = t.forward.get(T)
                row.append('' if v is None else '{:.4f}'.format(v))
            row.append('' if t.max_gain_pct_120 is None else '{:.4f}'.format(t.max_gain_pct_120))
            row.append('' if t.max_dd_pct_120 is None else '{:.4f}'.format(t.max_dd_pct_120))
            w.writerow(row)
    return path



def _conclusion(stats):
    h60 = stats.per_horizon.get(60, {})
    h120 = stats.per_horizon.get(120, {})
    mg = stats.max_gain_stats
    if stats.entered == 0:
        return '无信号, 无法评估.'
    lines = []
    if h60.get('valid'):
        lines.append(
            '60个交易日后: {} 个信号中, 胜率 {:.0f}%, 平均 {:.2f}%, 中位 {:.2f}%, '.format(
                h60['valid'], h60['win_rate'] * 100, h60['avg_return_pct'], h60['median_return_pct']) +
            '涨幅超20%占 {:.0f}%, 超50%占 {:.0f}%, 翻倍(超100%)占 {:.0f}%.'.format(
                h60['gt20_pct'] * 100, h60['gt50_pct'] * 100, h60['gt100_pct'] * 100))
    if h120.get('valid'):
        lines.append(
            '120个交易日后: 胜率 {:.0f}%, 平均 {:.2f}%, 中位 {:.2f}%, 超50%占 {:.0f}%, 翻倍占 {:.0f}%.'.format(
                h120['win_rate'] * 100, h120['avg_return_pct'], h120['median_return_pct'],
                h120['gt50_pct'] * 100, h120['gt100_pct'] * 100))
    if mg.get('valid'):
        lines.append(
            '买入后120日内最大涨幅: 中位 {:.2f}%, 超50%占 {:.0f}%, 翻倍占 {:.0f}% (平均最大回撤 {:.2f}%).'.format(
                mg['median_max_gain_pct'], mg['gt50_pct'] * 100, mg['gt100_pct'] * 100, mg['avg_max_dd_pct']))
    med_gain = mg.get('median_max_gain_pct', 0)
    double = mg.get('gt100_pct', 0)
    if med_gain > 40 and double > 0.2:
        verdict = '满足该形态的股票后续整体涨幅较高, 基本符合涨幅很高的预期.'
    elif med_gain > 15:
        verdict = ('满足该形态的股票后续并非都是高涨幅(右尾强但分化大): 中位最大涨幅 %.0f%%, '
                   '翻倍占 %.0f%%, 优质标的涨幅可观但需精选.' % (med_gain, double * 100))
    else:
        verdict = '满足该形态的股票后续涨幅整体一般, 涨幅很高的假设在当前股票池下不成立.'
    return verdict + ' ' + ' '.join(lines)


def write_total_analysis(ranked, stats, cfg, out_dir, total_codes, total_days):
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, 'total_analysis.md')
    L = [
        '# tiger_capture 策略回测报告（底部两次涨停）',
        '',
        '- 生成时间: {}'.format(datetime.now().strftime('%Y-%m-%d %H:%M:%S')),
        '- 股票池: {} 只, 深历史: {} 个交易日(约三年), 买入点: B+1 开盘(B=第二次涨停)'.format(total_codes, total_days),
        '- 总信号数: {}'.format(stats.total_signals),
        '',
        '## 策略规则',
        '1. A = 第一次涨停日, B = 第二次涨停日(按板块: 主板涨停约10%, 创业板/科创板约20%; 无任何成交量要求).',
        '2. 两次涨停间隔: 不少于 {} 个交易日, 不超过 {} 个交易日.'.format(cfg.min_interval_days, cfg.max_interval_days),
        '3. A->B 洗盘期任一日最低价不低于 A 当日开盘价 x (1 - {:.1f}%), 即允许最多 {:.1f} 个点的破位.'.format(cfg.break_tolerance_pct, cfg.break_tolerance_pct),
        '4. 信号日 = B; 买入点 = B+1 开盘. 回测不按固定卖出, 而是观测未来多个交易日的涨幅分布.',
        '',
        '## 配置',
        '```json',
        json.dumps(cfg.to_dict(), ensure_ascii=False, indent=2),
        '```',
        '',
        '## 各观察期涨幅统计(相对 B+1 开盘买入价)',
        '| 观察期(交易日) | 有效 | 胜率 | 平均 | 中位 | 最大 | 最小 | 超+20% | 超+50% | 翻倍(超+100%) |',
        '|:--|--:|--:|--:|--:|--:|--:|--:|--:|--:|',
    ]
    for T in stats.horizons:
        p = stats.per_horizon.get(T, {})
        L.append(
            '| {} | {} | {:.0f}% | {:+.2f}% | {:+.2f}% | {:+.2f}% | {:+.2f}% | {:.0f}% | {:.0f}% | {:.0f}% |'.format(
                T, p.get('valid', 0), p.get('win_rate', 0) * 100,
                p.get('avg_return_pct', 0), p.get('median_return_pct', 0),
                p.get('max_return_pct', 0), p.get('min_return_pct', 0),
                p.get('gt20_pct', 0) * 100, p.get('gt50_pct', 0) * 100, p.get('gt100_pct', 0) * 100))
    mg = stats.max_gain_stats
    L += [
        '',
        '## 120日内最大涨幅/回撤(相对买入价)',
        '| 指标 | 数值 |',
        '|:--|--:|',
        '| 有效信号 | {} |'.format(mg.get('valid', 0)),
        '| 平均最大涨幅 | {:+.2f}% |'.format(mg.get('avg_max_gain_pct', 0)),
        '| 中位最大涨幅 | {:+.2f}% |'.format(mg.get('median_max_gain_pct', 0)),
        '| 超+50%占比 | {:.0f}% |'.format(mg.get('gt50_pct', 0) * 100),
        '| 翻倍(超+100%)占比 | {:.0f}% |'.format(mg.get('gt100_pct', 0) * 100),
        '| 平均最大回撤 | {:+.2f}% |'.format(mg.get('avg_max_dd_pct', 0)),
        '',
        '## 结论',
        _conclusion(stats),
        '',
        '## 逐笔信号 Top {} (按 120日最大涨幅降序; 完整见 trades.csv)'.format(min(TABLE_TOP, len(ranked))),
        '',
        '| 代码 | 名称 | B日(第二次涨停) | A日 | 间隔 | 破位 | B+1买入价 | 20日 | 60日 | 120日 | 250日 | 120日最大涨幅 |',
        '|:--|:--|:--|:--|--:|--:|--:|--:|--:|--:|--:|--:|',
    ]

    def _g(t, T):
        v = t.forward.get(T)
        return '-' if v is None else '{:+.2f}%'.format(v)

    for t in ranked[:TABLE_TOP]:
        mg120 = '' if t.max_gain_pct_120 is None else '{:+.2f}%'.format(t.max_gain_pct_120)
        L.append('| {} | {} | {} | {} | {} | {:.2f}% | {:.2f} | {} | {} | {} | {} | {} |'.format(
            t.code, t.name, t.signal_date, t.a_date, t.interval, t.break_pct,
            t.buy_price, _g(t, 20), _g(t, 60), _g(t, 120), _g(t, 250), mg120))
    L += ['', '_注: 涨幅均相对 B+1 开盘买入价, 未扣交易成本; 破位为负表示洗盘期最低价始终高于A开盘价(未破位). 仅供参考, 不构成投资建议._', '']
    with open(path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(L))
    return path


def generate_report(history_map, code2name, cfg, out_dir, total_days, horizons=None):
    from .backtest import TigerCaptureBacktester
    bt = TigerCaptureBacktester(cfg, horizons=horizons)
    trades, stats = bt.run(history_map, code2name)
    ranked = sorted(trades, key=lambda t: t.max_gain_pct_120 if t.max_gain_pct_120 is not None else -1e9, reverse=True)
    write_total_analysis(ranked, stats, cfg, out_dir, len(history_map), total_days)
    write_trades_csv(ranked, stats, out_dir)
    write_stats_json(stats, cfg, out_dir, len(history_map))
    return ranked, stats

