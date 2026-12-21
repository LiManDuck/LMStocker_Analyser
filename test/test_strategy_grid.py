import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

import numpy as np

from front.desk import month_start, pulse_orders
from front.panorama import monsters
from front.rotation import wilder
from scripts.study.run_strategy_grid import GRID,variations
from scripts.daily.refresh_tracking import refresh
from src.analysis.factor_report import trajectory
from src.analysis.strategies.bottom_surge import fastest, setup, SurgeConfig
from src.analysis.strategies.offensive_intraday.short import prior_boards,score,CONFIGS
from src.data.selection_store import store,load,connect


class StrategyGridTests(unittest.TestCase):
    def test_surge_cannot_jump_lunch_or_gap(self):
        clock=[f'{i//60:02d}{i%60:02d}' for i in [*range(571,691),*range(781,901)] if i!=800]
        prices=[10. if i<'1300' else 12. if i<'1320' else 18. if i<'1350' else 18.3 for i in clock]
        result=fastest(dict(times=clock,close=prices),.2)
        self.assertEqual(result[:2],('1349','1350'))
        self.assertGreater(result[-1],80)
        self.assertIsNone(fastest(dict(times=clock[:-1],close=prices[:-1]),.2))

    def test_surge_prior_only(self):
        h=SimpleNamespace(closes=[10.]*61,lows=[8.]*61,volumes=[999]+[1]*58+[10,25])
        self.assertEqual(setup(h,60,SurgeConfig()),(2.5,25))
        h.volumes[60]=24.99
        self.assertIsNone(setup(h,60,SurgeConfig()))

    def test_seal_clock_and_close(self):
        days=[str(i) for i in range(13)]
        pos={d:i for i,d in enumerate(days)}
        h=SimpleNamespace(dates=days,closes=[10.]*13,highs=[10.]*13,volumes=[1.]*13)
        for i in [1,2,7,9,12]:
            h.highs[i]=11.
            if i!=9:
                h.closes[i]=11.
        h.closes[1]=10.
        a=prior_boards(h,12,{},days,pos,pos)
        self.assertEqual((a['board_5'],a['board_10'],a['last_board']),(1,2,'7'))
        # 市场日历的第 5 个交易日缺包时，不允许用第 6 日来补。
        days2=days[:8]+['gap']+days[8:]
        b=prior_boards(h,12,{},days2,{d:i for i,d in enumerate(days2)},pos)
        self.assertEqual((b['board_5'],b['board_10']),(0,1))

    def test_independent_boards(self):
        v=dict(prior_force=90,prev_force=30,last_force=0,eligible_three=True,pairs3=[[90,30,3]],
               last_cnt=0,prev_cnt=1,cnt=3,float_cap=30,turnover=3,board_5=0,board_10=1)
        self.assertIsNone(score(v,CONFIGS['T10']))
        self.assertEqual(score(v,CONFIGS['T11']),40)
        self.assertIsNone(score(v,CONFIGS['T11c']))
        self.assertEqual(score(v,CONFIGS['T11d']),40)
        rows=[dict(code='600111',day_score=None,rolling_score=40),dict(code='600110',day_score=72,rolling_score=33)]
        pulse_orders(rows)
        self.assertEqual(rows[0]['day_rank'],1)
        self.assertEqual(rows[0]['rolling_rank'],2)
        self.assertNotIn('day_rank',rows[1])

    def test_exclusive_auction_entry(self):
        days=['a','b','c','d']
        prices=({d:i for i,d in enumerate(days)},*[np.array(a) for a in (
            [10.,10.,10.5,11.],[10.,11.,11.,12.],[9.,10.,10.,10.],[10.,11.,11.,12.],[1]*4)])
        book={'index':prices,'600011':prices}
        normal=trajectory(book,days,'600011','b')
        opening=trajectory(book,days,'600011','b',same_open=True)
        self.assertEqual((normal['start'],normal['1'][0]),('c','d'))
        self.assertEqual((opening['start'],opening['1'][0]),('b','c'))
        self.assertEqual(opening['session'],10)
        self.assertAlmostEqual(opening['1'][1],9.9)

    def test_monster_strict_and_suspended(self):
        t=[str(i).zfill(2) for i in range(31)]
        pos=dict(zip(t,range(31)))
        h=SimpleNamespace(closes=[10.]*30+[23.],volumes=[1.]*31,dates=t)
        self.assertFalse(monsters(h,pos,'00','30'))
        h.closes[-1]=23.01
        self.assertEqual(monsters(h,pos,'00','30'),[['30',130.1,'00']])
        h.volumes[2]=0.
        self.assertFalse(monsters(h,pos,'00','30'))

    def test_rsi_seed_and_reset(self):
        for x,expected in [(0,50),(.02,100),(-.01,0)]:
            self.assertEqual(wilder(range(14),dict.fromkeys(range(14),x)),[expected])
        self.assertEqual(wilder(range(16),dict.fromkeys(range(15),.01)),[])
        self.assertEqual(wilder(range(3),{0:.1,1:-1/11,2:.1},2),[50.,75.])

    def test_refresh_does_not_change_older(self):
        self.assertEqual(month_start('2024-03-31'),'2024-02-29')
        self.assertEqual(month_start('2026-01-31'),'2025-12-31')
        t=['2026-10-20','2026-11-18','2026-12-18']
        h=SimpleNamespace(dates=t,closes=[10.,11.,12.],opens=[10.]*3,volumes=[1]*3)
        data={'rows':[{'day':d,'code':'600001','rank':1,'latest':4} for d in t]}
        first=json.dumps(data['rows'][0])
        n,_=refresh(data,{'600001':h},t,month_start(t[-1]),True)
        self.assertEqual(n,2)
        self.assertEqual(first,json.dumps(data['rows'][0]))
        self.assertEqual(data['rows'][1]['latest'],20)
        self.assertEqual(data['rows'][1]['session'],10)

    def test_versioned_history(self):
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/'x.db'
            def put(version):
                store('a',[('d','replay',dict(version=version,stocks=[]))],path,refresh=True)
            put('one')
            put('one')
            put('two')
            self.assertEqual(load('a','replay',path)['d']['version'],'two')
            db=connect(path)
            self.assertEqual(db.execute('SELECT count(*),sum(active) FROM frames').fetchone(),(2,1))
            db.close()

    def test_grid_single_field(self):
        for key in GRID:
            vs=variations(key)
            for v in vs[1:]:
                if v.tag=='auction':
                    continue
                a=next(x for x in vs if x.tag=='auction') if v.tag.startswith('Q') else vs[0]
                old,new=vars(a.config(key)),vars(v.config(key))
                self.assertEqual(sum(x!=new[k] for k,x in old.items()),1)
