#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""tiger_capture 策略回测 CLI（底部两次涨停，不按固定卖出）。

在过去三年(约 750+ 交易日)深历史上，枚举所有满足'底部两次涨停'形态的信号，
对每个信号观测 B+1 开盘买入后未来多个交易日(5/10/20/40/60/120/250)的涨幅分布，
并统计 120 日内最大涨幅/回撤，输出报告到 src/analysis/strategies/tiger_capture/recall_answer/。

运行:
  python run_tiger_capture_recall.py --universe csi300
  python run_tiger_capture_recall.py --universe a_share --history-count 800
  python run_tiger_capture_recall.py --limit 50   # 小样本快速验证
"""
import os
import sys
import asyncio
import argparse
import logging

try:
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
except Exception:
    pass

os.environ['NO_PROXY'] = '*'
os.environ['no_proxy'] = '*'
for _k in ('HTTP_PROXY', 'HTTPS_PROXY', 'http_proxy', 'https_proxy', 'ALL_PROXY', 'all_proxy'):
    os.environ.pop(_k, None)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config.config import LOG_CONFIG
from config.stock_universe import get_universe_stocks, UNIVERSE_RANGES
from src.data.history_fetcher import DeepHistoryFetcher
from src.analysis.strategies.tiger_capture.config import TigerCaptureConfig
from src.analysis.strategies.tiger_capture.recall import generate_report
from src.analysis.strategies.tiger_capture.backtest import DEFAULT_HORIZONS


def setup_logging():
    os.makedirs(os.path.dirname(LOG_CONFIG['file']), exist_ok=True)
    logging.basicConfig(
        level=getattr(logging, LOG_CONFIG['level']),
        format=LOG_CONFIG['format'],
        handlers=[logging.FileHandler(LOG_CONFIG['file'], encoding='utf-8'),
                  logging.StreamHandler(sys.stdout)],
    )


def main():
    setup_logging()
    logger = logging.getLogger(__name__)
    logger.info('=== tiger_capture 回测脚本启动 ===')

    parser = argparse.ArgumentParser(description='tiger_capture 底部两次涨停回测(不按固定卖出)')
    parser.add_argument('--universe', default='csi300',
                        help='股票范围(逗号分隔)，可选: ' + ','.join(UNIVERSE_RANGES) + '；默认 csi300(本地缓存)')
    parser.add_argument('--limit', type=int, default=None, help='仅取前 N 只做回测(测试用)')
    parser.add_argument('--history-count', type=int, default=800, help='深历史日K根数，默认 800(约三年)')
    parser.add_argument('--horizons', default='5,10,20,40,60,120,250',
                        help='未来观察期(交易日,逗号分隔)，默认 5,10,20,40,60,120,250')
    parser.add_argument('--include-bj', action='store_true', help='a_share 含北交所(默认不含)')
    parser.add_argument('--out-tag', default=None, help='输出文件夹 tag(默认自动)')
    args = parser.parse_args()

    # 1. 配置
    cfg = TigerCaptureConfig()
    horizons = [int(x) for x in args.horizons.split(',') if x.strip()]
    repo_root = os.path.dirname(os.path.abspath(__file__))
    univ_prefix = args.universe.replace(',', '_').replace(' ', '')
    tag = args.out_tag or ('%s__tiger_capture' % univ_prefix)
    out_dir = os.path.join(repo_root, 'src', 'analysis', 'strategies', 'tiger_capture', 'recall_answer', tag)
    logger.info('TigerCaptureConfig=%s', cfg.to_dict())
    logger.info('输出目录=%s', out_dir)

    # 2. 股票池
    ranges = [r.strip() for r in args.universe.split(',') if r.strip()]
    logger.info('股票范围: %s', ranges)
    records = get_universe_stocks(ranges, include_bj=args.include_bj, as_dataframe=False)
    if not records:
        logger.error('股票池为空，退出')
        print('错误: 股票池为空')
        return 1
    if args.limit:
        records = records[:args.limit]
    codes = [r['code'] for r in records]
    code2name = dict((r['code'], r['name']) for r in records)
    logger.info('股票池: %d 只', len(codes))

    # 3. 深历史
    print('\n拉取深历史：%d 只 x %d 日 ...' % (len(codes), args.history_count))
    fetcher = DeepHistoryFetcher(max_concurrent=20, count=args.history_count)
    history_map = asyncio.run(fetcher.fetch_many(codes))
    logger.info('深历史: %d/%d 只成功', len(history_map), len(codes))

    # 4. 回测 + 报告落盘
    print('\n生成回测报告(底部两次涨停, 不按固定卖出)...')
    ranked, stats = generate_report(history_map, code2name, cfg, out_dir, args.history_count, horizons=horizons)

    # 5. 打印汇总
    print('\n' + '=' * 90)
    print('tiger_capture 底部两次涨停  池: %d 只  买入: B+1开盘  总信号: %d' % (len(codes), stats.total_signals))
    print('-' * 90)
    print('%-14s %6s %7s %9s %9s %9s %9s' % ('观察期', '有效', '胜率', '平均', '中位', '超+50%', '翻倍'))
    for T in stats.horizons:
        p = stats.per_horizon.get(T, {})
        print('%-14s %6d %6.0f%% %+8.2f%% %+8.2f%% %7.0f%% %7.0f%%' % (
            str(T) + '日', p.get('valid', 0), p.get('win_rate', 0) * 100,
            p.get('avg_return_pct', 0), p.get('median_return_pct', 0),
            p.get('gt50_pct', 0) * 100, p.get('gt100_pct', 0) * 100))
    mg = stats.max_gain_stats
    print('120日内最大涨幅: 中位 %+.2f%%  超50%%占 %.0f%%  翻倍占 %.0f%%  平均最大回撤 %+.2f%%' % (
        mg.get('median_max_gain_pct', 0), mg.get('gt50_pct', 0) * 100,
        mg.get('gt100_pct', 0) * 100, mg.get('avg_max_dd_pct', 0)))
    print('=' * 90)
    print('\n[OK] 报告已写入 %s/' % out_dir)
    print('   - total_analysis.md  (配置+统计+结论+逐笔Top)')
    print('   - trades.csv / stats.json')
    logger.info('=== tiger_capture 回测完成 ===')
    return 0


if __name__ == '__main__':
    sys.exit(main() or 0)

