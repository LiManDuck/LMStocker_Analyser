"""用冻结的小票三日研究摘要生成逐版命中与兑现报告。"""
import json


def render_short(info,v,folder):
    folder.mkdir(parents=True,exist_ok=True)
    tag=v['tag']
    def fmt(x):
        return '—' if x is None else f'{x:.2f}'
    def line(label,g):
        ci='–'.join(map(fmt,g['ci'])) if g['ci'] else '—'
        return (f"| {label} | {g['days']} | {g['n']} | {g['hits']} | {fmt(g['hit'])} | {ci} | {fmt(g['seal'])} | "
                f"{fmt(g['failed'])} | {' / '.join(map(str,g['timing']))} | {g['blocked']} | {g['bought']} | "
                f"{fmt(g['after'])} | {g['closed']} | {fmt(g['win'])} | {fmt(g['median'])} | {fmt(g['tail'])} | {fmt(g['stop'])} |")
    url=f"https://tocker-front.limanduck.workers.dev/data/studies/{info['run']}/offensive_intraday/summary.json"
    lines=[f"# 小票进攻型分时 · {tag}",'',f"[策略说明](../../README.md) · [研究设计](../../../../../research/minute-20261216/README.md) · [原始摘要]({url})",
           '',v['note'],'',
           '流通市值按信号日实际成交股数和换手率反推。固定 160 只主板历史抽样，2023-08-25 至 2026-08-06，个股起始时间不同。'
           '单位为 %。分数四个训练分位为 '+(' / '.join(f"{x:.4f}" for x in v['cuts']) or '缺失')+'。同分归低档。',
           '', '仅计次三个交易日行情和状态均可核验且不跨分期的记录。触板看最高，封板看收盘，未封指有触板但三日内未封过。'
           '一字或开盘已涨停仍计命中，不能买入。可卖期指已买入且 D+2、D+3 任一日触板，不要求届时仍持有。'
           '买入按 D+1 开盘，首次触板或跌超买价 5% 退出，买入日触发顺延，未触发在 D+3 收盘退出。停牌、除权缺口和未退出不作零收益。'
           '胜率、中位数、下尾和止损占比以已退出为分母，扣往返 0.10 个百分点。Wilson 95% 未校正同日相关，少于 30 个有效日只作观察。']
    for p,label in [('train','训练'),('validation','验证'),('test','2026 复查'),('all','全期')]:
        s=v['periods'][p]
        lines+=['',f"## {label} · 原始信号 {s['signals']} 条",'',
                '| 分组 | 日数 | 笔数 | 命中 | 触板率 | Wilson 95% | 封板率 | 未封率 | 首触 1 / 2 / 3 | 开盘涨停 | 买入 | 可卖期触板率 | 已退出 | 胜率 | 中位数 | 下十分位 | 止损占比 |',
                '|---|'+'---:|'*16,line('榜首',s['first']),line('前三',s['three']),line('全部',s['all'])]
        for i,(a,b) in enumerate(zip(s['grades'],s['front_grades']),1):
            lines.extend([line(f'档 {i}',a),line(f'档 {i} 原前三',b)])
        for interval,g in zip(('≤3%','3%–5%','5%–8%','>8%'),s['turnover']):
            lines.append(line('换手 '+interval,g))
    lines+=['','## 冻结参数','',f"批次 `{info['run']}`，分钟和信号指纹 `{info['minute_digest']}`，未复权日线指纹 `{info['raw_digest']}`。",
            '','```json',json.dumps(v['config'],ensure_ascii=False,indent=2),'```','']
    (folder/(tag+'.md')).write_text('\n'.join(lines))

