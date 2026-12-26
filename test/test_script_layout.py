"""检查脚本搬迁后各入口和子进程。测试不采集、不发送、不发布。"""
import contextlib
import io
from importlib.util import find_spec
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from scripts import ROOT
from scripts.__main__ import main as list_commands
from scripts.daily import publish_site, run_daily_update as daily
from scripts.daily import run_weak_auction as auction
from scripts.daily.publish_site import FRONT_DIR


class ScriptLayoutTest(unittest.TestCase):
    def test_locations(self):
        from scripts.data.prepare_history import CACHE
        from scripts.report.grid_reports import OUT
        from scripts.study.run_factor_study import STUDIES

        self.assertEqual(ROOT, Path(__file__).resolve().parents[1])
        self.assertEqual(Path(FRONT_DIR), ROOT.parent / 'LMStocker_front')
        self.assertEqual(CACHE, ROOT / 'cache')
        self.assertEqual(STUDIES, ROOT / 'cache/studies')
        self.assertEqual(OUT, ROOT / 'docs/strategies/core')

    def test_command_index(self):
        output = io.StringIO()
        with patch('sys.argv', ['scripts']), contextlib.redirect_stdout(output):
            list_commands()
        names = [line.split()[-1] for line in output.getvalue().splitlines()
                 if line.startswith('  python -m ')]
        self.assertEqual(len(names), len(set(names)))
        self.assertIn('scripts.daily.run_daily_update', names)
        self.assertIn('scripts.daily.run_weak_auction', names)
        self.assertIn('scripts.study.run_strategy_grid', names)
        self.assertNotIn('scripts.daily.publish_site', names)
        self.assertFalse(any(k.startswith('scripts.archive.') for k in names))
        for name in names:
            self.assertIsNotNone(find_spec(name), name)

    def test_shell_from_different_directory(self):
        result = subprocess.run(['bash', ROOT / 'scripts/daily/daily.sh', '--help'],
                                cwd=ROOT.parent, env={'PYTHON':sys.executable, 'PATH':'/bin:/usr/bin'},
                                capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('--skip-market', result.stdout)

    def test_launch_agent_entrypoints(self):
        for task, flags in [('run_daily_update', ['--deploy', '--email']),
                            ('run_weak_auction', ['--deploy', '--email'])]:
            with self.subTest(task=task):
                self.assertFalse((ROOT / (task + '.py')).exists())
                for package in ('script', 'scripts'):
                    module = package + '.daily.' + task
                    self.assertEqual(Path(find_spec(module).origin).resolve(),
                                     ROOT / 'scripts/daily' / (task + '.py'))
                    help_text = subprocess.check_output(
                        [sys.executable, '-m', module, '--help'], cwd=ROOT, text=True, timeout=15)
                    for flag in flags:
                        self.assertIn(flag, help_text)

    def test_deploy_prepares_wrangler_command_without_publishing(self):
        # 执行两个任务共用的路径解析，只在外部命令边界替换 npx。
        with patch.object(publish_site.shutil, 'which', return_value='/node/bin/npx'), \
                patch.object(publish_site.subprocess, 'run') as run:
            run.return_value = subprocess.CompletedProcess([], 0, stdout='dry')
            self.assertTrue(publish_site.deploy(FRONT_DIR, daily.log))
            run.assert_called_once()
            self.assertEqual(run.call_args.args[0], [
                '/node/bin/npx', '--prefer-offline', publish_site.WRANGLER_PACKAGE, 'deploy'])
            options = run.call_args.kwargs
            self.assertEqual(options['cwd'], FRONT_DIR)
            self.assertTrue(options['env']['PATH'].startswith('/node/bin:'))
            self.assertGreater(options['timeout'], 0)

    def test_scheduled_daily_publishes_and_mails_once(self):
        with patch('sys.argv', ['daily', '--deploy', '--email']), \
                patch.object(daily, 'run', return_value=True) as run, \
                patch.object(daily, 'deploy', return_value=True) as deploy, \
                patch.object(daily, '_send_email', return_value=True) as mail:
            self.assertEqual(daily.main(), 0)
            self.assertIn('--require-today', run.call_args.args[1])
            deploy.assert_called_once_with(FRONT_DIR, daily.log)
            mail.assert_called_once_with(False)

    def test_stalled_sync_returns_failure(self):
        with self.assertLogs(daily.log, level='INFO') as messages:
            ok = daily.run('测试同步', [sys.executable, '-c', 'import time; time.sleep(5)'],
                           timeout=0.1)
        self.assertFalse(ok)
        self.assertIn('超时', messages.output[-1])

    def test_auction_previous_day(self):
        with patch.object(auction, '_http_get') as fetch:
            self.assertEqual(auction.expected_previous_day('2026-12-21', '2026-12-18'), '2026-12-18')
            fetch.assert_not_called()
            # 本地两份日线都滞后一天，实际上一交易日必须由外部行情确定。
            sessions = [{'date':'20261218', 'data':['0930 3990']},
                        {'date':'20261216', 'data':['1500 3990']},
                        {'date':'20261217', 'data':['1500 3990']}]
            fetch.return_value.json.return_value = {'data':{'sh000300':{'data':sessions}}}
            self.assertEqual(auction.expected_previous_day('2026-12-18', '2026-12-16'), '2026-12-17')
            sessions[:] = [{'date':'20260930', 'data':['1500 3990']}]
            self.assertEqual(auction.expected_previous_day('2026-10-08', '2026-09-30'), '2026-09-30')
            sessions[0]['data'] = ['1130 3990']
            self.assertIsNone(auction.expected_previous_day('2026-10-08', '2026-09-30'))
            fetch.return_value = None
            self.assertIsNone(auction.expected_previous_day('2026-12-18', '2026-12-16'))

    def test_daily_subprocesses(self):
        with patch('sys.argv', ['daily']), patch.object(daily, 'run', return_value=True) as run, \
                patch.object(daily, 'deploy') as deploy, patch.object(daily, '_send_email') as mail:
            self.assertEqual(daily.main(), 0)
        commands = [c.args[1] for c in run.call_args_list]
        self.assertEqual([cmd[2] for cmd in commands], [
            'scripts.data.sync_stock_data', 'scripts.data.sync_market_data', 'scripts.data.sync_rotation',
            'scripts.data.sync_close_history', 'scripts.data.sync_observations',
            'scripts.data.sync_observations', 'scripts.data.sync_concept_history', 'front.build_site'])
        self.assertEqual([cmd[3] for cmd in commands if cmd[2].endswith('sync_observations')],
                         ['bars', 'boards'])
        for call in run.call_args_list:
            cmd = call.args[1]
            self.assertEqual(cmd[:2], [sys.executable, '-m'])
            self.assertIsNotNone(find_spec(cmd[2]))
            self.assertGreater(call.kwargs['timeout'], 0)
        deploy.assert_not_called()
        mail.assert_not_called()
