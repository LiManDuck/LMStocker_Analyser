from dataclasses import replace
import json
import sqlite3
import zlib
import unittest

from scripts.check.audit_pulse_waves import audit
from src.analysis.strategies.offensive_intraday.wave import candidates, evaluate, WaveRules
from src.analysis.strategies.offensive_intraday.short import CONFIGS,score


def sample():
    times=[f'{t//60:02d}{t%60:02d}' for t in [*range(571,691),*range(781,901)]]
    return dict(times=times,close=[6.71]*240,high=[6.71]*240,low=[6.71]*240,volume=[15835]*240)


def insert(day,stamp,rows):
    i=day['times'].index(stamp)
    for k,field in enumerate(('close','high','low','volume')):
        day[field][i:i+len(rows)]=[row[k] for row in rows]
    for field in ('close','high','low'):
        day[field][i+len(rows):]=[rows[-1][0]]*(240-i-len(rows))


class WaveTests(unittest.TestCase):
    def test_xujiahui_20261214(self):
        bar=sample()
        insert(bar,'1057',[(7.04,7.16,6.7,2225817),(7.16,7.35,7.02,1773000),
             (7.20,7.26,7.06,1058800),(7.16,7.2,7.07,748300),(7.09,7.15,7.09,666100),
             (7.06,7.09,7.03,385300),(7.01,7.08,7.,255000),(6.99,7.03,6.99,206600)])
        insert(bar,'1327',[(6.98,7,6.98,42800),(7.06,7.1,6.98,307000),(7.04,7.09,7.01,162400),
             (7.09,7.11,7.04,284900),(7.03,7.11,7.03,179900),(7.04,7.05,7.02,62200),
             (7,7.04,7,101200),(6.98,7.01,6.98,13500),(6.98,6.99,6.98,19900)])
        result=evaluate(candidates(bar))
        self.assertEqual(result['cnt'],1)
        x,y=result['waves']
        self.assertEqual((x['start'],x['end'],x['check']),('1056','1059','1104'))
        self.assertEqual(x['amount'],5057617)
        self.assertAlmostEqual(x['after'],.5625)
        self.assertEqual((y['end'],y['check'],y['after']),('1330','1335',1))
        self.assertEqual(len(y['rejected']),3)
        self.assertEqual(result['pairs'],[])

    def test_volume_before_window_and_up_only(self):
        b=sample()
        insert(b,'1001',[(6.91,6.91,6.71,12000),(6.93,6.93,6.91,12000),(6.92,6.93,6.91,160000)])
        raw=candidates(b)
        w=next(t for t in raw if t['end']=='1003')
        self.assertEqual(w['pre'],15835.)
        self.assertAlmostEqual(w['up'],24/184)
        self.assertIn('上涨分钟量占比低',evaluate([w])['waves'][0]['rejected'])
        self.assertIn('整段量能不足',evaluate([{**w,'ratio':1.7}])['waves'][0]['rejected'])

    def test_early_spike_not_counted_twice(self):
        bar=sample()
        insert(bar,'1001',[(6.85,6.85,6.71,70000),(6.93,6.93,6.85,80000),(7.,7.,6.93,90000)])
        hits=evaluate(candidates(bar))
        self.assertEqual(hits['cnt'],1)
        self.assertEqual(hits['last_clock'],'1003')
        self.assertEqual(hits['waves'][0]['inner'],0)
        self.assertEqual(hits['waves'][0]['after'],0)
        # 确认完成后的走势不能回写波次有效性。
        bar['low'][bar['times'].index('1009')]=6.4
        self.assertEqual(hits,evaluate(candidates(bar)))

    def test_retrace_and_missing_confirmation(self):
        bar=sample()
        insert(bar,'1010',[(6.8,6.8,6.7,70000),(6.9,6.9,6.8,80000),(7.,7.,6.9,90000)])
        bar['low'][bar['times'].index('1016')]=6.72
        raw=candidates(bar)
        self.assertEqual(evaluate(raw)['cnt'],0)
        self.assertEqual(evaluate(raw,replace(WaveRules(),after_max=None))['cnt'],1)
        i=bar['times'].index('1015')
        for seq in bar.values():
            seq.pop(i)
        self.assertFalse(candidates(bar))
        for clock in ('1129','1459'):
            b=sample()
            insert(b,clock,[(6.8,6.8,6.71,70000),(7.,7.,6.8,90000)])
            self.assertFalse(candidates(b))

    def test_audit_counts_one_failure_once_and_excludes_index(self):
        b=sample()
        insert(b,'1001',[(6.85,6.85,6.71,70000),(6.93,6.93,6.85,80000),(7.,7.,6.93,90000)])
        b['low'][b['times'].index('1008')]=6.72
        with sqlite3.connect(':memory:') as db:
            db.execute('CREATE TABLE bars(code,day,body)')
            for code in ('002561','300001','sh000300'):
                db.execute('INSERT INTO bars VALUES(?,?,?)',(code,'2026-12-14',zlib.compress(json.dumps(b).encode())))
            s=audit(db,'2026-12-14','2026-12-18')['2026-12-14']
        self.assertEqual(s['有效股日'],1)
        self.assertEqual(s['候选'],1)
        self.assertEqual(s['仅确认期回吐过多'],1)
        self.assertEqual(s['通过'],0)

    def test_two_separate_waves_required(self):
        b=sample()
        for t,p in [('1010',6.71),('1030',7.01)]:
            insert(b,t,[(p+.1,p+.1,p,50000),(p+.2,p+.2,p+.1,50000),(p+.3,p+.3,p+.2,60000)])
        data=evaluate(candidates(b))
        self.assertEqual(len(data['pairs']),1)
        v=dict(prev_cnt=0,last_cnt=2,turnover=3,float_cap=70,last_force=data['force'],pairs=data['pairs'])
        self.assertIsNotNone(score(v,CONFIGS['W1']))
        self.assertIsNone(score(dict(v,pairs=[]),CONFIGS['W1']))

