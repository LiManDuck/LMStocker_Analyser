#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一键日更：更新数据(主表/快照/大盘/板块/概念) + 跑各策略选股 + 重建前端 + 可选部署/邮件。

数据来源与调用限制（各策略依赖的数据形态）：
  1. 日K历史 cache/history_deep（腾讯 fqkline，320/800 根/只）—— tiger_capture、railroad_strategy、
     market_regime_strategy、weak_to_strong、bottom_volume_board 等全部策略都依赖。
     限制：无严格配额，但并发过高会被掐；默认并发 20 + 重试。由 build_site --force-history 全量重拉。
  2. 股市快照（东财 stock_zh_a_spot_em，push2）—— 主表/换手/市值/成交额。
     限制：东财 push2 对 IP 有临时限流（约 5 分钟起，反复触发更久）。失败不阻塞主流程，非策略必需。
  3. 涨跌停池（东财 stock_zt_pool_em / stock_zt_pool_dtgc_em）—— 大盘视图。
     限制：每日 1~2 次调用；按日期增量拉取（已有日期跳过），每次间隔 0.5s 防抖。
  4. 板块/概念排行/资金流（同花顺 _ths，东财失败回退）—— 大盘/概念视图。
     限制：分周期 5 次调用，单次约 10~15s；失败自动重试。
  5. 指数日线（东财 index_zh_daily_em → 新浪 index_zh_daily_sina 回退）—— 大盘 K 线。
     限制：东财 push2 限流时自动回退新浪（新浪无成交额，成交额走本地 amount_history 补）。
  6. 交易所名录（上交所/深交所）—— 只在主表同步时调用；深交所 SSL 易断，已加 4 次重试 + 合并旧数据。
  7. 1 分钟数据（新浪）—— offensive_intraday 专用，量大限流严重，**不纳入日更**，单独触发。

用法：
  python run_daily_update.py                       # 默认：更新数据 + 重建前端(main_board)
  python run_daily_update.py --deploy --email      # 额外部署 + QQ邮箱发送日报
  python run_daily_update.py --skip-market --skip-snapshot
  python run_daily_update.py --with-history        # (兼容旧参数)
"""
import os
import sys
import time
import argparse
import logging
import subprocess

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
os.environ['NO_PROXY'] = '*'
os.environ['no_proxy'] = '*'
for _k in ('HTTP_PROXY', 'HTTPS_PROXY', 'http_proxy', 'https_proxy', 'ALL_PROXY', 'all_proxy'):
    os.environ.pop(_k, None)

PY = sys.executable
FRONT_DIR = '/Users/a1-6/code/LMStocker_front'
# 依赖分钟级数据的策略（分钟数据下载易被限流，默认不纳入一键日更）
MINUTE_STRATEGIES = 'offensive_intraday'
log = logging.getLogger('daily')


def run(desc, cmd, timeout=None):
    log.info('▶ %s', desc)
    t = time.time()
    try:
        p = subprocess.run(cmd, cwd=ROOT, timeout=timeout,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        out = (p.stdout or '').strip().splitlines()
        for line in out[-6:]:
            log.info('   %s', line)
        ok = p.returncode == 0
        log.info('  %s %s (%.0fs)', '✔' if ok else '✘ 退出码=%d' % p.returncode, desc, time.time() - t)
        return ok
    except subprocess.TimeoutExpired:
        log.info('  ✘ 超时: %s', desc)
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
    ap.add_argument('--include-minute', action='store_true',
                    help='包含分钟级策略(offensive_intraday)；默认排除，因其分钟数据下载易被限流')
    ap.add_argument('--top', type=int, default=40)
    ap.add_argument('--backtest-top', type=int, default=60)
    args = ap.parse_args()

    t0 = time.time()
    results = []

    if not args.skip_snapshot:
        results.append(('股票主表+快照', run('同步股票主表/快照', [PY, 'sync_stock_data.py'])))

    if not args.skip_market:
        results.append(('大盘/板块/概念', run('同步大盘/板块/概念', [PY, 'sync_market_data.py', '--days', '24'])))

    for kind in dict.fromkeys(args.observations or []):
        results.append((kind, run('同步 ' + kind, [PY, 'sync_observations.py', kind], timeout=3600)))

    # 深历史：一键日更默认**全量重拉**（不做“是否够新”的猜测），由 build_site --force-history 执行
    # --skip-history 可跳过重拉（仅用本地已有数据）

    # 重建前端（选股 + 回测 + 大盘视图）
    # 分钟级策略（进攻型分时）依赖 1 分钟数据下载，易被数据源限流；默认排除，单独触发。
    exclude = '' if args.include_minute else MINUTE_STRATEGIES
    cmd = [PY, '-m', 'front.build_site', '--strategies', 'daily', '--universe', args.universe,
           '--top', str(args.top), '--backtest-top', str(args.backtest_top), '--out', FRONT_DIR]
    if not args.skip_history:
        cmd.append('--force-history')
    else:
        cmd.append('--offline')
    if exclude:
        cmd += ['--exclude', exclude]
        log.info('本次排除分钟级策略: %s（用 --include-minute 可包含）', exclude)
    results.append(('重建前端', run('重建前端静态站', cmd, timeout=1800)))

    if not results[-1][1]:
        log.error("站点构建失败，停止发布与发送")
        return 1
    if args.deploy:
        results.append(('部署Cloudflare', _deploy()))

    if args.email or args.email_dry:
        results.append(('发送日报邮件', _send_email(args.email_dry)))

    log.info('=' * 60)
    for name, ok in results:
        log.info('  %s %s', '✔' if ok else '✘', name)
    log.info('总计 %.0fs', time.time() - t0)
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



def _npx_cmd():
    """返回可用的 npx 绝对路径（LaunchAgent 的 PATH 很窄，需显式解析）。"""
    import shutil
    for cand in ('npx',):
        if shutil.which(cand):
            return 'npx'
    import os
    nvm = os.path.expanduser('~/.nvm/versions/node')
    if os.path.isdir(nvm):
        try:
            vers = sorted(os.listdir(nvm), reverse=True)
        except Exception:
            vers = []
        for v in vers:
            p = os.path.join(nvm, v, 'bin', 'npx')
            if os.path.isfile(p):
                return p
    for p in ('/opt/homebrew/bin/npx', '/usr/local/bin/npx'):
        if os.path.isfile(p):
            return p
    return 'npx'

def _deploy():
    log.info('▶ 部署前端(npx wrangler deploy)')
    t = time.time()
    try:
        p = subprocess.run([_npx_cmd(), 'wrangler', 'deploy'], cwd=FRONT_DIR, timeout=600,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        out = (p.stdout or '').strip().splitlines()
        for line in out[-8:]:
            log.info('   %s', line)
        ok = p.returncode == 0
        log.info('  %s 部署 (%.0fs)', '✔' if ok else '✘', time.time() - t)
        return ok
    except Exception as e:
        log.info('  ✘ 部署异常: %s', e)
        return False


if __name__ == '__main__':
    sys.exit(main() or 0)
