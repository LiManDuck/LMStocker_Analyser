"""回顾页不以日线反推时序，严格样本和放宽振幅的对照分开。"""
import json
from datetime import date, timedelta
from unittest import TestCase

import numpy as np

from front.build_site import shape_review_data
from scripts.study.run_shape_review import STUDY, price_path
from src.analysis.shape_review import (TIMES, daily_candidates, forward, inspect_pair, matches,
                                       minute_issue, rally_info, seal_events)


class ShapeReviewTest(TestCase):
    def setUp(self):
        self.days = np.array([str(date(2020,1,1)+timedelta(days=i)) for i in range(42)])
        self.market = np.tile([100,101],(42,1))
        self.daily = np.array([[909,980,890,909,24100,909,0,1]]*30+
                              [[910,1000,910,1000,24100,909,0,1],
                               [970,1040,960,1030,48200,1000,0,1]]+
                              [[1030,1030,1000,1030,24000,1030,0,1]]*10)
        self.a = [[t,1000,1000,1000,1000,100] for t in TIMES]
        self.a[0][1:5] = [910]*4
        self.a[10][3:5] = [985,986]
        self.a[11][1:5] = [985,990,985,990]
        self.a[12][1:5] = [990,1000,990,1000]
        self.b = [[t,970,980,960,970,200] for t in TIMES]
        self.b[121][2] = 1040
        for b in self.b[121:]:
            b[1:5] = [1030,1040,1030,1030]

    def candidates(self, code='600000'):
        return daily_candidates(self.days,[code],np.array([self.daily]))[0]

    def test_price_gap_and_strict_volume(self):
        self.assertEqual(self.candidates(),[(0,30)])
        self.assertEqual(self.candidates('300001'),[])
        for px in (960,980):
            self.daily[31,0] = px
            self.assertTrue(self.candidates())
        for px in (959,981):
            self.daily[31,0] = px
            self.assertFalse(self.candidates())
        self.daily[31,0] = 970
        self.daily[31,4] = self.daily[30,4]
        self.assertFalse(self.candidates())

    def test_lookback_and_halts(self):
        clean = self.daily.copy()
        self.daily[15,2] = 600
        self.assertFalse(self.candidates())
        self.daily = clean.copy()
        self.daily[12,7] = 0
        self.assertFalse(self.candidates())
        self.daily = clean.copy()
        self.daily[24,3] = self.daily[25,5] = 826
        self.daily[24,2] = self.daily[25,2] = self.daily[25,0] = 826
        self.daily[25,1] = 909
        self.assertFalse(self.candidates())

    def test_one_break_and_reseal(self):
        self.assertEqual(seal_events(self.a,1000),[931,940,942])
        self.a[50][3] = 999
        self.assertEqual(seal_events(self.a,1000),[931,940,942,1020,1020])
        self.assertEqual(inspect_pair(self.days,self.daily,self.market,30,self.a,self.b),('seal',None))

    def test_time_window_and_equality(self):
        reason,row = inspect_pair(self.days,self.daily,self.market,30,self.a,self.b)
        self.assertEqual(reason,'verified')
        self.assertEqual(row['peak'],121)
        self.assertTrue(matches(row))
        self.assertFalse(matches(row,150))
        self.b[120][2]=981
        self.assertFalse(matches(dict(cap=1000,**rally_info(self.b,1000))))
        self.b[120][2]=1040
        self.assertEqual(rally_info(self.b,1000)['peak'],120)
        self.assertFalse(matches(dict(cap=1000,**rally_info(self.b,1000))))

    def test_incomplete_and_conflicting_data(self):
        self.assertEqual(minute_issue(self.a[1:],self.daily[30]),'missing')
        self.a[4][0]=933
        self.assertEqual(minute_issue(self.a,self.daily[30]),'clock')
        self.b[121][2]+=1
        self.assertEqual(minute_issue(self.b,self.daily[31]),'ohlc')

    def test_future_prices_do_not_select(self):
        self.assertEqual(self.candidates(),[(0,30)])
        result=forward(self.days,self.daily,self.market,31)
        self.assertEqual(result['entry'],1030)
        self.assertIsNone(result['results'][0]['net'])
        self.assertEqual(result['results'][1]['net'],-.1)
        self.assertEqual(result['results'][1]['bench'],1)
        self.daily[32,0]=1133
        self.assertIsNone(forward(self.days,self.daily,self.market,31)['entry'])
        self.assertEqual(self.candidates(),[(0,30)])
        self.daily[32,0]=1030
        self.daily[33,:4]=927
        self.assertIsNone(forward(self.days,self.daily,self.market,31)['results'][1]['net'])
        self.daily[33,7]=0
        self.assertIsNone(forward(self.days,self.daily,self.market,31)['results'][2]['net'])
        self.assertEqual(len(forward(self.days,self.daily,self.market,40)['results']),1)

    def test_path_stops_at_first_gap_but_keeps_untradeable_prices(self):
        self.daily[32,0:4]=1133
        self.daily[33,5]=1133
        self.assertIsNone(forward(self.days,self.daily,self.market,31)['entry'])
        self.assertEqual(len(price_path(self.days,self.daily,31)),10)
        for field,value in [(7,0),(6,1),(5,1000),(4,0),(2,0),(1,900)]:
            daily=self.daily.copy()
            daily[34,field]=value
            path=price_path(self.days,daily,31)
            self.assertEqual([bar[0] for bar in path],list(self.days[32:34]))
            self.assertEqual(path[0][4],1133)

    def test_chart_extension_preserves_frozen_study(self):
        original=json.loads((STUDY/'review.json').read_text())
        display=shape_review_data()
        for row in display['rows']:
            self.assertEqual(len(row['candles']),52)
            self.assertEqual(row['candles'][31][0],row['date'])
            self.assertEqual(row['candles'][31][4],row['close'])
            self.assertEqual(row['candles'][32][1],row['entry'])
            row['candles']=row['candles'][:42]
        self.assertEqual(display,original)

    def test_frozen_audit(self):
        data=json.loads((STUDY/'review.json').read_text())
        audit=json.loads((STUDY/'audit.json').read_text())
        self.assertEqual(len(audit),data['stats']['candidate'])
        self.assertEqual(len(set((c,d) for c,d,*_ in audit)),len(audit))
        self.assertEqual(len(data['rows']),data['stats']['finish'])
        self.assertEqual(sum(matches(r) for r in data['rows']),data['stats']['strict'])
        for row in data['rows']:
            bars1,bars2=row['minutes']
            self.assertEqual(row['events'],seal_events(bars1,row['cap']))
            self.assertEqual(len(row['events']),3)
            self.assertEqual(row['legs'],rally_info(bars2,row['cap'])['legs'])
            self.assertGreaterEqual((row['high']-row['close'])*100,row['cap'])
            self.assertGreaterEqual(row['close']*100,103*row['cap'])
            self.assertGreater(row['volume'],1)
            self.assertTrue(-4<=row['gap']<=-2)

    def test_close_positive_three_and_retreat_one_are_inclusive(self):
        self.assertIsNotNone(rally_info(self.b,1000))
        self.b[-1][4]=1029
        self.assertIsNone(rally_info(self.b,1000))
        self.b[-1][4]=1031
        self.assertIsNone(rally_info(self.b,1000))

    def test_entire_plateau_checked_until_rise(self):
        for i in range(121,170):
            self.b[i][1:5]=[970,980,960,970]
        def valid():
            return matches(dict(cap=1000,**rally_info(self.b,1000)))
        self.assertTrue(valid())
        self.b[135][3]=959
        self.assertFalse(valid())  # 上午仍是 2%，但午后起涨前有新低
        self.b[135][3]=960
        for i in range(138,170):
            x=980+(i-138)
            self.b[i][1:5]=[x]*4
        self.assertFalse(valid())  # 缓慢爬升不能截取最后几分钟冒充直拉

    def test_run_drawdown_and_lunch(self):
        for i in range(121,124):
            self.b[i][1:5]=[1000]*4
        self.b[122][1:5]=[990]*4
        self.assertTrue(matches(dict(cap=1000,**rally_info(self.b,1000))))
        self.b[122][1:5]=[989]*4
        self.assertFalse(matches(dict(cap=1000,**rally_info(self.b,1000))))
        self.b[122][1:5]=[990]*4
        self.b[120][1:5]=[1000]*4
        self.assertFalse(matches(dict(cap=1000,**rally_info(self.b,1000))))

    def test_exactly_thirty_trading_minutes(self):
        for i in range(121,150):
            self.b[i][1:5]=[1000]*4
        row = dict(cap=1000,**rally_info(self.b,1000))
        self.assertTrue(matches(row))
        self.assertFalse(matches(row,speed=29))
        self.b[150][1:5]=[1000]*4
        self.assertFalse(matches(dict(cap=1000,**rally_info(self.b,1000))))
