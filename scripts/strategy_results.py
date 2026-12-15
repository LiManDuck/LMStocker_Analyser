"""从冻结研究生成每个策略的独立逐版报告。运行 python -m scripts.strategy_results。"""
import json
import sqlite3
import zlib
from pathlib import Path

import numpy as np

from front.strategies import REFERENCE_SOURCES, DAILY_NAMES, GENERATORS
from src.analysis.astra import SOURCES
from src.analysis.reliability import reliability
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


def metrics(a):
    return f"{a['days']} | {a['n']} | {num(a.get('win'))} | {ci(a.get('ci'))} | {num(a.get('median'))} | {num(a.get('tail'))}"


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
    if 'cuts' not in v:
        rows = [r for y in v['years'] for r in json.loads((DATA/run/k/f'{tag}-{y}.json').read_text())]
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
             '入场为'+('信号日开盘，仅作参考' if k=='weak_to_strong' else '下个交易日开盘')+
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
    lines += ['', *notes, '', '## 前三分期限', '', '| 分期 | 入场后交易日 | 样本 | 胜率 | 中位数 | 下十分位 | 平均净收益 |','|---|---:|---:|---:|---:|---:|---:|']
    for p,period in PERIODS.items():
        for n,z in v['periods'][p]['top'].items():
            lines.append(f"| {period} | {n} | {z['n']} | "+' | '.join(num(z.get(k)) for k in ('win','median','tail','mean'))+' |')
    if k+'-'+tag in CROSS:
        early = CROSS[k+'-'+tag]
        a = early['three']
        lines += ['',f"独立历史池复核，前三 {a['days']} 日 {a['n']} 笔，胜率 {num(a.get('win'))}%，中位数 {num(a.get('median'))}%。不可观察 {early['missing']} 条。"]
    lines += ['','## 冻结参数','','```json',json.dumps({k:v[k] for k in ('style','cooldown','config')},ensure_ascii=False,indent=2),'```','']
    (out/(tag+'.md')).write_text('\n'.join(lines))


def build():
    calendars = {}
    for k in [*STRATEGY_REGISTRY,*SOURCES]:
        group,title,run = location(k)
        directory = DOC/group/k
        directory.mkdir(exist_ok=True,parents=True)
        info = json.loads((DATA/run/k/'summary.json').read_text())
        if run not in calendars:
            with sqlite3.connect(f'file:{DATA}/{run}.sqlite3?mode=ro',uri=True) as db:
                calendars[run] = json.loads(zlib.decompress(db.execute("SELECT body FROM prices WHERE code='index'").fetchone()[0]))[0]
        for v in info['versions']:
            if run.startswith('rank-p5-') and not v['tag'].startswith('P'):
                continue
            render(k,title,info,v,directory,calendars[run])
        print(k,run,len(info['versions']),flush=True)


if __name__=='__main__':
    build()
