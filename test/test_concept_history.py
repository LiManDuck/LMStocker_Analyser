"""两周看板完全离线的日历、来源、覆盖与缺失行情回归。"""
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from bs4 import BeautifulSoup
import requests

from front.concept_history import constituents, moves, publish, recent_days, trend
from front.concept_ranks import concept_days
from scripts.data import sync_concept_history as sync
from src.analysis.factor_report import write_json


class HistoryTest(unittest.TestCase):
    def setUp(self):
        self.dates = ['2026-12-07', '2026-12-08', '2026-12-09', '2026-12-21']
        self.names = list('甲乙丙丁戊己庚辛壬癸')
        self.rows = [dict(name=n, change_pct=5-i) for i,n in enumerate(self.names)]
        self.by_day = concept_days([dict(date=self.dates[-1], rows=self.rows)], self.dates, {})
        self.changes = {n:{'2026-12-08':i/100} for i,n in enumerate(self.names)}
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / 'market/concept_history'

    def test_snapshot_priority_full_series_and_thin_day(self):
        self.changes['甲']['2026-12-21'] = -.08
        self.changes['甲']['2026-12-09'] = .19
        self.changes['举牌'] = {'2026-12-08':.4}
        columns, series = trend(self.dates, self.by_day, self.changes)
        self.assertEqual(recent_days(self.dates), self.dates[1:])
        self.assertEqual([c['source'] for c in columns], ['index','missing','snapshot'])
        self.assertEqual(columns[0]['top'], self.names[::-1][:8])
        self.assertEqual(columns[2]['top'], self.names[:8])
        self.assertEqual(series['甲'], [[0.,10], None, [5,1]])
        self.assertEqual(series['癸'][2], [-4,10])
        self.assertEqual(len(series), 10)
        self.assertEqual(trend([], {}, {}), ([], {}))

    def test_returns_never_bridge_missing_trading_days(self):
        self.assertEqual(moves(self.dates, dict(zip(self.dates, [10, 11, 0, 12]))), [10,None,None])
        self.assertEqual(moves(self.dates, dict(zip(self.dates, [10, None, 10, 9]))), [None,None,-10])
        self.assertEqual(moves(self.dates, dict(zip(self.dates, [10, float('nan'), 9, 9]))), [None,None,0])

    def test_member_date_dedup_scope_and_published_values(self):
        write_json(self.root.parent.parent / 'stock_master.json', dict(records=[
            dict(code=c, name=c) for c in ['600001','600002','300001','688001']]))
        for code, stamp, index in [('600001','2026-12-21','888000'), ('600002','2026-12-22','888000'),
                                   ('300001','2026-12-16','888000'), ('688001','2026-12-20','888009')]:
            write_json(self.root / 'tags' / f'{code}.json', dict(as_of=stamp, tags={index:'甲'}))
        board = dict(name='甲', code='300111', index='888000', as_of='2026-12-21',
                     total=3, stocks={'600001':'甲股'})
        write_json(self.root / 'members/2026-12-21/300111.json', board)
        write_json(self.root / 'raw_prices/300001.json', dict(zip(self.dates,[12,10,10,11])))
        h = SimpleNamespace(dates=self.dates, closes=[1,2,3,4], volumes=[10,0,5,8])
        output = Path(self.tmp.name) / 'concept_history.json'
        publish(output, self.root, self.dates, self.by_day, self.changes, {'600001':h})
        data = json.loads(output.read_text())
        group = data['concepts']['甲']
        self.assertEqual(group['codes'], ['300001','600001'])
        self.assertEqual((group['start'], group['end']), ('2026-12-16','2026-12-21'))
        self.assertEqual(data['stocks']['600001'], ['甲股',[None,None,33.33],False])
        self.assertEqual(data['stocks']['300001'], ['300001',[-16.67,0,10],True])
        board['total'] = 1
        write_json(self.root / 'members/2026-12-21/300111.json', board)
        groups, _ = constituents(self.root, '2026-12-21', ['甲'])
        self.assertEqual(groups['甲']['codes'], ['600001'])

    def test_member_pages_exclude_featured_duplicates_and_reject_partial(self):
        doc = BeautifulSoup('''<input id="clid" value="888111">
          <table><tbody><tr><td>领涨股</td></tr></tbody></table>
          <div class="m-pager-box"><table><tbody><tr><td>1</td><td>000001</td><td>测试</td></tr>
          </tbody></table></div>''','lxml')
        with patch.object(sync, 'CACHE', self.root), patch.object(sync,'detail',return_value=(doc,1)):
            self.assertEqual(sync.members('甲','300111',1,'2026-12-21')['stocks'], {'000001':'测试'})
            with self.assertRaises(ValueError):
                sync.members('甲','300111',2,'2026-12-21')
            self.assertEqual(json.loads((self.root/'members/2026-12-21/300111.json').read_text())['total'],1)

    def test_f10_stops_on_throttle(self):
        reply = requests.Response()
        reply.status_code = 403
        with patch.object(sync,'CACHE',self.root), patch.object(sync,'stock_names',return_value=['000001','000002']), \
                patch.object(sync,'get',side_effect=requests.HTTPError(response=reply)) as fetch:
            sync.refresh_tags('2026-12-21', 2, 1)
            self.assertEqual(fetch.call_count,1)
