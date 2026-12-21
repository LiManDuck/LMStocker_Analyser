"""归档本次逐版本报告。只读已冻结的研究及参数记录，按策略维护历史链接。"""
import json
from pathlib import Path
from scripts import ROOT

OUT=ROOT/'docs/strategies/core'
RUNS=['daily-grid','opening-grid','history-grid','minutes-grid','pulse-pair','pulse-dual','pulse-seal','pulse-wave','state-active','state-balanced']
SECTIONS={'train':'训练','validation':'验证','test':'2026 复查','all':'全期'}
WHY={
    'bottom_volume_board':'检验更强首板量和更低底部位置能否提高整理后的前排胜率。两段约束下未获得稳定改善，保留 v3a。',
    'conditional_strength':'检查提高三态调和分或单项底线能否减少弱势状态拖累。两段约束下未获得稳定改善，保留 R2a。',
    'market_regime_strategy':'放松多状态门槛可能更早捕捉机会。D1 在训练、验证前排占优，但复查前三胜率回落至 44.23%，低于 R2b 的 48.57%。保留 R2b。',
    'railroad_strategy':'分别放宽回撤和移动双 RPS 门槛。D3 允许 25% 回撤，验证前三较好，复查前三 45.01% 低于 v3a 的 46.91%。保留 v3a。',
    'weak_to_strong':'把收益起点修正为选股当天开盘。D 系列与 R2a 是日线高开观察，Q 系列与 auction 用首笔量代理。D4 放松板数，复查前三未改善。两类不能互相替代，不改变盘前竞价 v3。',
    'index_rebound':'检验降低启动涨幅或放宽抗跌容忍度。历史池 D1 在验证段改善，2026 复查未超过 B2，近期宽度又不足以确认，保留 B2。',
    'bottom_surge':'检查超常放量、速度和底部距离各自的影响。M1 的完整复查样本数仍少，保留原始假设继续跟踪。',
    'offensive_intraday':'由跨日增强转向同一时段反复拉升，随后将当天与三日平均分开。收盘封板过滤作为独立条件。形态符合示例并不代表触板率提升。'
}


def rationale(batch,key):
    if batch.startswith('state-balanced-'):
        return '严格活跃门槛放大下尾，降低箱宽与强涨日门槛，加入波动上限。V1 用于活跃筛选，按两段收益标准仍保留 R2a。'
    if batch.startswith('state-active-'):
        return '比较窄箱、低日振幅和缺少主动上涨对前排结果的影响，C2 另测活跃加权。保留 R2a 作研究对照。'
    if batch.startswith('pulse-wave-'):
        return '逐波检查整段量能、上涨分钟成交占比与三段回撤。W1、W3 用于形态筛选，样本未证明触板率稳定改善。'
    return WHY[key]


def show(value):
    return '—' if value is None else f'{value:.2f}'


def line(g,pulse):
    return f"{g.get('n',0)} / {show(g.get('hit' if pulse else 'win'))} / {show(g.get('median'))}"


def group(v,k,pulse,n):
    s=v['periods'][k]
    if pulse:
        return s['three']
    return s['top'][str(n)]


