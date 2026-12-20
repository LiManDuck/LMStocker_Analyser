"""Tiger 第三版的次日入场、60 交易日、最高价分档与可卖期边界。"""
from copy import deepcopy
from datetime import date, timedelta
from types import SimpleNamespace
import unittest

import numpy as np

from src.analysis.strategies.base import StrategySignal
from src.analysis.tiger import JIUYANG, EMEI, Limits, PARAMS, VERSIONS, BASE_VERSIONS
from src.analysis.tiger_study import bucket_index, observe, summarize


class TigerV3Test(unittest.TestCase):
    def setUp(self):
        self.days = [(date(2025, 1, 1) + timedelta(i)).isoformat() for i in range(90)
                     if (date(2025, 1, 1) + timedelta(i)).weekday() < 5]
        n = len(self.days)
        self.h = SimpleNamespace(dates=self.days, opens=[10.] * n, highs=[10.] * n,
                                 closes=[10.] * n, volumes=[1.] * n)
        self.flags = Limits(np.zeros(n), np.zeros(n), np.ones(n), np.ones(n))
        self.signal = StrategySignal("600001", self.days[0], 0, score=25, values={"target": 16.})

    def outcome(self, n=62):
        calendar = self.days[:n]
        return observe(JIUYANG, self.signal, "样本", self.h, self.flags, calendar,
                       {day: i for i, day in enumerate(calendar)},
                       benchmark={day: (100., 105.) for day in calendar})

    def test_only_one_changed_parameter(self):
        base = deepcopy(PARAMS[BASE_VERSIONS[JIUYANG]])
        self.assertEqual(base["trigger"]["b_volume_min"], 1.5)
        base["trigger"]["b_volume_min"] = None
        self.assertEqual(base, PARAMS[VERSIONS[JIUYANG]])
        self.assertEqual(VERSIONS[EMEI], BASE_VERSIONS[EMEI])

    def test_exclusive_thresholds(self):
        for v, b in [(0.9, 0), (1, 0), (1.001, 1), (1.19999, 1), (1.2, 2), (1.5, 3), (2, 4), (3, 5)]:
            self.assertEqual(bucket_index(v), b)
        self.assertEqual(self.outcome()["bucket"], 0)

    def test_sixty_market_days_inclusive(self):
        self.h.highs[0], self.h.highs[60], self.h.highs[61] = 50., 20., 30.
        self.h.closes[60] = 12.
        r = self.outcome()
        self.assertEqual((r["bars"], r["start"], r["end"], r["last"]),
                         (60, self.days[1], self.days[60], self.days[60]))
        self.assertEqual((r["target"], r["peak"], r["bucket"], r["hit_day"]),
                         (20., 20., 4, self.days[60]))
        self.assertEqual((r["net"], r["excess"]), (19.9, 14.9))
        self.assertEqual(r["sellable_bucket"], 4)
        self.assertAlmostEqual(r["a_multiple"], 2.5)

    def test_entry_high_may_not_be_sellable(self):
        self.h.highs[1] = 24.
        r = self.outcome()
        self.assertEqual((r["bucket"], r["sellable_bucket"], r["a_bucket"], r["a_sellable_bucket"]),
                         (4, 0, 5, 2))
        self.assertTrue(r["win"])
        self.assertFalse(r["sellable_win"])
        self.assertEqual(r["a_hit_day"], self.days[1])
        self.assertIsNone(r["a_sellable_day"])
        self.h.highs[1] = 17.
        r = self.outcome()
        self.assertFalse(r["win"])
        self.assertTrue(r["a_win"])
        self.assertEqual(summarize([r])["a_wins"], 1)

    def test_early_hit_and_missing_quote_stay_out(self):
        self.h.highs[20] = 30.
        early = self.outcome(60)
        self.assertEqual(early["bars"], 59)
        self.assertEqual(early["status"], "提前触及")
        self.h.volumes[60] = 0.
        gap = self.outcome()
        self.assertEqual(gap["status"], "区间缺口")
        self.flags.blocked[1] = 1
        blocked = self.outcome()
        self.assertEqual(blocked["status"], "开盘近涨停")
        totals = summarize([early, gap, blocked])
        self.assertEqual((totals["n"], totals["open_limit"], totals["early"], totals["gaps"]), (0, 1, 1, 1))
        self.assertEqual(totals["buckets"], [0] * 6)
        for row in (early, gap, blocked):
            for key in ("net", "bucket", "a_bucket", "sellable_bucket", "win", "a_win"):
                self.assertIsNone(row[key])
