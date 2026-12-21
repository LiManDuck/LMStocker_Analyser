#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""参考项目策略（Sequoia-X / KHunter）——前端页面生成器。

19 个参考策略复用同一套 BaseGenerator 能力：
  - 当日/昨日选股：registry 的 compute()（用最后一根日K，即「数据日」的选股结果）；
  - 历史回测：读 test/backtest_<name>_stats.json（scripts/backtest/run_strategy_backtest.py 产物，单版本）。
"""
from typing import List, Type

from .base import BaseGenerator


def _make_ref_generator(name: str, display: str, ma_periods: tuple = None) -> Type[BaseGenerator]:
    class RefGenerator(BaseGenerator):
        strategy_name = name
        backtest_candidates = ['test:' + name]

        def build_selection(self, allow_fallback: bool = True) -> dict:
            # 参考策略的「当日选股」严格基于最后一天数据（= 昨天的数据），
            # 无信号时诚实显示「当日无信号」，不回退到历史回测的旧信号。
            return super().build_selection(allow_fallback=False)

    RefGenerator.__name__ = 'Ref' + ''.join(p.capitalize() for p in name.split('_'))
    RefGenerator.name = name
    RefGenerator.display = display
    RefGenerator.origin = "Sequoia-X" if "(Sequoia-X)" in display else "KHunter"
    if ma_periods:
        RefGenerator.ma_periods = ma_periods
    return RefGenerator


# (name, display, K线均线叠加)
_SPECS = [
    ('ref_turtle_trade', '参考·海龟突破(Sequoia-X)', None),
    ('ref_ma_volume', '参考·均线放量(Sequoia-X)', (5, 20)),
    ('ref_high_tight_flag', '参考·高旗形整理(Sequoia-X)', None),
    ('ref_limit_up_shakeout', '参考·涨停洗盘(Sequoia-X)', None),
    ('ref_uptrend_limit_down', '参考·上升趋势跌停(Sequoia-X)', (20, 60)),
    ('ref_rps_breakout', '参考·RPS突破(Sequoia-X)', None),
    ('ref_morning_star', '参考·启明星(KHunter)', (5,)),
    ('ref_multi_party_cannon', '参考·多方炮(KHunter)', (20,)),
    ('ref_new_stock_drawdown', '参考·次新腰斩(KHunter)', None),
    ('ref_2560', '参考·2560战法(KHunter)', (10, 25)),
    ('ref_multi_golden_cross', '参考·多金叉共振(KHunter)', (5, 20)),
    ('ref_resistance_breakout', '参考·阻力位突破(KHunter)', None),
    ('ref_golden_triangle', '参考·金三角(KHunter)', (5, 10, 20)),
    ('ref_limit_up_pullback', '参考·涨停回马枪(KHunter)', (5,)),
    ('ref_main_uptrend_dip_buy', '参考·主升低吸(KHunter)', (5,)),
    ('ref_oversold_rebound', '参考·超跌反弹(KHunter)', None),
    ('ref_low_stabilize', '参考·低位企稳(KHunter)', None),
    ('ref_immortal_guidance', '参考·仙人指路(KHunter)', (5, 10, 20)),
    ('ref_leader', '参考·龙头(KHunter·近似)', None),
]


def build_ref_generators() -> List[Type[BaseGenerator]]:
    return [_make_ref_generator(n, d, ma) for n, d, ma in _SPECS]
