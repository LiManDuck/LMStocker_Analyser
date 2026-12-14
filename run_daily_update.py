#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一键日更：更新数据(主表/快照/大盘/板块/概念) + 跑各策略选股 + 重建前端 + 可选部署。

用法：
  python run_daily_update.py                       # 默认：更新数据 + 重建前端(main_board)
  python run_daily_update.py --deploy              # 额外 npx wrangler deploy
  python run_daily_update.py --skip-market --skip-snapshot
  python run_daily_update.py --with-history        # 顺带刷新深历史(慢)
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
        results.append(('大盘/板块/概念', run('同步大盘/板块/概念', [PY, 'sync_market_data.py', '--days', '6'])))

    # 深历史：一键日更默认**全量重拉**（不做“是否够新”的猜测），由 build_site --force-history 执行
    # --skip-history 可跳过重拉（仅用本地已有数据）

    # 重建前端（选股 + 回测 + 大盘视图）
    # 分钟级策略（进攻型分时）依赖 1 分钟数据下载，易被数据源限流；默认排除，单独触发。
    exclude = '' if args.include_minute else MINUTE_STRATEGIES
    cmd = [PY, '-m', 'front.build_site', '--strategies', 'all', '--universe', args.universe,
           '--top', str(args.top), '--backtest-top', str(args.backtest_top), '--out', FRONT_DIR]
    if not args.skip_history:
        cmd.append('--force-history')
    if exclude:
        cmd += ['--exclude', exclude]
        log.info('本次排除分钟级策略: %s（用 --include-minute 可包含）', exclude)
    results.append(('重建前端', run('重建前端静态站', cmd, timeout=1800)))

    if args.deploy:
        results.append(('部署Cloudflare', _deploy()))

    log.info('=' * 60)
    for name, ok in results:
        log.info('  %s %s', '✔' if ok else '✘', name)
    log.info('总计 %.0fs', time.time() - t0)
    return 0 if all(ok for _, ok in results) else 1


def _deploy():
    log.info('▶ 部署前端(npx wrangler deploy)')
    t = time.time()
    try:
        p = subprocess.run(['npx', 'wrangler', 'deploy'], cwd=FRONT_DIR, timeout=600,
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
