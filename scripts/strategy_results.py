"""从冻结研究生成每个策略的独立逐版报告。运行 python -m scripts.strategy_results。"""
import argparse
import json
import sqlite3
import zlib
from pathlib import Path

import numpy as np

from front.strategies import REFERENCE_SOURCES, DAILY_NAMES, GENERATORS
from src.analysis.astra import SOURCES
from src.analysis.reliability import block_win, reliability, score_grade
from src.analysis.factor_report import summarize
from src.analysis.strategies.registry import STRATEGY_REGISTRY

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT/'cache/studies'
DOC = ROOT/'docs/strategies'
CONFIG = json.loads((ROOT/'config/research.json').read_text())
CROSS = json.loads((ROOT/'docs/research/astra-20261216/cross.json').read_text())
PERIODS = {'train':'训练','validation':'验证','test':'复查'}


def location(k):
    if k in SOURCES:
        return 'astra',SOURCES[k][0],CONFIG['reference_runs']['Astra']
    if k in DAILY_NAMES:
        return 'core',GENERATORS[k].display,CONFIG['overrides'].get(k,CONFIG['run'])
    origin = REFERENCE_SOURCES.get(k)
    label = STRATEGY_REGISTRY[k].display_name.removeprefix('参考·')
    return (origin or 'legacy').lower(), label,CONFIG.get('reference_overrides',{}).get(k,CONFIG['reference_runs'].get(origin,'ref-s1-20261216'))


def num(x):
    return '—' if x is None else f'{x:.2f}'


def ci(bounds):
    return '—' if bounds is None else ' 至 '.join(map(num,bounds))


