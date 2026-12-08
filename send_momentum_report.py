#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
一键动量策略选股邮件脚本（开发任务1-3）。

架构遵循"每个策略单独一个文件附件，不把多个策略混在一起"的原则：
    - 每个策略单独输出一个 CSV 附件（该策略自己的 TopN 排名 + 该策略计算值）
    - 复合排名是显式的"多策略混合"计算，单独输出一个 CSV 附件
    - HTML 正文按策略分节展示各自 Top10（不混在一张跨策略表里）

运行：
    python send_momentum_report.py
    python send_momentum_report.py --universe a_share,etf --top 100
    python send_momentum_report.py --strategies momentum_12_1,tiger_strategy
    python send_momentum_report.py --limit 50 --no-send   # 小样本验证，不发邮件

功能：
    1. 构建股票池（默认 a_share + etf）
    2. 运行多策略动量扫描（各策略独立算分+排名）
    3. 每个策略生成一个独立 CSV 附件（名称/代码/类型/现价/策略专属值/得分）
    4. 复合排名（多策略混合）单独一个 CSV 附件
    5. HTML 正文按策略分节展示各自 Top10
    6. 通过 QQ 邮箱一键发送（复用 .env 中的 EMAIL_* 配置）
"""
import os
import sys
import csv
import argparse
import logging
from datetime import datetime

# 禁用代理（访问国内数据源不需要代理，与 main.py 一致）
os.environ['NO_PROXY'] = '*'
os.environ['no_proxy'] = '*'
for _k in ('HTTP_PROXY', 'HTTPS_PROXY', 'http_proxy', 'https_proxy'):
    os.environ.pop(_k, None)

sys.path.append(os.path.join(os.path.dirname(__file__), 'src'))

from config.config import EMAIL_CONFIG, LOG_CONFIG
from config.stock_universe import get_universe_stocks, DEFAULT_UNIVERSE, UNIVERSE_RANGES
from config.strategy_config import DEFAULT_TO_EMAIL
from src.analysis.strategies import run_momentum_scan, list_strategies, STRATEGY_REGISTRY
from src.notification.email_sender import EmailSender


# === 每个策略在 CSV/报告中的列：(value_key, 列名) —— 第一项为该策略的"主指标" ===
# 各策略默认常量见其源文件顶部，可在此或 config/strategy_config.py 调整。
STRATEGY_COLUMNS = {
    'momentum_12_1': [
        ('excess_momentum', '12-1月超额(%)'),
        ('raw_momentum', '原始动量(%)'),
        ('market_momentum', '市场基线(%)'),
    ],
    'momentum_12_1_weekly': [
        ('excess_momentum', '12-1周超额(%)'),
        ('raw_momentum', '原始动量(%)'),
        ('market_momentum', '市场基线(%)'),
    ],
    'fifty_two_week_high': [
        ('distance_to_high', '距52周高点(%)'),
        ('excess_distance', '超额距离(%)'),
        ('market_distance', '市场距离(%)'),
    ],
    'tiger_capture': [
        ('b_change', 'B日涨停(%)'),
        ('a_change', 'A日涨停(%)'),
        ('interval', '间隔(交易日)'),
        ('break_pct', '破位(%)'),
    ],
    'railroad_strategy': [
        ('rps_sum', 'RPS和(120+250)'),
        ('rps120', 'RPS120'),
        ('rps250', 'RPS250'),
        ('close_to_250d_high', '距250日高点(%)'),
        ('max_drawdown_20d', '20日最大回撤(%)'),
    ],
    'market_regime_strategy': [
        ('avg_excess_pct', '平均超额(%)'),
        ('avg_stock_ret_pct', '个股平均涨幅(%)'),
        ('avg_market_ret_pct', '大盘平均涨幅(%)'),
        ('n_down', '下跌窗口数'),
        ('n_sideways', '震荡窗口数'),
        ('n_up', '上升窗口数'),
    ],
}

# 值格式化：百分比键 / 倍数键 / 其他(字符串)
_PCT_KEYS = {'excess_momentum', 'raw_momentum', 'market_momentum',
             'distance_to_high', 'excess_distance', 'market_distance',
             'breakout_a_change', 'breakout_b_change',
             'close_to_250d_high', 'max_drawdown_20d',
             'avg_excess_pct', 'avg_stock_ret_pct', 'avg_market_ret_pct',
             'a_change', 'b_change', 'break_pct'}
_MULT_KEYS = {'vol_ratio'}


def _columns(sn):
    """返回策略的 [(vkey, label), ...]，缺省兜底。"""
    return STRATEGY_COLUMNS.get(sn, [('score', '得分')])


def _fmt_val(v, vkey):
    """按值键类型格式化。"""
    if v is None:
        return ''
    if vkey in _PCT_KEYS:
        return f"{v:+.2f}%"
    if vkey in _MULT_KEYS:
        return f"{v:.2f}x"
    return str(v)


def setup_logging():
    os.makedirs(os.path.dirname(LOG_CONFIG['file']), exist_ok=True)
    logging.basicConfig(
        level=getattr(logging, LOG_CONFIG['level']),
        format=LOG_CONFIG['format'],
        handlers=[logging.FileHandler(LOG_CONFIG['file'], encoding='utf-8'),
                  logging.StreamHandler(sys.stdout)],
    )


# ----------------------------- 单策略 CSV 附件 -----------------------------

def write_strategy_csv(scan_result: dict, sname: str, path: str) -> int:
    """把单个策略的 TopN 写成独立 CSV 文件。返回写入行数（不含表头）。"""
    cols = _columns(sname)
    rows = scan_result.get('per_strategy_top', {}).get(sname, [])
    with open(path, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f)
        header = ['排名', '代码', '名称', '类型', '现价'] + [lbl for _, lbl in cols] + ['得分']
        w.writerow(header)
        for r in rows:
            values = r.get('values', {}) or {}
            row = [r.get('rank', ''), r.get('code', ''), r.get('name', ''),
                   'ETF' if r.get('type') == 'etf' else '股票',
                   f"{r.get('price', 0):.4f}"]
            for vkey, _ in cols:
                row.append(_fmt_val(values.get(vkey), vkey))
            row.append(f"{r.get('score', 0):.4f}")
            w.writerow(row)
    return len(rows)


def write_composite_csv(scan_result: dict, path: str) -> int:
    """复合排名（多策略混合）单独 CSV。返回写入行数。"""
    top = scan_result.get('top_stocks', [])
    strat_names = scan_result.get('strategies', [])
    strat_display = scan_result.get('strategy_display', {})
    with open(path, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f)
        header = ['复合排名', '代码', '名称', '类型', '现价']
        for sn in strat_names:
            header.append(f"{strat_display.get(sn, sn)}排名")
        header += ['综合均排', '命中策略数']
        w.writerow(header)
        for s in top:
            row = [s.get('composite_rank', ''), s.get('code', ''), s.get('name', ''),
                   'ETF' if s.get('type') == 'etf' else '股票',
                   f"{s.get('price', 0):.4f}"]
            strats = s.get('strategies', {}) or {}
            for sn in strat_names:
                sr = strats.get(sn)
                row.append(sr.get('rank', '') if sr else '')
            row.append(f"{s.get('composite_avg_rank', 0):.1f}")
            row.append(s.get('n_strategies', 0))
            w.writerow(row)
    return len(top)


# ----------------------------- HTML 正文（按策略分节）-----------------------------

def _section_table(title: str, subtitle: str, rows: list, columns: list, top_show: int = 10) -> str:
    """渲染一个策略的小节表格（排名/代码/名称/现价/主指标/得分）。"""
    main_vkey, main_label = columns[0]
    show = rows[:top_show]
    body = ""
    for r in show:
        values = r.get('values', {}) or {}
        val = _fmt_val(values.get(main_vkey), main_vkey)
        color = '#d32f2f' if (values.get(main_vkey) is not None and values.get(main_vkey) >= 0) else '#388e3c'
        body += (f"<tr><td>{r.get('rank','')}</td><td>{r.get('name','')}</td>"
                 f"<td>{r.get('code','')}</td><td>{r.get('price',0):.2f}</td>"
                 f"<td style='color:{color};'>{val}</td>"
                 f"<td>{r.get('score',0):.4f}</td></tr>")
    if not show:
        body = "<tr><td colspan='6' style='color:#999;'>该策略无命中</td></tr>"
    return f"""
    <div class="section">
      <h2>{title}</h2>
      <p class="sub">{subtitle}</p>
      <table><tr><th>排名</th><th>名称</th><th>代码</th><th>现价</th><th>{main_label}</th><th>得分</th></tr>{body}</table>
    </div>"""


def build_html_report(scan_result: dict) -> str:
    strat_names = scan_result.get('strategies', [])
    strat_display = scan_result.get('strategy_display', {})
    per_top = scan_result.get('per_strategy_top', {})
    top_stocks = scan_result.get('top_stocks', [])
    date = scan_result.get('scan_date', '')
    total_u = scan_result.get('total_universe', 0)
    total_h = scan_result.get('total_with_history', 0)
    bench = scan_result.get('benchmark', '')

    sections = ""
    for sn in strat_names:
        cols = _columns(sn)
        rows = per_top.get(sn, [])
        title = f"{strat_display.get(sn, sn)}"
        subtitle = f"主指标：{cols[0][1]}　|　命中 {len(rows)} 只（详见附件 CSV）"
        sections += _section_table(title, subtitle, rows, cols)

    # 复合排名（多策略混合）—— 显式混合计算，单独一节
    comp_rows = [{"rank": s.get('composite_rank'), "code": s.get('code'), "name": s.get('name'),
                  "price": s.get('price', 0), "values": {'composite_avg_rank': s.get('composite_avg_rank', 0)},
                  "score": s.get('composite_avg_rank', 0)} for s in top_stocks[:10]]
    comp_body = ""
    for s in top_stocks[:10]:
        comp_body += (f"<tr><td>{s.get('composite_rank','')}</td><td>{s.get('name','')}</td>"
                      f"<td>{s.get('code','')}</td><td>{s.get('price',0):.2f}</td>"
                      f"<td>{s.get('composite_avg_rank',0):.1f}</td>"
                      f"<td>{s.get('n_strategies',0)}</td></tr>")
    if not top_stocks:
        comp_body = "<tr><td colspan='6' style='color:#999;'>无</td></tr>"
    sections += f"""
    <div class="section composite">
      <h2>复合排名（多策略混合）</h2>
      <p class="sub">各策略排名均值，越小越强　|　共 {len(top_stocks)} 只（详见附件 CSV）</p>
      <table><tr><th>复合排名</th><th>名称</th><th>代码</th><th>现价</th><th>综合均排</th><th>命中策略数</th></tr>{comp_body}</table>
    </div>"""

    strat_summary = " / ".join(strat_display.get(sn, sn) for sn in strat_names)
    html = f"""<!DOCTYPE html><html><head><meta charset="UTF-8"><title>动量策略选股</title>
