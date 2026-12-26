"""离线回归；没有网络请求、发布、真实发信或生产写入。"""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

from config.stock_universe import is_main_board_code
from front.strategies import DAILY_NAMES, REFERENCE_SOURCES
from scripts.data.import_open_auction import ingest
from scripts.check.paired_rank import compare
from src.analysis.astra import Panel, features, memberships, peers, picks
from src.analysis.front_rank import rerank
from src.analysis.reliability import block_win, reliability, score_grade, wilson
from src.analysis.strategies.base import Strategy, StrategyResult, StrategySignal
from src.analysis.strategies.fifty_two_week_high import FiftyTwoWeekHigh
from src.data.history_fetcher import StockHistory
from src.data.observations import database


class Probe(Strategy):
    lookback_days = 2

    def compute(self,code,history,benchmark_closes=None):
        return StrategyResult(code,float(benchmark_closes[-1]),{},'')


def hist(prices):
    v=np.asarray(prices,dtype=float)
    return StockHistory("600001",v,np.ones_like(v),v+.1,v-.1,v,[str(i) for i in range(len(v))])


class ResearchTests(unittest.TestCase):
    def test_universe(self):
        self.assertTrue(all(map(is_main_board_code,['600001','001001','002555'])))
        self.assertFalse(any(map(is_main_board_code,['300001','688001','920001','830001'])))
        self.assertEqual(len(DAILY_NAMES),11)
        self.assertIn('volume_rally',DAILY_NAMES)
        self.assertEqual(len(REFERENCE_SOURCES),19)
        self.assertFalse(set(DAILY_NAMES).intersection(REFERENCE_SOURCES))

    def test_benchmark_clock(self):
        values=Probe().generate_signals('600001',hist([1,1,1,1]),np.array([3,6,9,50]))
        self.assertEqual([s.score for s in values],[6,9,50])

    def test_high_direction(self):
        model=FiftyTwoWeekHigh()
        near=hist([10.]*300+[9.9])
        far=hist([10.]*300+[8.])
        self.assertGreater(model.compute('600001',near).score,model.compute('600001',far).score)
        self.assertNotIn('300',[v.signal_date for v in model.generate_signals('600001',far)])

    def test_new_stock_requires_listing_clock(self):
        from src.analysis.strategies.ref_khunter.strategies import RefNewStockDrawdown
        model=RefNewStockDrawdown()
        h=hist([10.]*19+[4.])
        model._listing={'600001':'earlier'}
        self.assertEqual(model.generate_signals('600001',h),[])
        model._listing['600001']=h.dates[0]
        self.assertEqual(model.generate_signals('600001',h)[0].signal_index,19)

    def test_membership_visible_and_effective(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'g.csv'
            path.write_text('symbol,start_date,industry_code,update_time\n'
                            '600001,2018,110101,2019\n600001,2020,120101,2022\n'
                            '600001,2017,130101,2023\n600001,2025,140101,2024\n')
            a=memberships(['600001'],['2018','2019','2020','2022','2023','2024','2025'],path)
            self.assertEqual(a[:,0].tolist(),[0,1101,1101,1201,1201,1201,1401])

    def test_peer_excludes_self_and_unknown_group(self):
        groups=np.array([0,0,1,1,1])
        a=peers(groups,np.array([1,1,100,3,5]),np.ones(5,bool),minimum=2)
        self.assertTrue(np.isnan(a[:2]).all())
        self.assertEqual(a[2],4)

    def test_astra_future_invariance(self):
        rng=np.random.default_rng(432)
        prices=10*np.cumprod(1+rng.normal(.001,.02,(168,25)),axis=0)
        x=np.stack([prices*.99,prices*1.02,prices*.98,prices,np.ones_like(prices),
                    np.full_like(prices,3)],axis=-1)
        market=x[:,0,:5].copy()
        p=Panel([],[],market,x,np.full(prices.shape,1101,dtype=int))
        def run():
            return [(i,list(picks(f))) for i,f in features(p,stop=150)]
        a=run()
        self.assertTrue(any(v for _,v in a))
        p.market[150:]*=2
        p.values[150:]*=2
        self.assertEqual(a,run())

    def test_every_signal_enters_next_session(self):
        from src.analysis.factor_report import trajectory
        from src.analysis.strategies.weak_to_strong.backtest import WeakToStrongBacktester
        h=hist([10.,10.,10.3,10.4,11.])
        grid={d:i for i,d in enumerate(h.dates)}
        bars=(grid,h.opens,h.highs,h.lows,h.closes,h.volumes)
        prices={'index':bars,'600001':bars}
        rec=trajectory(prices,h.dates,'600001','1')
        self.assertEqual((rec['start'],rec['price'],rec['1'][0]),('2',10.3,'3'))
        self.assertNotIn('start',trajectory(prices,h.dates,'600001','4'))
        signal=StrategySignal('600001','1',1,2,{})
        with patch('src.analysis.strategies.weak_to_strong.backtest.find_signals',return_value=[signal]):
            self.assertEqual(WeakToStrongBacktester()._entries('600001',h)[0]['buy_idx'],2)
            auction=WeakToStrongBacktester()
            auction.config.volume_mode='auction'
            self.assertEqual(auction._entries('600001',h)[0]['buy_idx'],1)
        h.volumes[2]=0
        self.assertNotIn('start',trajectory(prices,h.dates,'600001','1'))

    def test_weak_no_same_day_close(self):
        h=hist([10.]*32)
        v=dict(open_up_pct=1.6,limit_up_10d=1)
        s=StrategySignal('600001','31',31,68,v)
        for tag in ('P1','P2','P3','P4','P5'):
            before=rerank('weak_to_strong',tag,s,h,np.ones(32))
            h.closes[-1]+=10
            h.volumes[-1]*=2
            after=rerank('weak_to_strong',tag,s,h,np.ones(32))
            self.assertEqual(before,after)

    def test_cut_ties_and_no_backfill(self):
        self.assertEqual(score_grade(12,[12,12,12,12]),1)
        self.assertEqual(score_grade(13,[12,12,12,12]),5)
        self.assertIsNone(score_grade(12,[]))
        rows=[dict(day='a',rank=1,score=20),dict(day='a',rank=2,score=19),
              dict(day='a',rank=3,score=18,**{'5':['c',-1,-2,3,-4]}),
              dict(day='a',rank=4,score=12,**{'5':['c',2,1,3,-4]}),
              dict(day='b',rank=1,score=30,**{'5':['z',20,20,30,-5]})]
        a=reliability(rows,'z',[10,12,15,18],list('abcd'))
        self.assertEqual(a['first']['n'],0)
        self.assertEqual(a['three']['win'],0)
        self.assertEqual(sum(g['n'] for g in a['grades']),2)

    def test_no_small_sample_interval(self):
        self.assertIsNone(wilson(0,0))
        self.assertIsNone(block_win([],list(range(90))))
        self.assertLess(wilson(4,4)[0],55)
        result=compare({'a':[('c',-2)],'b':[('s',10)]},{'a':[('d',1)]})
        self.assertEqual((result['days'],result['delta_win']),(1,100))

    def test_import_units_and_duplicates(self):
        with tempfile.TemporaryDirectory() as folder, database(Path(folder)/'obs.db') as db:
            row=dict(ts_code='600001.SH',trade_date='20250106',vol='500')
            ingest(db,[row,row],'shares')
            ingest(db,[dict(row,vol=5)],'hands')
            self.assertEqual(db.execute('SELECT hands,source FROM auction_open').fetchall(),[(5.,'verified')])
            with self.assertRaises(ValueError):
                ingest(db,[row],'hands')

    def test_only_current_main_in_digest(self):
        from src.notification.daily_digest import build_digest_html
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)/'data'
            root.mkdir()
            items=[]
            for k,d in [('conditional_strength','today'),('ref_ma_volume','today'),('offensive_intraday','old')]:
                (root/k).mkdir()
                items.append(dict(name=k,selection_date=d))
                (root/k/'selection.json').write_text(json.dumps(dict(scan_date=d,stocks=[])))
            (root/'site.json').write_text(json.dumps(dict(data_date='today',strategies=items)))
            data=build_digest_html(folder)
            self.assertIn('conditional_strength',data)
            self.assertNotIn('ref_ma_volume',data)
            self.assertNotIn('offensive_intraday',data)

    def test_front_scores_keep_original_rank_and_cutoff(self):
        from scripts.report.strategy_results import front_grades, rate
        self.assertEqual(rate(dict(wins=51,n=92,win=55.435)),55.43)
        rows = [dict(score=2,rank=i,day='01') for i in range(1,5)]
        rows[1]['5'] = ['06',1.,0.,2.,0.]
        rows[2]['5'] = ['07',2.,0.,2.,0.]
        rows[3]['5'] = ['06',3.,0.,2.,0.]
        results = front_grades(rows,[1,2,2,3],'01','07',['01'])
        self.assertEqual(sum(v[1]['n'] for v in results),1)
        self.assertEqual(results[1][0]['n'],0)
        self.assertEqual(results[1][1]['median'],1)
        self.assertIsNone(results[1][2])
        self.assertEqual(front_grades(rows,[],'01','07',['01']),[])

    def test_auction_publication_uses_quote_clock(self):
        import scripts.daily.run_weak_auction as auction
        h = hist([10.]*36+[11.,10.8])
        h.opens = h.closes.copy()
        h.opens[-1] = 11.
        h.dates = np.busday_offset('2026-12-15',np.arange(1-len(h),1)).astype(str).tolist()
        q = dict(name='模拟',prev_close=10.8,open=11.1,volume=200,time='20261216092503')
        prev = [(d.replace('-',''),100) for d in h.dates[-5:]]
        # 历史接口在报价后返回 09:30 代理量。盘前信号只能使用报价中的 200 手。
        info = {'600001':dict(prev=prev,today=50)}
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)/'data'
            root.mkdir()
            site = root/'site.json'
            site.write_text(json.dumps(dict(strategies=[dict(name='weak_to_strong')])))
            archive = root/'weak_to_strong/history/2026-12-16.json'
            path = root/'observations.db'
            with (
                patch('sys.argv',['auction','--out',temp,'--email']),
                patch('src.notification.daily_digest.send_auction_digest',return_value=True) as mail,
                patch('front.build_site.load_universe',return_value=[dict(code='600001',name='模拟')]),
                patch('front.build_site.load_benchmark',return_value=(h.closes,h.dates)) as benchmark,
                patch('src.data.history_fetcher.local_history',return_value=h),
                patch('src.data.observations.database',side_effect=lambda:database(path)),
                patch('src.data.selection_store.store'),
                patch.object(auction,'_today_bj',return_value='20261216'),
                patch('time.sleep'),  # 盘前执行测试时也不要真的等待重试窗口
                patch.object(auction,'_tencent_quotes',return_value={'600001':q}),
                patch.object(auction,'_auction_ratio_map',return_value=info),
                patch.object(auction,'deploy') as publish
            ):
                self.assertEqual(auction.main(),0)
                mail.assert_called_once()
                self.assertEqual(mail.call_args.args[0]['funnel']['preopen'],1)
                with patch('sys.argv',['auction','--out',temp,'--email','--dry-run']):
                    self.assertEqual(auction.main(),0)
                mail.assert_called_once()
                before = archive.read_bytes()
                self.assertEqual(json.loads(before)['expected_previous_day'],'2026-12-15')
                benchmark.return_value = (h.closes[:-1], h.dates[:-1])
                self.assertEqual(auction.main(),1)
                self.assertEqual(archive.read_bytes(),before)
                benchmark.return_value = (h.closes,h.dates)
                stock = json.loads(before)['stocks'][0]
                self.assertEqual(stock['values']['volume_source'],'盘前快照')
                self.assertEqual(stock['values']['vol_ratio'],2)
                self.assertEqual(stock['kline']['dates'][-1],'2026-12-16')
                self.assertEqual(json.loads(site.read_text())['strategies'][0]['selection_count'],1)
                with database(path) as conn:
                    self.assertEqual(conn.execute('SELECT clock,hands,source FROM auction_open').fetchall(),
                                     [('092503',200.,'snapshot')])
                q['time']='20261215092503'
                self.assertEqual(auction.main(),1)
                self.assertEqual(archive.read_bytes(),before)
                mail.assert_called_once()
                q['time']='20261216093100'
                self.assertEqual(auction.main(),0)
                self.assertEqual(json.loads(archive.read_bytes())['count'],0)
                self.assertEqual(mail.call_count,2)
                self.assertEqual(mail.call_args.args[0]['count'],0)
                self.assertEqual(mail.call_args.args[0]['funnel']['proxy'],1)
                self.assertEqual(next((root/'weak_to_strong/archive').glob('*.json')).read_bytes(),before)
                publish.assert_not_called()

    def test_daily_argv_and_deploy_block(self):
        import scripts.daily.run_daily_update as daily
        with patch('sys.argv',['daily','--skip-history','--skip-snapshot','--skip-market','--deploy']), \
             patch.object(daily,'run',return_value=False) as call, patch.object(daily,'deploy') as publish:
            self.assertEqual(daily.main(),1)
            cmd=call.call_args.args[1]
            self.assertEqual(cmd[cmd.index('--strategies')+1],'daily')
            self.assertIn('--offline',cmd)
            self.assertNotIn('--exclude',cmd)
            publish.assert_not_called()


if __name__=='__main__':
    unittest.main()
