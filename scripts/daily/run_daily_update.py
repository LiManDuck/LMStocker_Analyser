#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一键日更：更新数据(主表/快照/大盘/板块/概念) + 跑各策略选股 + 重建前端 + 可选部署/邮件。

数据来源与调用限制（各策略依赖的数据形态）：
  1. 日K历史 cache/history_deep（腾讯 fqkline，320/800 根/只）—— tiger_capture、railroad_strategy、
     market_regime_strategy、weak_to_strong、bottom_volume_board 等全部策略都依赖。
     收盘优先分批同步主板日线。首轮覆盖不足时，采集分时和板块后只补缺失日线一次。
  2. 股市快照（东财 stock_zh_a_spot_em，push2）—— 主表/换手/市值/成交额。
     限制：东财 push2 对 IP 有临时限流（约 5 分钟起，反复触发更久）。失败不阻塞主流程，非策略必需。
  3. 涨跌停池（东财 stock_zt_pool_em / stock_zt_pool_dtgc_em）—— 大盘视图。
     限制：每日 1~2 次调用；按日期增量拉取（已有日期跳过），每次间隔 0.5s 防抖。
  4. 板块/概念排行/资金流（同花顺 _ths，东财失败回退）—— 大盘/概念视图。
     限制：分周期 5 次调用，单次约 10~15s；失败自动重试。
  5. 指数日线（东财 index_zh_daily_em → 新浪 index_zh_daily_sina 回退）—— 大盘 K 线。
     限制：东财 push2 限流时自动回退新浪（新浪无成交额，成交额走本地 amount_history 补）。
  6. 交易所名录（上交所/深交所）—— 只在主表同步时调用；深交所 SSL 易断，已加 4 次重试 + 合并旧数据。
  7. 1 分钟数据（新浪）—— 分时双榜、止跌后进攻、底部放量异动和放量急拉。在线日更同步，--skip-minute 可跳过。

用法：
  python -m scripts.daily.run_daily_update                       # 默认：更新数据 + 重建前端(main_board)
  python -m scripts.daily.run_daily_update --deploy --email      # 额外部署 + QQ邮箱发送日报
  python -m scripts.daily.run_daily_update --skip-market --skip-snapshot
  python -m scripts.daily.run_daily_update --with-history        # (兼容旧参数)
