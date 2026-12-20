"""Tiger 研究接入。全量保留、冻结价格、两分支原始信号均可验证。"""
from copy import deepcopy
import gzip
import json
from pathlib import Path
import tempfile
import unittest

from front.study import pack
from front.tiger import publish, validate
from src.analysis.tiger import JIUYANG, EMEI, VERSIONS
from src.analysis.tiger_study import rank_rows, totals
from src.analysis.research_signals import active_versions
from src.analysis.factor_report import write_json


class TigerExportTest(unittest.TestCase):
    def setUp(self):
        self.rows = [
            dict(key=key, version=VERSIONS[key], day='2026-07-01', code=f'600{i:03}',
                 values=dict(a_date='2026-06-01'), score=100-i, start='2026-07-02',
                 mature=True, win=i==0, sellable_win=i==0, status='命中' if i==0 else '未命中')
            for key,n in ((JIUYANG, 1),(EMEI, 12)) for i in range(n)
        ]
        rank_rows(self.rows)
        stats=totals(self.rows)
        self.summary=dict(run='tiger-test', start='2026-01-01', end='2026-12-18',
                          versions=VERSIONS, totals=stats, years={'2026':stats})

    def test_two_versions_and_all_ranks(self):
        self.assertEqual({k:v.tag for k,v in active_versions(VERSIONS).items()},VERSIONS)
        with tempfile.TemporaryDirectory() as tmp:
            cache=Path(tmp)
            dest=cache/'site'
            source=cache/'studies/tiger-test'
            write_json(source/'rows.json',self.rows)
            write_json(source/'summary.json',self.summary)
            for row in self.rows:
                pack(source/'quotes'/(row['code']+'.bin'),[[row['day']]])
            meta=publish(dest,'tiger-test',cache)
            self.assertEqual(meta['totals']['all']['signals'],12)
            self.assertEqual(meta['totals']['all']['wins'],1)
            saved=dest/'studies/tiger-test/rows.bin'
            self.assertEqual(json.loads(gzip.decompress(saved.read_bytes())),self.rows)
            # 收盘构建不依赖当初生成冻结快照的工作目录。
            self.assertEqual(publish(dest,'tiger-test',cache/'absent'),meta)

    def test_reject_mismatched_rows(self):
        for field,value in [('start','2026-07-01'),('version','v4'),('code','300001')]:
            rows=deepcopy(self.rows)
            rows[0][field]=value
            with self.assertRaises(ValueError):
                validate(self.summary,rows)
        with self.assertRaises(ValueError):
            validate(self.summary,self.rows[:-1])
        with self.assertRaises(ValueError):
            validate(self.summary,self.rows+self.rows[:1])

