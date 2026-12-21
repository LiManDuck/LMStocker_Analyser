"""分时研究的时钟、排除项、次日买卖、样本配对和本地归档。"""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from src.analysis.price_exit import exit_path, exit_comparison, first_touch
from src.analysis.research_signals import PULSE, VARIANTS
from src.analysis.strategies.offensive_intraday.signal import apply_last_day, find_signals
from src.analysis.strategies.index_rebound import (
    ReboundConfig, candidates, eligible, market_legs,
)
from src.data.minute_archive import archive, historical_minutes, ingest


def bar():
    minutes = [*range(571,691), *range(781,901)]
    return dict(times=[f'{t//60:02}{t%60:02}' for t in minutes],
                **{f:np.full(240,100.) for f in ('open','low','high','close','volume')})


class Minute(unittest.TestCase):
    def test_t1_touch_and_lock(self):
        dates = list('abcdefg')
        ix = dict(zip(dates,range(7)))
        op,hi,lo,cl,vol = np.full((5,7),10.)
        prices = ix,op,hi,lo,cl,vol
        self.assertEqual(exit_path(dates,prices,1)['date'],'g')
        lo[1]=9.5
        self.assertEqual(exit_path(dates,prices,1)['reason'],'到期')
        lo[1]=9.49
        self.assertIsNone(exit_path(dates[:2],prices,1))
        op[2]=hi[2]=lo[2]=cl[2]=9.
        op[3]=8.6
        result=exit_path(dates,prices,1)
        self.assertEqual((result['date'],result['price'],result['trigger']),('d',8.6,'b'))
        lo[1]=10.
        hi[1]=11.
        self.assertEqual(exit_path(dates,prices,1)['reason'],'涨停')
        self.assertEqual(exit_path(dates,prices,1)['date'],'d')

    def test_intraday_order(self):
        b=bar()
        b['high'][10]=110.
        b['low'][11]=94.
        self.assertEqual(first_touch(1000,1100,940,1100,949,b)[0],'涨停')
        b['low'][10]=94.
        self.assertEqual(first_touch(1000,1100,940,1100,949,b)[0],'止损')
        self.assertEqual(first_touch(940,1050,920,1100,949)[1],940)
        rows = [dict(day='a',rank=1,score=10,exit=dict(date='c',net=2,reason='涨停',delayed=False),
                     **{'5':['d',-1]})]
        self.assertEqual(exit_comparison(rows,'d',[])['first']['n'],0)
        result=exit_comparison(rows,'e',[])['first']
        self.assertEqual((result['rule']['win'],result['fixed']['win']),(100.,0.))

    def test_strict_pulses(self):
        cfg=next(x for x in VARIANTS[PULSE] if x.tag=='v5b').config(PULSE)
        self.assertEqual(apply_last_day(dict(cnt=3,last_cnt=1,active_days=2,window_score=40,last_score=80),cfg),60)
        self.assertIsNone(apply_last_day(dict(cnt=4,last_cnt=0),cfg))
        bars={d:bar() for d in 'abc'}
        for b in bars.values():
            for field in ('low','high','close'):
                b[field][40:]=102
            b['volume'][40]=1000
        s,=find_signals('600001',bars,cfg)
        self.assertEqual((s.values['last_cnt'],s.values['active_days']),(1,3))
        bars['c']['times'][39]=''
        self.assertFalse(find_signals('600001',bars,cfg))

    @patch('src.analysis.strategies.index_rebound.industry',return_value='610101')
    def test_late_not_early(self,industry):
        index=bar()
        index['close'][30:35]=[100.,99.98,99.95,99.92,99.8]
        index['close'][35:]=99.7
        legs=market_legs({'d':index})
        stock=bar()
        stock['close'][38:42]=[100.35,100.7,101.,101.4]
        stock['high']=stock['close'].copy()
        stock['volume'][38:42]=200.
        cfg=ReboundConfig(exclude_coal=True)
        def detect():
            return candidates('600001',SimpleNamespace(dates=['d']),{'d':stock},legs,cfg)
        s,=detect()
        self.assertGreaterEqual(s.values['attack'],s.values['confirm'])
        self.assertGreater(s.values['confirm'],s.values['trough'])
        stock['high'][33]=101.
        self.assertEqual(detect(),[])
        for code,sw in [('600030','490101'),('600188','740101'),('600000','480101'),
                        ('601857','610101'),('600001',''),('688001','610101')]:
            self.assertFalse(eligible(code,sw,cfg))

    def test_small_cap_turnover_and_strength(self):
        from src.analysis.strategies.offensive_intraday.short import CONFIGS,score
        v=dict(last_force=77,prev_force=65,prev_cnt=1,last_cnt=2,turnover=4.5,relative=1.8,
               float_cap=60,retention=.51,warm5=1.3,warm15=1.,flat=False)
        self.assertIsNotNone(score(v,CONFIGS['T3']))
        self.assertIsNone(score(dict(v,last_force=64),CONFIGS['S2']))
        self.assertIsNone(score(dict(v,float_cap=81),CONFIGS['T9']))
        self.assertIsNone(score(dict(v,prev_cnt=0),CONFIGS['T9']))
        self.assertIsNone(score(dict(v,last_cnt=1),CONFIGS['T9']))
        self.assertGreater(score(v,CONFIGS['T9']),score(dict(v,turnover=9),CONFIGS['T9']))
        self.assertIsNone(score(v,CONFIGS['S4']))
        self.assertIsNotNone(score(v,CONFIGS['S3']))
        self.assertIsNotNone(score(dict(v,prev_cnt=2,last_cnt=0,flat=True),CONFIGS['S6']))
        for t in (5,8,8.01):
            flags=[score(dict(v,turnover=t),CONFIGS[k]) is not None for k in ('T8','T4')]
            self.assertEqual(sum(flags),1)

    def test_next_three_limit(self):
        from scripts.study.run_pulse_study import observe,segment
        raw={d:[10,10.2,9.9,10,200,10,2,0,1,3] for d in 'abc'}
        raw['a'][1]=11
        r=observe(list('abc'),raw,{})
        self.assertEqual((r['first_hit'],r['seal'],r['exit']['date'],r['sellable_hit']),(1,0,'b',False))
        self.assertTrue(r['exit']['delayed'])
        raw['a'][0]=11
        r=observe(list('abc'),raw,{})
        self.assertTrue(r['first_hit'])
        self.assertNotIn('start',r)
        raw['a'][:2]=[10,10.2]
        raw['c'][1]=raw['c'][3]=11
        r=observe(list('abc'),raw,{})
        self.assertEqual((r['first_hit'],r['seal'],r['exit']['date']),(3,3,'c'))
        sample=[dict(r,day='0',rank=1,turnover=4,score=50)]
        self.assertEqual(segment(sample,[],'','c')['three']['n'],0)
        self.assertEqual(segment(sample,[],'','d')['three']['hit'],100)
        raw['b'][7]=1
        self.assertNotIn('first_hit',observe(list('abc'),raw,{}))

    def test_prewindow_volume_and_no_lookahead(self):
        from src.analysis.strategies.offensive_intraday.short import features
        dates=[f'2026-01-{d:02d}' for d in range(1,42)]
        bars={d:bar() for d in dates[37:40]}
        bars[dates[39]]['close'][40:]=102.
        bars[dates[39]]['volume'][40]=1000.
        raw={d:[10,10.2,9.9,10,1e7,10,2,0,1,3] for d in dates}
        h=SimpleNamespace(dates=dates,volumes=np.ones(41),closes=np.ones(41)*10,
                          highs=np.ones(41)*10,lows=np.ones(41)*10)
        h.volumes[32:37]=2
        h.volumes[37:40]=100
        _,v=next(features('600001',h,bars,raw))
        self.assertEqual((v['warm5'],v['float_cap'],v['turnover']),(2.,50.,2.))
        raw[dates[-1]][6]=.1
        self.assertEqual(next(features('600001',h,bars,raw))[1],v)
        raw[dates[39]][6]=.1
        self.assertFalse(list(features('600001',h,bars,raw)))

    def test_date_and_units_of_float_snapshot(self):
        from src.data.float_snapshot import parse
        from src.analysis.strategies.offensive_intraday.short import live_float
        data=['']*46
        for i,val in [(2,'600000'),(3,10),(6,300000),(30,'20261216113505'),(38,3),(44,100),(45,110)]:
            data[i]=str(val)
        quote=parse('~'.join(data),'2026-12-16',['600000'])
        self.assertEqual(quote[3],1e9)
        self.assertIsNone(parse('~'.join(data),'2026-12-15',['600000']))
        data[38]='30'
        self.assertIsNone(parse('~'.join(data),'2026-12-16',['600000']))
        with patch('src.analysis.strategies.offensive_intraday.short.master_shares',return_value=('',{})):
            days=['2026-12-15','2026-12-16','2027-03-20']
            m=live_float('600000',days,{},[(quote[1],quote[3])])
            self.assertIsNone(m[days[0]])
            self.assertEqual(m[days[1]],('2026-12-16',1e9))
            self.assertIsNone(m[days[2]])

    def test_archive(self):
        import pandas as pd
        frame=pd.DataFrame(dict(timestamp=pd.to_datetime(['2026-01-05 09:31','2026-01-05 09:32']),
                                open=[10.,11.],high=[11.,12.],low=[10.,11.],close=[11.,12.],volume=[99.,10.]))
        with tempfile.TemporaryDirectory() as root, patch('pandas.read_parquet',return_value=frame):
            file=Path(root)/'data'
            file.write_bytes(b'one')
            with archive(Path(root)/'archive.db') as db:
                self.assertEqual(ingest(db,'v','600001',file),2)
                self.assertEqual(ingest(db,'v','600001',file),0)
                b=historical_minutes(db,'v','600001')['2026-01-05']
                self.assertEqual(b['times'],['0931','0932'])
                self.assertEqual(b['close'].tolist(),[11.,12.])
                self.assertFalse(historical_minutes(db,'v','600001',first='2026-01-06'))