"""
import os
import sys
import time
import argparse
import logging
import subprocess

from scripts import ROOT
from scripts.daily.timing import elapsed, start_timer
from scripts.daily.publish_site import FRONT_DIR, deploy
os.environ['NO_PROXY'] = '*'
os.environ['no_proxy'] = '*'
for _k in ('HTTP_PROXY', 'HTTPS_PROXY', 'http_proxy', 'https_proxy', 'ALL_PROXY', 'all_proxy'):
    os.environ.pop(_k, None)

PY = sys.executable
# 只有显式传入 --skip-minute 才跳过分钟策略。
MINUTE_STRATEGIES = 'offensive_intraday,index_rebound,bottom_surge,volume_rally'
log = logging.getLogger('daily')


def run(desc, cmd, timeout=None):
    log.info('▶ %s', desc)
    t = start_timer()
    try:
        p = subprocess.run(cmd, cwd=ROOT, timeout=timeout,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        out = (p.stdout or '').strip().splitlines()
        keep = 20 if p.returncode else 6
        for line in out[-keep:]:
            log.info('   %s', line)
        ok = p.returncode == 0
        log.info('  %s %s (%s)', '✔' if ok else '✘ 退出码=%d' % p.returncode, desc, elapsed(t))
        return ok
    except subprocess.TimeoutExpired:
        log.info('  ✘ 超时 %s，限时 %ss (%s)', desc, timeout, elapsed(t))
        return False
    except Exception as e:
        log.info('  ✘ 异常 %s: %s', desc, e)
        return False


def main():
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
    ap = argparse.ArgumentParser()
    ap.add_argument('--universe', default='main_board')
    ap.add_argument('--skip-snapshot', action='store_true')
    ap.add_argument('--skip-market', action='store_true')
    ap.add_argument('--skip-history', action='store_true', help='跳过日线全量重拉（默认重拉）')
    ap.add_argument('--with-history', action='store_true', help='(兼容旧参数，已默认重拉)')
    ap.add_argument('--deploy', action='store_true')
    ap.add_argument('--email', action='store_true', help='完成后发送 QQ 邮箱日报')
    ap.add_argument('--email-dry', action='store_true', help='打印邮件内容(不发送)')
    ap.add_argument('--observations', nargs='+', choices=['boards', 'auction', 'bars'],
                    help='另行增量采集个股板块、首笔量代理或分钟线')
    ap.add_argument('--include-minute',action='store_true',default=True,help='包含分钟策略（默认）')
    ap.add_argument('--skip-minute',action='store_false',dest='include_minute',help='保留上次分钟选股')
    ap.add_argument('--top', type=int, default=40)
    ap.add_argument('--backtest-top', type=int, default=60)
    args = ap.parse_args()

    t0 = start_timer()
    results = []

    if not args.skip_snapshot:
        results.append(('股票主表+快照', run('同步股票主表/快照', [PY, '-m', 'scripts.data.sync_stock_data'], timeout=600)))

    if not args.skip_market:
        results.append(('大盘/板块/概念', run('同步大盘/板块/概念', [PY, '-m', 'scripts.data.sync_market_data', '--days', '24'], timeout=900)))

        # 概念指数按独立截止日展示，供应商超时仍可用既有缓存。
        if not run('同步概念轮动', [PY, '-m', 'scripts.data.sync_rotation', '--workers', '3', '--require-today'], timeout=210):
            log.warning('概念指数未完整更新，页面将保留最近有效日期')

    # 先取主板，避免与概念成员的补充行情争用同一日线接口。
    history_cmd = [PY, '-m', 'scripts.data.sync_close_history', '--universe', args.universe]
    history_ok = args.skip_history or run('同步收盘日线', history_cmd, timeout=900)
    if not history_ok:
        failed_at = time.monotonic()
        log.warning('日线首轮未通过，先采集分时与板块，再补缺失行情')

    jobs=list(args.observations or [])
    if not args.skip_history:
        if args.include_minute:
            jobs.append('bars')
        jobs.append('boards')
    for kind in dict.fromkeys(jobs):
        results.append((kind, run('同步 ' + kind, [PY, '-m', 'scripts.data.sync_observations', kind, '--workers','5'], timeout=3600)))
        if kind=='bars' and not results[-1][1]:
            args.include_minute=False

    if not history_ok:
        # 即使分时和板块缓存已齐，也不在行情服务拒绝请求后立即重试。
        wait = 300 - (time.monotonic() - failed_at)
        if wait > 0:
            log.info('等待 %.0f 秒后补拉日线', wait)
            time.sleep(wait)
        if not run('补拉缺失收盘日线', history_cmd + ['--only-missing'], timeout=900):
            log.error('收盘日线补拉未通过，保留原站点，停止发布与发送')
            return 1

    if not args.skip_market and not run('同步近两周热门概念及成分',
                                       [PY, '-m', 'scripts.data.sync_concept_history'], timeout=240):
        log.warning('热门概念成分未完整更新，页面将标注已采集的范围和日期')

    # 重建前端（选股 + 回测 + 大盘视图）
    # 分钟源不可用时保留上次覆盖日。
    exclude = '' if args.include_minute else MINUTE_STRATEGIES
    cmd = [PY, '-m', 'front.build_site', '--strategies', 'daily', '--universe', args.universe,
           '--top', str(args.top), '--backtest-top', str(args.backtest_top), '--out', FRONT_DIR, '--offline']
    if not args.skip_history:
        cmd.append('--require-today')
    if exclude:
        cmd += ['--exclude', exclude]
        log.info('本次排除分钟级策略: %s', exclude)
    results.append(('重建前端', run('重建前端静态站', cmd, timeout=1800)))

    if not results[-1][1]:
        log.error("站点构建失败，停止发布与发送")
        return 1
    if args.deploy:
        results.append(('部署Cloudflare', deploy(FRONT_DIR,log)))

    if args.email or args.email_dry:
        results.append(('发送日报邮件', _send_email(args.email_dry)))

    log.info('=' * 60)
    for name, ok in results:
        log.info('  %s %s', '✔' if ok else '✘', name)
    log.info('总计 %s', elapsed(t0))
    return 0 if all(ok for _, ok in results) else 1


def _send_email(dry_run: bool = False):
    log.info('▶ 发送 QQ 邮箱日报%s', '(dry-run)' if dry_run else '')
    try:
        from src.notification.daily_digest import send_daily_digest
        ok = send_daily_digest(FRONT_DIR, dry_run=dry_run)
        log.info('  %s 日报邮件', '✔' if ok else '✘ (检查 .env 的 QQ 邮箱配置)')
        return ok
    except Exception as e:
        log.info('  ✘ 邮件异常: %s', e)
        return False



if __name__ == '__main__':
    sys.exit(main() or 0)