<style>
body {{ font-family:'Microsoft YaHei',Arial,sans-serif; margin:0; padding:20px; background:#f5f5f5; }}
.container {{ max-width:1100px; margin:0 auto; background:#fff; padding:30px; border-radius:10px; box-shadow:0 2px 10px rgba(0,0,0,.1); }}
.header {{ background:linear-gradient(135deg,#667eea,#764ba2); color:#fff; padding:25px; border-radius:8px; margin-bottom:20px; }}
.header h1 {{ margin:0 0 8px; font-size:24px; }}
.header p {{ margin:4px 0; opacity:.95; }}
.section {{ margin:20px 0; padding:15px 20px; border-left:4px solid #667eea; background:#fafafa; border-radius:6px; }}
.section.composite {{ border-left-color:#ff9800; background:#fff8e1; }}
.section h2 {{ margin:0 0 6px; font-size:18px; color:#333; }}
.section .sub {{ margin:0 0 10px; color:#888; font-size:13px; }}
table {{ border-collapse:collapse; width:100%; margin:8px 0; font-size:13px; }}
th,td {{ border:1px solid #ddd; padding:7px 6px; text-align:center; }}
th {{ background:linear-gradient(to bottom,#f8f8f8,#e8e8e8); font-weight:bold; }}
tr:hover {{ background:#f0f0f0; }}
.footer {{ margin-top:25px; padding-top:15px; border-top:2px solid #eee; color:#999; font-size:12px; text-align:center; }}
</style></head><body><div class="container">
<div class="header">
  <h1>📊 动量策略选股报告</h1>
  <p><strong>扫描时间:</strong> {date}</p>
  <p><strong>策略:</strong> {strat_summary}　|　<strong>基准:</strong> {bench}</p>
  <p><strong>股票池:</strong> {total_u} 只　|　<strong>成功获取历史:</strong> {total_h} 只</p>
  <p><strong>附件:</strong> 每个策略一个独立 CSV（各自 TopN）+ 复合排名 CSV</p>
</div>
{sections}
<div class="footer">
  <p>⚠️ 风险提示: 投资有风险，决策需谨慎。本报告仅供参考，不构成投资建议。</p>
  <p>🤖 由量化分析系统自动生成 · {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</p>
</div>
</div></body></html>"""
    return html


# ----------------------------- 主流程 -----------------------------

def generate_report(universe, strategies, top, benchmark, limit, no_send, include_bj) -> int:
    """核心流程：构建池 → 多策略扫描 → 各策略独立CSV → 复合CSV → HTML → (可选)发送邮件。"""
    setup_logging()
    logger = logging.getLogger(__name__)
    logger.info("=== 动量策略选股邮件脚本启动 ===")

    # 1. 股票池
    if isinstance(universe, str):
        ranges = [r.strip() for r in universe.split(',') if r.strip()]
    else:
        ranges = list(universe) if universe else list(DEFAULT_UNIVERSE)
    logger.info(f"股票范围: {ranges}")
    universe_df = get_universe_stocks(ranges, include_bj=include_bj, as_dataframe=True)
    if universe_df is None or len(universe_df) == 0:
        logger.error("股票池为空，退出")
        print("错误: 股票池为空，请检查 --universe 参数或网络/数据源")
        return 1

    # 2. 策略
    if isinstance(strategies, str):
        strategy_names = [s.strip() for s in strategies.split(',') if s.strip()] if strategies.strip() else list(STRATEGY_REGISTRY.keys())
    else:
        strategy_names = list(strategies) if strategies else list(STRATEGY_REGISTRY.keys())
    logger.info(f"使用策略: {strategy_names}")

    # 3. 扫描
    scan_result = run_momentum_scan(
        universe_df,
        strategy_names=strategy_names,
        benchmark=benchmark,
        top_n=top,
        limit=limit,
    )

    if not scan_result.get('top_stocks') and not any(scan_result.get('per_strategy_top', {}).values()):
        logger.error("扫描结果为空")
        print("错误: 扫描结果为空，请检查历史数据获取是否成功")
        return 1

    # 4. 每个策略单独 CSV 附件 + 复合排名 CSV
    os.makedirs('./reports', exist_ok=True)
    date_str = datetime.now().strftime('%Y%m%d_%H%M%S')
    attachments = []
    print("\n生成各策略独立 CSV 附件:")
    for sn in scan_result.get('strategies', []):
        disp = scan_result.get('strategy_display', {}).get(sn, sn)
        path = f"./reports/动量选股_{date_str}_{sn}.csv"
        n = write_strategy_csv(scan_result, sn, path)
        attachments.append(path)
        logger.info(f"  [{sn}] {disp}: {n} 只 → {path}")
        print(f"  - {sn} ({disp}): {n} 只 → {path}")

    comp_path = f"./reports/动量选股_{date_str}_复合排名.csv"
    n_comp = write_composite_csv(scan_result, comp_path)
    attachments.append(comp_path)
    logger.info(f"  [复合排名] {n_comp} 只 → {comp_path}")
    print(f"  - 复合排名(多策略混合): {n_comp} 只 → {comp_path}")

    # 5. HTML 正文（按策略分节）
    html = build_html_report(scan_result)
    html_path = f"./reports/动量选股_{date_str}.html"
    with open(html_path, 'w', encoding='utf-8') as f:
        f.write(html)
    logger.info(f"HTML 报告: {html_path}")
    print(f"\nHTML 报告: {html_path}")

    # 6. 发送邮件
    if no_send:
        logger.info("指定不发送邮件，跳过")
        print("\n已跳过邮件发送")
        return 0

    configured_to = EMAIL_CONFIG.get('to_email')
    to_email = configured_to or DEFAULT_TO_EMAIL
    used_default = not configured_to
    if not all([EMAIL_CONFIG.get('email'), EMAIL_CONFIG.get('password')]):
        logger.warning("QQ邮箱发件配置不完整(.env 缺少 EMAIL_ADDRESS/EMAIL_PASSWORD)，跳过发送")
        print("\n⚠️ QQ邮箱未配置：请在 .env 中设置 EMAIL_ADDRESS / EMAIL_PASSWORD 后再发送")
        print("   （CSV 附件与 HTML 报告已生成，可手动查看）")
        return 0

    EMAIL_CONFIG['to_email'] = to_email
    logger.info(f"收件人: {to_email}" + ("（默认）" if used_default else ""))

    subject = f"【动量策略选股】{datetime.now().strftime('%Y-%m-%d')} 前{top}只(各策略分文件)"
    sender = EmailSender()
    ok = sender._send_email(subject, html, attachments=attachments)
    if ok:
        logger.info("邮件发送成功")
        print(f"\n✅ 邮件发送成功！主题: {subject}")
        print(f"   收件人: {to_email}")
        print(f"   附件数: {len(attachments)}（每策略一个 CSV + 复合排名 CSV）")
        return 0
    else:
        logger.error("邮件发送失败")
        print("\n❌ 邮件发送失败，请检查 .env 中的 SMTP 授权码与收件人配置")
        return 1


def main():
    parser = argparse.ArgumentParser(description='动量策略选股一键邮件脚本（每策略单独CSV附件）')
    parser.add_argument('--universe', default=','.join(DEFAULT_UNIVERSE),
                        help=f'股票范围(逗号分隔)，可选: {",".join(UNIVERSE_RANGES)}；默认 {",".join(DEFAULT_UNIVERSE)}')
    parser.add_argument('--strategies', default='',
                        help='策略名(逗号分隔)，默认全部；可选: ' + ','.join(STRATEGY_REGISTRY.keys()))
    parser.add_argument('--top', type=int, default=100, help='前 N 只，默认 100')
    parser.add_argument('--benchmark', default='csi300', help='基准指数，默认 csi300')
    parser.add_argument('--limit', type=int, default=None, help='仅取前 N 只做历史获取（测试用）')
    parser.add_argument('--no-send', action='store_true', help='不发送邮件，仅生成各策略 CSV 与报告')
    parser.add_argument('--include-bj', action='store_true', help='a_share 含北交所（默认不含）')
    args = parser.parse_args()

    return generate_report(
        universe=args.universe,
        strategies=args.strategies,
        top=args.top,
        benchmark=args.benchmark,
        limit=args.limit,
        no_send=args.no_send,
        include_bj=args.include_bj,
    )


if __name__ == '__main__':
    sys.exit(main() or 0)
