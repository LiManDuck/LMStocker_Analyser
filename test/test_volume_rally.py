"""日内急拉采用分钟收盘价，合成样本不依赖本机行情。"""
from types import SimpleNamespace
import unittest

from scripts.study.run_strategy_grid import variations
from src.analysis.strategies.volume_rally import TIMES, RallyConfig, detect, series, session, signals


def sample(gain=3, ratio=2):
    times=[t for t in TIMES if t not in ('0930','1458','1459')]
    n=len(times)
    # 第 20 分钟仍在均价下方，下一分钟跳升，其后收盘持续在均价之上。
    close=[10.01]*19+[10.]+[10+gain/10]*(n-20)
    vol=[100]*n
    vol[20]=ratio*100
    return dict(times=times,close=close,volume=vol,amount=[a*b for a,b in zip(close,vol)])


class RallyTests(unittest.TestCase):
    def test_inclusive_threshold_and_volume(self):
        score,v=detect(sample())
        self.assertEqual((v['base_time'],v['attack'],v['finish']),('0950','0951','0951'))
        self.assertEqual(v['ratio'],2)
        self.assertEqual(v['gain'],3)
        self.assertGreater(detect(sample(4,3))[0],score)
        self.assertLessEqual(score,100)
        self.assertIsNone(detect(sample(2.99)))
        self.assertIsNone(detect(sample(4,1.99)))
        self.assertIsNone(detect(sample(),RallyConfig(volume_ratio=3)))

    def test_yellow_line_and_after_attack(self):
        for at in (28,-1):
            x=sample()
            x['close'][at]=10.
            x['amount'][at]=10.*x['volume'][at]
            self.assertIsNone(detect(x))
        x=sample()
        x['amount'][20]=9.99*x['volume'][20]
        self.assertIsNone(detect(x))
        x=sample()
        # 首根收盘虽高，但随后一分钟大量低位成交，累计均价较前峰回撤超过 1%。
        x['volume'][21]=50000
        x['amount'][21]=9.8*50000
        self.assertIsNone(detect(x))
        self.assertIsNotNone(detect(x,RallyConfig(yellow_draw_pct=3)))

    def test_missing_bar_and_lunch(self):
        for at in (8,25,-1):
            x=sample()
            for values in x.values():
                values.pop(at)
            self.assertIsNone(detect(x))
        x=sample()
        i=x['times'].index('1301')
        x['close']=[10.]*i+[10.5]*(len(x['times'])-i)
        x['volume'][i]=1000
        x['amount']=[a*b for a,b in zip(x['close'],x['volume'])]
        self.assertIsNone(detect(x))
        x=sample()
        x['amount'][20]=0.
        self.assertIsNone(session(x))

    def test_coverage_volume_units_and_version(self):
        x=sample()
        h=SimpleNamespace(dates=['2026-01-01'],volumes=[sum(x['volume'])/100])
        data={'2026-01-01':x}
        self.assertEqual(series('600001',h,data,h.dates),data)
        x['volume']=[v/100 for v in x['volume']]
        self.assertEqual(series('600001',h,data,h.dates),data)
        h.volumes[0]*=2
        self.assertFalse(series('600001',h,data,h.dates))
        self.assertEqual(signals('300001',h,data,RallyConfig()),[])
        self.assertEqual([v.config('volume_rally').volume_ratio for v in variations('volume_rally')],[2,2.5,3])


class RallyDisplayTests(unittest.TestCase):
    def test_close_limit_uses_signal_day_and_retains_old_days(self):
        from front.desk import rally_seals
        from unittest.mock import patch
        # 10.05 * 1.1 四舍五入至 11.06。首日只触板，次日封板。
        h = SimpleNamespace(dates=['a','b','c'],closes=[10.05,10.05,11.06],
                            highs=[10.05,11.06,11.06],lows=[10.05,10.,10.05],
                            opens=[10.05,10.1,10.05])
        rows=[dict(day=d,code='600001') for d in ('old','a','b','c','c')]
        old={'old':['600001'],'a':['600001'],'b':['600001']}
        with patch('src.analysis.tiger._snapshot',return_value=None):
            self.assertEqual(rally_seals(rows,{'600001':h},old),
                             {'old':['600001'],'a':['600001'],'c':['600001']})
