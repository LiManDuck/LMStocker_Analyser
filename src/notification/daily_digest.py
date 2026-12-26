#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""每日策略选股结果摘要邮件（QQ 邮箱）。"""
import os
import json
import logging
from datetime import datetime

from config.config import EMAIL_CONFIG
from config.strategy_config import DEFAULT_TO_EMAIL
from src.notification.email_sender import EmailSender

log = logging.getLogger(__name__)


def _load_json(p):
    try:
        with open(p, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return None


def build_digest_html(front_dir: str, top_per_strategy: int = 10) -> str:
    data_dir = os.path.join(front_dir, 'data')
    site = _load_json(os.path.join(data_dir, 'site.json')) or {}
    data_date = site.get('data_date', '')
    parts = ['<html><body style="font-family:-apple-system,PingFang SC,Microsoft YaHei,sans-serif;font-size:13px">']
    parts.append('<h2>量化策略选股日报 %s</h2>' % (data_date or datetime.now().strftime('%Y-%m-%d')))
    parts.append('<p style="color:#666">数据日 %s · 生成 %s</p>' %
                 (data_date, site.get('generated_at', '')))
    from front.strategies import DAILY_NAMES
    for meta in site.get('strategies', []):
        name = meta.get('name', '')
        if name not in DAILY_NAMES or meta.get('selection_date') != data_date:
            continue
        sel = _load_json(os.path.join(data_dir, name, 'selection.json')) or {}
        if sel.get('scan_date') != data_date:
            continue
        stocks = (sel.get('stocks') or [])[:top_per_strategy]
        parts.append('<h3 style="margin-bottom:4px">%s <span style="color:#888;font-weight:400">(%s, %s 只)</span></h3>' % (
            meta.get('display', name), name, meta.get('selection_count', sel.get('count', 0))))
        if sel.get('note'):
            parts.append('<div style="color:#92400e">%s</div>' % sel['note'])
        if not stocks:
            parts.append('<div style="color:#888">无选股</div>')
            continue
        parts.append('<table border="1" cellspacing="0" cellpadding="4" style="border-collapse:collapse;font-size:12px">'
                     '<tr style="background:#f4f6fb"><th>#</th><th>代码</th><th>名称</th><th>评分</th><th>说明</th></tr>')
        for s in stocks:
            parts.append('<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>' % (
                s.get('rank', ''), s.get('code', ''), s.get('name', ''),
                s.get('score', ''), (s.get('detail') or '')[:200]))
        parts.append('</table>')
    parts.append('<p style="color:#888">前端: https://tocker-front.limanduck.workers.dev</p>')
    parts.append('</body></html>')
    return ''.join(parts)


def send_daily_digest(front_dir: str = '/Users/a1-6/code/LMStocker_front',
                      top_per_strategy: int = 10, dry_run: bool = False) -> bool:
    cfg = dict(EMAIL_CONFIG or {})
    to_email = cfg.get('to_email') or DEFAULT_TO_EMAIL
    html = build_digest_html(front_dir, top_per_strategy)
    if dry_run:
        print(html[:2000])
        return True
    if not all([cfg.get('email'), cfg.get('password')]):
        log.warning('QQ 邮箱配置不完整（.env 缺少 EMAIL_ADDRESS / EMAIL_PASSWORD），跳过发送')
        return False
    cfg['to_email'] = to_email
    subject = '量化策略选股日报 %s' % datetime.now().strftime('%Y-%m-%d')
    try:
        sender = EmailSender(cfg)
        return bool(sender._send_email(subject, html, attachments=None))
    except Exception as e:
        log.error('邮件发送失败: %s', e)
        return False


def send_auction_digest(selection: dict) -> bool:
    """只使用已通过日期、报价与量比覆盖检查的本次竞价名单。"""
    from html import escape
    if selection.get('source') != 'auction_live' or selection.get('strategy') != 'weak_to_strong':
        raise ValueError('需要竞价弱转强快照')
    day = escape(selection['scan_date'])
    stocks = selection['stocks']
    title = f"竞价弱转强 · {day} · {len(stocks)} 只"
    body = [f'<h2>{title}</h2><p>生成于 {escape(selection["generated_at"])} · {escape(selection["version"])}</p>',
            f'<p>{escape(selection["note"])}</p>']
    if stocks:
        body.append('<table cellpadding="6" cellspacing="0" border="1"><tr>'
                    '<th>排名</th><th>股票</th><th>开盘价</th><th>高开</th><th>量比</th>'
                    '<th>得分</th><th>报价时刻</th><th>量来源</th></tr>')
        for stock in stocks:
            v = stock['values']
            time = v['quote_time'][8:14]
            body.append(f'<tr><td>{stock["rank"]}</td><td>{escape(stock["name"])} {escape(stock["code"])}</td>'
                        f'<td>{stock["price"]:.2f}</td><td>+{v["open_up_pct"]:.2f}%</td>'
                        f'<td>{v["vol_ratio"]:.2f} 倍</td><td>{stock["score"]:.2f}</td>'
                        f'<td>{escape(time[:2]+":"+time[2:4]+":"+time[4:])}</td>'
                        f'<td>{escape(v["volume_source"])}</td></tr>')
        body.append('</table>')
    else:
        body.append('<p>本次筛选已完成，没有股票满足全部条件。</p>')
    link = 'https://tocker-front.limanduck.workers.dev/#/weak_to_strong/history/' + day
    body.append(f'<p><a href="{link}">查看当日竞价记录</a>（页面稍后同步）</p>')
    return bool(EmailSender(dict(EMAIL_CONFIG))._send_email(title, ''.join(body), attachments=None))
