"""同花顺概念资金流涨幅榜，使用合成样本，不联网。"""
from datetime import datetime
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import pandas as pd

from front.concept_ranks import concept_ranks
from src.data import market_data
from src.data.market_data import fetch_concept_rank_ths


class ConceptRankTest(unittest.TestCase):
    def setUp(self):
        self.calendar = ['2026-12-17', '2026-12-18', '2026-12-21']
        self.rows = [dict(name=f'概念{i}', change_pct=25-i) for i in range(25)]
        self.changes = {r['name']: {'2026-12-18': r['change_pct'] / 100,
                                     '2026-12-21': -0.05} for r in self.rows}

    def test_parse_stage_percent_and_bad_values(self):
        frame = pd.DataFrame({'行业': ['甲', '乙', '丙', '丁'], '阶段涨跌幅': ['10.87%', '-1.10％', '--', None],
                              '净额': [float('nan'), -0.2, 1, 3]})
        with patch('src.data.market_data._retry', return_value=frame):
            rows = fetch_concept_rank_ths('3日排行')
        self.assertEqual([r['change_pct'] for r in rows], [10.87, -1.1, None, None])
        self.assertIsNone(rows[0]['net_flow'])
        self.assertEqual(rows[1]['net_flow'], -0.2)

    def test_leader_is_not_the_board(self):
        df = pd.DataFrame([{'行业':'甲', '领涨股-涨跌幅':9.99, '行业-涨跌幅':2.66, '领涨股':'乙'}])
        with patch('src.data.market_data._retry', return_value=df):
            self.assertEqual(fetch_concept_rank_ths()[0]['change_pct'], 2.66)
        with patch('src.data.market_data._retry', return_value=df.drop(columns=['行业-涨跌幅'])):
            with self.assertLogs('src.data.market_data', level='WARNING'):
                self.assertIsNone(fetch_concept_rank_ths())

    def test_verified_weekend_and_null_periods(self):
        # 周末采集、周五收盘，旧版多周期文件未留下有效涨幅。
        snapshot = dict(date='2026-12-20', rows=self.rows,
                        periods={'3日排行':[dict(name='甲', change_pct=None)], '5日排行':self.rows})
        self.changes['概念0']['2026-12-18'] += .0001
        hot, latest, audit = concept_ranks([snapshot], self.calendar[:2], self.changes)
        self.assertEqual(list(hot), ['2026-12-18'])
        self.assertEqual(len(hot['2026-12-18']), 8)
        self.assertEqual(latest['date'], '2026-12-18')
        self.assertEqual(list(latest['periods']), ['即时', '5日排行'])
        self.assertEqual(len(latest['periods']['即时']), 20)
        self.assertEqual(audit['2026-12-18']['matched'], 25)
        self.assertEqual(audit['2026-12-18']['captured'], '2026-12-20')
        self.assertEqual(snapshot['date'], '2026-12-20')

    def test_no_cross_day_without_evidence_or_on_conflict(self):
        with self.assertLogs('front.concept_ranks', level='WARNING'):
            for day, changes in [('2026-12-20', {}), ('2026-12-21', self.changes)]:
                snapshot = dict(date=day, rows=self.rows)
                self.assertEqual(concept_ranks([snapshot], self.calendar, changes), ({}, {}, {}))
        _, latest, audit = concept_ranks([dict(date='2026-12-18', rows=self.rows)], self.calendar, {})
        self.assertFalse(audit[latest['date']]['verified'])

    def test_trading_day_preferred_and_filters_do_not_mutate_source(self):
        fri = dict(date='2026-12-18', rows=[dict(name='举牌',change_pct=29), *self.rows, self.rows[0]])
        sun = dict(date='2026-12-20', rows=self.rows)
        for pair in ([sun,fri], [fri,sun]):
            hot, _, audit = concept_ranks(pair, self.calendar, self.changes)
            self.assertEqual(hot['2026-12-18'], self.rows[:8])
            self.assertEqual(audit['2026-12-18']['captured'], '2026-12-18')
            self.assertEqual(audit['2026-12-18']['excluded_top8'], ['举牌'])
            self.assertEqual(len(fri['rows']), 27)

    def test_ties_and_missing_day_never_inherit_old_periods(self):
        rows = [dict(name='乙',change_pct=2.3),dict(name='甲',change_pct=2.3)]
        snapshots = [dict(date='2026-12-17', rows=self.rows, periods={'10日排行': self.rows}),
                     dict(date='2026-12-21', rows=rows)]
        hot, latest, _ = concept_ranks(snapshots, self.calendar, {})
        self.assertNotIn('2026-12-18', hot)
        self.assertEqual(latest, dict(date='2026-12-21', periods={'即时':rows}))

    def test_intraday_and_partial_fetch_do_not_overwrite_close(self):
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(market_data, 'CACHE_DIR', tmp),
            patch.object(market_data, 'datetime') as clock,
            patch.object(market_data, 'fetch_board_names', return_value=None),
            patch.object(market_data, 'fetch_fund_flow_rank', return_value=None),
            patch.object(market_data, 'compute_market_amount_ths', return_value=None),
            patch.object(market_data, 'fetch_concept_rank_periods') as fetch,
        ):
            target = Path(tmp) / 'concept_rank_20261221.json'
            clock.now.return_value = datetime(2026, 12, 21, 11, 30)
            market_data.sync_market_data(days=0)
            fetch.assert_not_called()
            self.assertFalse(target.exists())
            clock.now.return_value = datetime(2026, 12, 21, 16, 0)
            fetch.return_value = {'即时':self.rows}
            market_data.sync_market_data(days=0)
            original = target.read_bytes()
            self.assertEqual(json.loads(original)['rows'], self.rows)
            fetch.return_value = {'3日排行':self.rows}
            with self.assertLogs('src.data.market_data', level='WARNING'):
                market_data.sync_market_data(days=0)
            self.assertEqual(target.read_bytes(), original)