def document(data,v,params,n):
    tag,run,key=v['tag'],data['run'],data['strategy']
    pulse=data.get('pulse_short',False)
    span=data.get('minute_dates') or [data['start'],data['end']]
    method=('次日开盘。信号后 3 个交易日内至少一次触板为命中。首触涨停或跌超买价 5% 退出，买入日触发顺延，未触发第 3 日收盘退出。开盘涨停仍计形态。'
            if pulse else ('当日开盘。09:30 首笔量晚于竞价，仅作事后估算。' if data.get('entry_rule')=='same_open' else '次一交易日开盘。')
            +f'入场后再过 {n} 个交易日收盘，净收益 =（收盘 ÷ 买价 − 1）× 100% − 成本，严格大于零为胜。开盘近板、停牌与未成熟不补位。')
    lines=[f'# {key} · {tag} · {run}','','[策略历史](../../README.md) · [本轮结论](../../../../../research/strategy-grid-20261221/README.md)',
           '',v['note'],'',rationale(run,key),'',
           f'价格窗口 {span[0]} 至 {span[1]}。'+('仅主板 160 只固定抽样。' if pulse else
           data.get('minute_source','主板日线')+'。')+'最早买入次日卖出。往返成本 0.10 个百分点。'+method,'',
           '## 分期结果','','各格为有效笔数 / '+('触板率' if pulse else '净胜率')+' / 净收益中位数，后两项单位为 %。原前三不补位。横线表示没有可算样本。','',
           '| 样本 | 信号 | 原榜首 | 原前三 | 全部 | 前三下十分位 % |','|---|---:|---|---|---|---:|']
    for k,label in SECTIONS.items():
        rows=v['periods'][k]
        t=group(v,k,pulse,n)
        first=rows['first'] if pulse else rows['reliability']['first'] if n==5 else None
        total=rows['all'] if pulse else rows['horizons'][str(n)]
        lines.append(f"| {label} | {rows['signals']} | {line(first,pulse) if first else '见逐笔'} | {line(t,pulse)} | {line(total,pulse)} | {show(t.get('tail'))} |")
    lines+=['','## 2026 年评分分层','']
    sample=v['periods']['test']
    if v.get('cuts'):
        lines+=['训练期五等分切点为 '+ '、'.join(show(x) for x in v['cuts'])+'。同分不拆分。','',
                '| 档位 | 全部有效 / 命中率 % / 净收益中位数 % |','|---|---|']
        for i,g in enumerate((sample if pulse else sample['reliability'])['grades'],1):
            lines.append(f'| {i} | {line(g,pulse)} |')
    else:
        lines+=['本批没有训练期信号，无法独立估计评分切点。近期分钟组只允许引用配置完全匹配的历史抽样切点作为观察参考。']
    lines+=['','## 参数快照','','```json',json.dumps(params,indent=2,ensure_ascii=False),'```','']
    return '\n'.join(lines)


def run():
    archive=json.loads((OUT.parent/'parameters.json').read_text())
    for name in RUNS:
        batch=name+'-20261221'
        for path in sorted((ROOT/'cache/studies'/batch).glob('*/summary.json')):
            a=json.loads(path.read_text())
            key=a['strategy']
            intro=OUT/key/'README.md'
            dest=intro.parent/'results'/batch
            dest.mkdir(parents=True,exist_ok=True)
            pulse=a.get('pulse_short',False)
            heading='### '+batch
            lines=[heading,'',rationale(batch,key),'']
            if name=='pulse-wave':
                lines+=['各格为原前三完整笔数 / 三日触板率 % / 模拟退出净收益中位数 %。W1 按当天，W3 按三日。各后缀相对各自基线只改一项。旧版本同池重算。']
            elif pulse:
                lines+=['各格为原前三完整笔数 / 三日触板率 % / 模拟退出净收益中位数 %。首批验证 T10，第二批加 T11，最后一批加封板过滤，重叠样本不累加。']
            else:
                lines+=[f"研究选择 {a['selected']}。{a['reason']}。",'',
                        '各格为原前三有效笔数 / 净胜率 % / 净收益中位数 %。除首笔量代理用入场后 1 日外，其余按入场后 5 日统计。']
            lines+=['','| 版本 | 变化 | 训练 | 验证 | 2026 复查 |','|---|---|---|---|---|']
            for v in a['versions']:
                tag=v['tag']
                n=1 if key=='weak_to_strong' and v['config'].get('volume_mode')=='auction' else 5
                text=document(a,v,archive[key][batch][tag],n)
                (dest/(tag+'.md')).write_text(text)
                results=[line(group(v,k,pulse,n),pulse) for k in list(SECTIONS)[:3]]
                lines.append(f"| [{tag}](results/{batch}/{tag}.md) | {v['note']} | "+' | '.join(results)+' |')
            old=intro.read_text()
            if heading not in old:
                intro.write_text(old.rstrip()+'\n\n'+'\n'.join(lines)+'\n')
            print(batch,key,len(a['versions']))


if __name__ == "__main__":
    import argparse
    argparse.ArgumentParser(description=__doc__).parse_args()
    run()
