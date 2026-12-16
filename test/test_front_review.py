import tempfile
from pathlib import Path
from types import SimpleNamespace
import unittest

from front import desk,replay
from front.minute_charts import pulse_path,rebound_path


class ReviewTest(unittest.TestCase):
    def test_replay_and_latest(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            calendar=['2026-12-'+str(i) for i in [10,11,14,15,16]]
            first,last=calendar[0],calendar[-1]
            item=dict(code='600001',name='测试',rank=1,score=8)
            old=dict(scan_date=first,source='daily',version='V1',stocks=[item])
            desk.archive(root,old,first)
            replay.save(root,{first:dict(old,source='replay',version='V2')})
            hist=SimpleNamespace(dates=calendar,closes=[10,11,12,13,9],volumes=[1]*5)
            ctx=SimpleNamespace(history_map={item['code']:hist})
            desk.follow(root,ctx,calendar,30,last)
            data=desk.read(root/'tracking.json')
            self.assertEqual([f['primary'] for f in data['frames']],[True,False])
            self.assertEqual([r['version'] for r in data['rows']],['V2','V1'])
            row=data['rows'][0]
            self.assertEqual((row['1'],row['3'],row['latest']),(10.,30.,-10.))
            self.assertNotIn('5',row)
            hist.volumes[2]=0
            morning=dict(old,source='auction_live',scan_date=last,version='竞价')
            desk.archive(root,morning,last)
            for _ in range(2):
                self.assertEqual(desk.track_auction(root,morning),[last,first])
            self.assertEqual(len(desk.read(root/'tracking.json')['rows']),3)
            desk.archive(root,dict(old,scan_date=last),last)
            desk.follow(root,ctx,calendar,30,last)
            data=desk.read(root/'tracking.json')
            self.assertEqual([r['kind'] for r in data['rows']],['history','daily','replay','history'])
            self.assertNotIn('3',data['rows'][2])
            self.assertNotIn('latest',data['rows'][0])

    def test_marks_and_alignment(self):
        times=[f'10{i:02}' for i in range(30)]
        prices=[10.]*26+[10.3]*4
        stock=dict(times=times,close=prices,high=prices,low=prices,volume=[1]*26+[10,1,1,1])
        path=pulse_path(stock)
        self.assertIn('1026',path['times'])
        self.assertEqual(path['marks']['strict'][0][:2],['1026',3.0])
        index=dict(times=times,close=[100]*30)
        window=rebound_path(stock,index,dict(fall_start='1020',finish='1028'))
        self.assertEqual(window['pct'][window['times'].index('1026')],3.)
        self.assertEqual(max(window['index']),0.)

