"""Tiger 同期收益、旧版兼容与逐点重跑的最小样例。"""
from copy import deepcopy
from types import SimpleNamespace
import unittest

import numpy as np

from src.analysis.strategies.base import StrategySignal
from src.analysis.tiger import ORIGINAL_VERSIONS, EMEI, JIUYANG, Limits, PARAMS, VERSIONS
from src.analysis.tiger_study import observe, rank_rows, summarize, sweep_grid, sweep_plans


class StudyV2Test(unittest.TestCase):
    def scenario(self):
        # D+1 是月末，下一月的同日不存在，最后交易日为 28 日。
        days = ["2026-01-29", "2026-01-30", "2026-02-27", "2026-03-02"]
        h = SimpleNamespace(dates=days, opens=[5., 10., 11., 30.], highs=[6., 12., 14., 35.],
                            closes=[5., 11., 13., 30.], volumes=[1.] * 4)
        flags = Limits(np.zeros(4), np.zeros(4), np.ones(4), np.ones(4))
        signal = StrategySignal("600001", days[0], 0, score=25, values={"target": 20.})
        market = {days[0]: (125., 125.), days[1]: (100., 102.), days[2]: (103., 105.),
                  days[3]: (108., 120.)}
        return signal, h, flags, days, market

    def test_net_at_one_month_and_benchmark(self):
        s, h, flags, days, market = self.scenario()
        idx = {d: i for i, d in enumerate(days)}
        r = observe(EMEI, s, "样本", h, flags, days, idx, version="E1", benchmark=market, horizon=None)
        self.assertEqual((r["end"], r["last"]), ("2026-02-28", "2026-02-27"))
        self.assertEqual((r["net"], r["benchmark"], r["excess"]), (29.9, 5., 24.9))
        self.assertFalse(r["win"])
        self.assertTrue(r["positive"])
        self.assertEqual(summarize([r])["positive_rate"], 100.)
        pending = observe(EMEI, s, "样本", h, flags, days[:-1], idx, benchmark=market, horizon=None)
        self.assertIsNone(pending["net"])
        self.assertIsNone(summarize([pending])["excess"])
        self.assertEqual(summarize([pending])["returns"], 0)
        self.assertIsNone(summarize([])["positive_rate"])

    def test_only_one_field_changed(self):
        for key, tag in VERSIONS.items():
            base = PARAMS[tag]
            plans = list(sweep_plans(key))
            self.assertEqual(len(plans), sum(len(g) - 1 for g in sweep_grid(key).values()))
            for factor, v, snapshot in plans:
                section, name = factor.split(".")
                copy = deepcopy(base)
                copy[section][name] = v
                self.assertEqual(snapshot, copy)
                self.assertNotEqual(snapshot, base)
            self.assertNotEqual(base, PARAMS[ORIGINAL_VERSIONS[key]])

    def test_summary_nulls_are_not_zero(self):
        outcome = dict(mature=True, win=False, sellable_win=False, key=JIUYANG, day="2026-06-15",
                       code="600001", score=10., status="未命中", start="2026-06-16", net=-5., excess=None)
        rank_rows([outcome])
        s = summarize([outcome])
        self.assertIsNone(s["excess"])
        self.assertEqual(s["win"], 0)
        self.assertEqual(s["tail"], -5.)
        self.assertEqual(s["positive_rate"], 0)
