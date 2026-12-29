import gzip
import json
import sqlite3
import tempfile
import zlib
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import unittest

from front import desk,replay,study
from front.minute_charts import pulse_path,rebound_path


class ReviewTest(unittest.TestCase):
    def test_auction_replay_only_alongside_same_day_close(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)/'weak_to_strong'
            day='2026-12-28'
            daily=dict(strategy=root.name,scan_date=day,source='daily',version='R2a',stocks=[])
            desk.archive(root,daily,day)
            path=root/'auction_replay'/(day+'.json')
            path.parent.mkdir()
            proxy=dict(daily,source='replay',version='首笔代理')
            def kinds():
                return [kind for _,kind,_ in replay.frames(root,day)]
            path.write_text(json.dumps(dict(proxy,scan_date='2026-12-25')))
            self.assertEqual(kinds(),['history'])
            path.write_text(json.dumps(proxy))
            self.assertEqual(kinds(),['history','auction_replay'])
            desk.archive(root,dict(daily,source='auction_live'),day)
            self.assertEqual(kinds(),['history'])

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


    def test_study_quotes_per_stock(self):
        with tempfile.TemporaryDirectory() as temp:
            cache=Path(temp)
            root=cache/'studies'
            out=cache/'front'
            series=[['2026-12-15'],[10],[12],[9],[11],[500]]
            for run in ('frozen','reuse'):
                (root/run/'strategy').mkdir(parents=True)
                (root/run/'names.json').write_text('{}')
                (root/run/'strategy/summary.json').write_text('{"digest":"test","versions":[]}')
                with sqlite3.connect(root/(run+'.sqlite3')) as db:
                    db.execute('CREATE TABLE prices(code TEXT,body BLOB)')
                    db.execute('CREATE TABLE meta(key TEXT,body TEXT)')
                    db.execute('INSERT INTO meta VALUES(?,?)',('digest',json.dumps('test')))
                    for code in ('index','600001','000001'):
                        db.execute('INSERT INTO prices VALUES(?,?)',(code,zlib.compress(json.dumps(series).encode())))
                db.close()
            with patch.object(study,'CACHE',cache):
                study.export('frozen',out)
                path=out/'data/studies/frozen/quotes/600001.bin'
                self.assertEqual(json.loads(gzip.decompress(path.read_bytes())),series)
                study.export('reuse',out,'frozen')
                path.unlink()
                with self.assertRaisesRegex(ValueError,'分片缺失'):
                    study.export('reuse',out,'frozen')
