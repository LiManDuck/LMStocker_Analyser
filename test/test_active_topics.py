"""三态活跃过滤的时点和题材字典的聚合边界。"""
from dataclasses import replace
from types import SimpleNamespace
import unittest

import numpy as np

from config.concepts import classify, pending, market_topic
from front.desk import theme_counts
from scripts.study.run_strategy_grid import conditional_grid, balanced_grid
from src.analysis.research_signals import PROB, active_versions
from src.analysis.strategies.base import StrategySignal
from src.analysis.strategies.conditional_strength import activity_score


class ActivityTest(unittest.TestCase):
    def setUp(self):
        self.config = active_versions([PROB])[PROB].config(PROB)
        self.h = SimpleNamespace(closes=np.full(122, 100.), highs=np.full(122, 102.5),
                                 lows=np.full(122, 100.), volumes=np.ones(122))
        self.h.highs[0] = 135
        self.h.highs[60] = 125
        self.h.highs[119] = self.h.closes[119] = 103

    def score(self, **changes):
        self.s = StrategySignal('600000', '2026-12-18', 119, 50.)
        return activity_score(self.s, self.h, replace(self.config, **changes), 71.2)

    def test_inclusive_and_no_leakage(self):
        self.assertEqual(self.score(), 71.2)
        self.assertEqual(self.s.values['rally_days20'], 1)
        self.assertEqual(self.s.values['median_range20'], 2.5)
        self.h.highs[120:] = 300
        self.h.closes[120:] = 300
        self.assertEqual(self.score(), 71.2)
        self.h.highs[60] = 124.9
        self.assertIsNone(self.score())
        self.h.highs[60] = 125
        self.h.highs[0] = 134
        self.assertIsNone(self.score())

    def test_one_spike_cannot_replace_activity(self):
        self.h.highs[100:119] = 101
        self.assertIsNone(self.score())
        self.h.highs[100:119] = 103
        self.h.closes[119] = 102.99
        self.assertIsNone(self.score())
        self.h.closes[119] = 103
        self.h.volumes[100] = 0
        self.assertIsNone(self.score())

    def test_volatility_guard_and_ablation(self):
        self.h.closes[100:119:2] = 106
        self.h.highs[100:119:2] = 106
        self.assertIsNone(self.score())
        self.assertEqual(self.score(sigma20_max=None),71.2)

    def test_single_factor_versions(self):
        for grid, parent in ((conditional_grid(), 'C1'), (balanced_grid(), 'V1')):
            i = next(j for j, v in enumerate(grid) if v.tag == parent)
            control = vars(grid[i].config(PROB))
            for v in grid[i+1:]:
                self.assertEqual(sum(control[k] != x for k, x in vars(v.config(PROB)).items()), 1)
            self.assertFalse(hasattr(grid[0].config(PROB), 'box60_min'))


class TopicTest(unittest.TestCase):
    def test_parent_dedup_and_exclusions(self):
        raw = dict(industry='电网设备', concepts=['特高压', ' 电网自动化 ', '电网自动化设备',
                  '东财热门股', '东方财富热股', '昨日涨停', '新词', '新词', '人工智能'])
        s = classify(raw)
        self.assertCountEqual(s['topics'], ['电力电网', '人工智能'])
        self.assertEqual(theme_counts([s])['上位概念','电力电网'], 1)
        self.assertEqual(len(s['concepts']), 4)
        self.assertEqual(pending({'600000':raw}), {'新词':1})
        self.assertEqual(classify(dict(industry='电网设备'))['topics'], ['电力电网'])
        self.assertEqual(classify(dict(industry='电力设备'))['topics'], [])
        self.assertIn('东方财富热股', raw['concepts'])
        self.assertFalse(market_topic('东财热门股榜'))
        self.assertTrue(market_topic('智能电网'))
        self.assertTrue(market_topic('券商概念'))

    def test_fine_only(self):
        s = classify(dict(concepts=['央国企改革','海南自贸','西部大开发']))
        self.assertEqual(s['topics'], ['海南自贸港'])
        self.assertEqual(len(s['concepts']), 3)
