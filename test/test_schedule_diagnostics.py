"""收盘运行时间及概念日线有效性。只用本地合成数据。"""
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import pandas as pd

from scripts.daily import run_daily_update, timing
from scripts.data import sync_rotation


class ScheduleDiagnosticsTest(TestCase):
    def test_elapsed_distinguishes_clock_gap(self):
        with patch.object(timing, 'time') as clock:
            clock.time.side_effect = [100, 1824, 1830]
            clock.monotonic.side_effect = [10, 24, 30]
            start = timing.start_timer()
            result = timing.elapsed(start)
            self.assertIn('1724s', result)
            self.assertIn('14s', result)
            self.assertIn('+1710s', result)
            self.assertEqual(timing.elapsed((24, 1824)), '6s')

    def test_stale_then_fresh(self):
        pair = ('示例', '123456')
        with TemporaryDirectory() as tmp, patch.object(sync_rotation, 'ROOT', Path(tmp)), \
                patch('akshare.stock_board_concept_index_ths') as source, patch('scripts.data.sync_rotation.time.sleep'):
            source.return_value = pd.DataFrame({'日期':['2026-12-23'],'收盘价':[10]})
            self.assertEqual(sync_rotation.fetch(pair, '2026-12-24'), 'stale')
            source.return_value = pd.DataFrame({'日期':['2026-12-24'],'收盘价':[11]})
            self.assertEqual(sync_rotation.fetch(pair, '2026-12-24'), 'ok')
            self.assertEqual(sync_rotation.fetch(pair, '2026-12-24'), 'cached')
            self.assertEqual(source.call_count, 2)

    def test_daily_threshold_counts_only_target_day(self):
        frame = pd.DataFrame({'name':list('ABCDE'),'code':list('12345')})
        with patch('sys.argv', ['sync_rotation','--workers','1','--require-today']), \
                patch('akshare.stock_board_concept_name_ths',return_value=frame), \
                patch.object(sync_rotation,'fetch') as fetch, redirect_stdout(StringIO()):
            fetch.side_effect = ['ok','cached','ok','stale','ValueError']
            self.assertEqual(sync_rotation.main(), 1)
            fetch.side_effect = ['ok','cached','ok','ok','stale']
            self.assertEqual(sync_rotation.main(), 0)

    def test_rotation_warning_does_not_block_build(self):
        def run(desc, cmd, timeout):
            return cmd[2] != 'scripts.data.sync_rotation'
        with patch('sys.argv',['daily']), patch.object(run_daily_update,'run',side_effect=run) as commands, \
                self.assertLogs(run_daily_update.log, level='WARNING') as warnings:
            self.assertEqual(run_daily_update.main(),0)
            self.assertIn('--require-today',commands.call_args_list[2].args[1])
            self.assertIn('未完整更新', warnings.output[0])
            self.assertEqual(commands.call_args.args[1][2],'front.build_site')
