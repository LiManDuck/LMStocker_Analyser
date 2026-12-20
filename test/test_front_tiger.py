"""Tiger 研究接入。全量保留、冻结价格、两分支原始信号均可验证。"""
from copy import deepcopy
import gzip
import json
from pathlib import Path
import tempfile
import unittest

from front.study import pack
from front.tiger import publish, validate, validate_experiment, validate_windows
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


    def test_comparison_and_sweep_integrity(self):
        summary = dict(self.summary, universe=30, stocks=26)
        sweeps = {tag:[dict(factor="anchor.record_gt", points=[
            dict(is_base=True, years={"2026":summary["totals"][key]}, **summary["totals"][key])
        ])] for key,tag in VERSIONS.items()}
        validate_experiment(summary, summary, sweeps)
        with self.assertRaises(ValueError):
            validate_experiment(summary, dict(summary, stocks=25), sweeps)
        sweeps[VERSIONS[JIUYANG]][0]["points"][0]["wins"] += 1
        with self.assertRaises(ValueError):
            validate_experiment(summary, summary, sweeps)

    def test_anchor_history_in_price_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"600001.bin"
            pack(path, [list(range(160))])
            validate_windows(path, [(60, 151)])
            with self.assertRaises(ValueError):
                validate_windows(path, [(59, 150)])
            with self.assertRaises(ValueError):
                validate_windows(path, [(61, 160)])

    def test_active_parameters_isolated(self):
        current = active_versions(VERSIONS)
        first = current[JIUYANG].config(JIUYANG)
        self.assertEqual(first['box']['intraday_lt_pct'],7.)
        first['box']['intraday_lt_pct'] = None
        self.assertEqual(current[JIUYANG].config(JIUYANG)['box']['intraday_lt_pct'],7.)

    def test_sixty_day_publication_excludes_pending_and_forged_buckets(self):
        from src.analysis.tiger_study import BUCKET_LABELS
        rows = deepcopy(self.rows)
        for r in rows:
            r.update(bars=60, end="2026-09-25", last="2026-09-25", price=10.,
                     peak=20. if r["win"] else 15., sellable_peak=20. if r["win"] else 15.,
                     sellable_peak_day="2026-09-15")
            r["values"]["a_close"] = 10.
            for prefix in ("", "a_", "sellable_", "a_sellable_"):
                r[prefix + "multiple"] = 2. if r["win"] else 1.5
                r[prefix + "bucket"] = 4 if r["win"] else 3
                r[prefix + "win"] = r["win"]
        summary = dict(self.summary, horizon=60, bucket_labels=BUCKET_LABELS,
                       totals=totals(rows), years={"2026":totals(rows)})
        validate(summary, rows)
        for field, value in (("bars", 59), ("bucket", 5), ("a_bucket", 0), ("sellable_bucket", 1)):
            corrupted = deepcopy(rows)
            corrupted[0][field] = value
            with self.assertRaises(ValueError):
                validate(summary, corrupted)
        summary["totals"]["all"]["buckets"][0] += 1
        with self.assertRaises(ValueError):
            validate(summary, rows)