def rate(a):
    n = a['n']
    if not n:
        return None
    if 'wins' not in a:
        return a['win']
    return ((20000*a['wins']+n)//(2*n))/100


def metrics(a):
    return f"{a['days']} | {a['n']} | {num(rate(a))} | {ci(a.get('ci'))} | {num(a.get('median'))} | {num(a.get('tail'))}"


def front_grades(rows, cuts, lo, hi, calendar):
    """按已冻结的原排名与原分交叉。无收益的前三不能让第四名补位。"""
    bands = [[] for _ in range(5)] if cuts else []
    if not bands:
        return []
    dates = [d for d in calendar if lo <= d < hi]
    for r in rows:
        if (lo <= r['day'] < hi and r['rank'] <= 3
                and '5' in r and r['5'][0] < hi):
            bands[score_grade(r['score'],cuts)-1].append(r)
    def stats(g):
        return dict(summarize(g, hi), wins=sum(r['5'][1]>0 for r in g))
    return [(stats([r for r in g if r['rank']==1]), stats(g), block_win(g,dates))
            for g in bands]


def render(k,title,summary,v,directory,calendar):
    tag = v['tag']
    note = v['note']
    if k=='weak_to_strong':
        note = note.replace('当日量比','昨日量比')
    if k.startswith('tiger'):
        note = note.replace('当日量比','B/A 量比')
    run = summary['run']
    out = directory/'results'/run
    out.mkdir(exist_ok=True,parents=True)
    rows = [r for y in v['years'] for r in json.loads((DATA/run/k/f'{tag}-{y}.json').read_text())]
    if 'cuts' not in v:
        lo,hi = summary['periods']['train']
        scores = [r['score'] for r in rows if lo<=r['day']<hi]
        v['cuts'] = np.quantile(scores,[.2,.4,.6,.8]).tolist() if scores else []
        for p in PERIODS:
            lo,hi = summary['periods'][p]
            v['periods'][p]['reliability'] = reliability(
                [r for r in rows if lo<=r['day']<hi],hi,v['cuts'],[d for d in calendar if lo<=d<hi])
    prefix = f"https://tocker-front.limanduck.workers.dev/data/studies/{run}/{k}"
    lines = [f'# {title} · {tag}', '', '[策略详情](../../README.md) · [统一口径](../../../../README.md) · '
             f'[批次原始摘要]({prefix}/summary.json)', '',
             f"批次 `{run}`，日线 {summary['start']} 至 {summary['end']}，行情 SHA256 `{summary['digest']}`。",
             '', note, '',
             '入场为'+('信号日开盘，仅作参考' if k=='weak_to_strong' and summary.get('entry_rule')!='next_open' else '下个交易日开盘')+
             f"，往返扣 {summary['cost']} 个百分点。先排再判可观察性，缺失不补位。以下为入场后第 5 个交易日收盘结果，收益与胜率单位为 %。", '',
             '训练期原始分数的四个分界为 '+('、'.join(f'{x:.6g}' for x in v['cuts'])+'。等于边界归入较低档。' if v['cuts'] else '空，无法校准。'),
             '', '| 分期 | 位置 | 日数 | 笔数 | 胜率 | Wilson 95% | 中位数 | 下十分位 |',
             '|---|---|---:|---:|---:|---|---:|---:|']
    notes = []
    for p,period in PERIODS.items():
        s = v['periods'][p]
        t = s['reliability']
        for label,g in [('榜首',t['first']),('前三',t['three']),*((f'档 {i}',x) for i,x in enumerate(t['grades'],1))]:
            lines.append(f'| {period} | {label} | {metrics(g)} |')
        band = t['grades']
        enough = band and min(band[0]['days'],band[-1]['days'])>=30
        check = (f"高低档胜率差 {band[-1]['win']-band[0]['win']:+.2f} 个百分点" if enough else '高低档有效日数不足')
        notes.append(f"- {period}共 {s['signals']} 条，开盘近涨停 {s['blocked']} 条。前三胜率分块区间 {ci(t['three'].get('block'))}。{check}。")
    lines += ['', *notes, '', '## 前排按评分分档', '']
    if v['cuts']:
        lines += ['沿用上表训练界限，仅取当日原榜首或原前三。前三胜率按 20 个交易日分块抽样，少于 30 个有效日不估区间。同分不拆档。','',
                  '| 分期 | 档 | 榜首日数 | 榜首胜率 | 榜首中位数 | 前三日数 | 前三笔数 | 前三胜率 | 前三分块 95% | 前三中位数 | 前三下十分位 |',
                  '|---|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|']
        for p,period in PERIODS.items():
            results = front_grades(rows,v['cuts'],*summary['periods'][p],calendar)
            t = v['periods'][p]['reliability']
            for j,group in enumerate(('first','three')):
                if sum(b[j]['n'] for b in results) != t[group]['n']:
                    raise ValueError(f'分档数与原始排名不符 {k} {tag} {p} {group}')
            for i,(a,b,interval) in enumerate(results,1):
                lines.append(f"| {period} | {i} | {a['days']} | {num(rate(a))} | {num(a.get('median'))} | "
                             f"{b['days']} | {b['n']} | {num(rate(b))} | {ci(interval)} | {num(b.get('median'))} | {num(b.get('tail'))} |")
    else:
        lines.append('缺训练样本，保留原排名。未使用验证或复查数据反推分档。')
    lines += ['', '## 前三分期限', '', '| 分期 | 入场后交易日 | 样本 | 胜率 | 中位数 | 下十分位 | 平均净收益 |','|---|---:|---:|---:|---:|---:|---:|']
    for p,period in PERIODS.items():
        for n,z in v['periods'][p]['top'].items():
            if n=='5':
                z = dict(z,win=rate(v['periods'][p]['reliability']['three']))
            lines.append(f"| {period} | {n} | {z['n']} | "+' | '.join(num(z.get(k)) for k in ('win','median','tail','mean'))+' |')
    if v.get('exit_rule'):
        lines += ['', '## 首触涨停或跌破买价 95%', '',
                  f"{summary['minute_source']}，分钟范围 {' 至 '.join(summary['minute_dates'])}，"
                  f"{summary['minute']} 只。信号指纹 `{summary['minute_digest']}`。",
                  '', '买入日触发顺延至下一可卖日开盘，跳空按开盘，一字跌停或停牌继续等。未触发取入场后第 5 日收盘。'
                  '只配对同段五日已满且实际退出可见的记录。普通主板按昨收上下 10% 估算，价格取分，未模拟排队。', '',
                  '| 分期 | 位置 | 日数 | 笔数 | 固定胜率 | 动态胜率 | 动态 Wilson 95% | 固定中位数 | 动态中位数 | 动态下十分位 |',
                  '|---|---|---:|---:|---:|---:|---|---:|---:|---:|']
        reasons=[]
        for p,period in PERIODS.items():
            x=v['periods'][p]['exit']
            for label,g in [('榜首',x['first']),('前三',x['three']),('全部',x['all']),
                            *((f'档 {i}',g) for i,g in enumerate(x['grades'],1))]:
                a,b=g.get('fixed',{}),g.get('rule',{})
                lines.append(f"| {period} | {label} | {g['days']} | {g['n']} | {num(a.get('win'))} | {num(b.get('win'))} | "
                             f"{ci(b.get('ci'))} | {num(a.get('median'))} | {num(b.get('median'))} | {num(b.get('tail'))} |")
            counts='、'.join(f"{reason} {x['reasons'].get(reason,0)}" for reason in ('涨停','止损','到期'))
            reasons.append(f"- {period}配对样本中{counts}。延后执行 {x['delayed']}，满五日仍缺退出 {x['unmatched']}。")
        lines += ['',*reasons]
    if k+'-'+tag in CROSS:
        early = CROSS[k+'-'+tag]
        a = early['three']
        lines += ['',f"独立历史池复核，前三 {a['days']} 日 {a['n']} 笔，胜率 {num(rate(a))}%，中位数 {num(a.get('median'))}%。不可观察 {early['missing']} 条。"]
    lines += ['','## 冻结参数','','```json',json.dumps({k:v[k] for k in ('style','cooldown','config','exit_rule') if k in v},ensure_ascii=False,indent=2),'```','']
    (out/(tag+'.md')).write_text('\n'.join(lines))


def build(archives=False,only=None):
    calendars = {}
    for k in [*STRATEGY_REGISTRY,*SOURCES]:
        group,title,run = location(k)
        directory = DOC/group/k
        directory.mkdir(exist_ok=True,parents=True)
        runs = sorted((directory/'results').glob('*/')) if archives else [directory/'results'/run]
        extra=CONFIG.get('sample_runs',{}).get(k)
        recent=CONFIG.get('recent_runs',{}).get(k)
        if recent and not archives:
            runs.append(directory/'results'/recent)
        if extra and not archives:
            runs.append(directory/'results'/extra)
        for folder in runs:
            if only and folder.name not in only:
                continue
            run = folder.name
            info = json.loads((DATA/run/k/'summary.json').read_text())
            if run not in calendars:
                with sqlite3.connect(f'file:{DATA}/{run}.sqlite3?mode=ro',uri=True) as db:
                    calendars[run] = json.loads(zlib.decompress(db.execute("SELECT body FROM prices WHERE code='index'").fetchone()[0]))[0]
            for v in info['versions']:
                if archives and not (folder/(v['tag']+'.md')).exists():
                    continue
                if run.startswith('rank-p5-') and not v['tag'].startswith('P'):
                    continue
                if info.get('pulse_short'):
                    from scripts.short_results import render_short
                    render_short(info,v,folder)
                else:
                    render(k,title,info,v,directory,calendars[run])
            print(k,run,flush=True)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--archives', action='store_true', help='从各自原批次重建已存档的报告')
    ap.add_argument('--runs',nargs='+',help='仅更新指定批次')
    args=ap.parse_args()
    build(args.archives,args.runs)
