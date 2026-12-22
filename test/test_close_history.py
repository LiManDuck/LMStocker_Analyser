"""收盘断点续采和日更重试。所有测试都隔离行情、发布及发信。"""
from contextlib import redirect_stdout
import io
import json
import tempfile
from datetime import date, timedelta
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from scripts.daily import run_daily_update as daily
from scripts.data import sync_close_history as close
from src.data.history_fetcher import DeepHistoryFetcher


class CloseHistoryTest(unittest.IsolatedAsyncioTestCase):
    day = '2026-12-22'
    old = '2026-12-21'

    def setUp(self):
        self.fetcher = SimpleNamespace(blocked=False, responses={}, fetch_benchmark=AsyncMock(),
                                       fetch_many=AsyncMock(return_value={}))
        self.enterContext(patch.object(close, 'DeepHistoryFetcher', return_value=self.fetcher))
        self.enterContext(redirect_stdout(io.StringIO()))

    async def test_missing_benchmark_stops_stock_requests(self):
        with patch.object(close, 'last_day', return_value=self.old):
            self.assertFalse(await close.sync(['600001'], self.day))
        self.fetcher.fetch_benchmark.assert_awaited_once_with('sh000300')
        self.fetcher.fetch_many.assert_not_awaited()

    async def test_retry_skips_current_and_verifies_disk(self):
        codes = ['600001', '000002', '000003', '000004', '000005']
        days = {'sh000300':self.day, 'sh600001':self.day, 'sz000002':self.day, 'sz000003':self.day}
        def last(symbol):
            return days.get(symbol, self.old)
        # 接口有返回，实际未落盘仍旧缺两只，覆盖不足。
        self.fetcher.fetch_many.return_value = {c:SimpleNamespace(dates=[self.day]) for c in codes}
        with patch.object(close, 'last_day', side_effect=last):
            self.assertFalse(await close.sync(codes, self.day, only_missing=True))
            self.fetcher.fetch_many.assert_awaited_once_with(['000004','000005'])
            days['sz000004'] = self.day
            self.assertTrue(await close.sync(codes, self.day, only_missing=True))
            self.fetcher.fetch_many.assert_awaited_with(['000005'])
        self.fetcher.fetch_benchmark.assert_not_awaited()

    async def test_initial_force_and_empty_batch_stop(self):
        codes = [str(600000+i) for i in range(210)]
        with patch.object(close, 'last_day', side_effect=lambda symbol: self.day if symbol == 'sh000300' else self.old):
            self.assertFalse(await close.sync(codes, self.day))
        self.fetcher.fetch_many.assert_awaited_once_with(codes[:200])

    async def test_501_blocks_new_requests_in_this_round(self):
        fetcher = DeepHistoryFetcher(force=True, stop_on_limit=True)
        session = MagicMock()
        session.get.return_value.__aenter__.return_value.status = 501
        self.assertIsNone(await fetcher._fetch_text(session, 'test'))
        self.assertIsNone(await fetcher._fetch_text(session, 'test2'))
        self.assertTrue(fetcher.blocked)
        self.assertEqual(fetcher.responses[501], 1)
        self.assertEqual(session.get.call_count, 1)


class DailyCacheTest(unittest.IsolatedAsyncioTestCase):
    async def test_real_cache_only_retries_unfinished_symbols(self):
        # 保留真实的行情解析、基准和主板缓存。只替换远端文本响应。
        day = '2025-11-28'
        calls = []
        async def response(fetcher, session, url):
            symbol = url.split('param=')[1].split(',')[0]
            calls.append(symbol)
            end = date.fromisoformat(day)
            if symbol == 'sz000002' and calls.count(symbol) == 1:
                end -= timedelta(days=1)
            bars = [[str(end-timedelta(days=i)), 10, 11, 12, 9, 100] for i in reversed(range(61))]
            return 'kline_dayqfq=' + json.dumps({'data': {symbol:{'qfqday':bars}}})

        with tempfile.TemporaryDirectory() as tmp, patch('src.data.history_fetcher.CACHE_DIR',tmp), \
                patch.object(DeepHistoryFetcher, '_fetch_text',response), redirect_stdout(io.StringIO()):
            codes = ['600001','000002']
            self.assertFalse(await close.sync(codes, day))
            self.assertEqual(close.last_day('sz000002'),'2025-11-27')
            calls_before = len(calls)
            self.assertTrue(await close.sync(codes, day, only_missing=True))
            self.assertEqual(calls[calls_before:], ['sz000002'])
            self.assertEqual(close.last_day('sz000002'), day)


class DailyRecoveryTest(unittest.TestCase):
    def test_no_duplicate_build_publish_or_email_on_retry(self):
        for recovered in (True, False):
            def fake_run(desc, cmd, timeout):
                return cmd[2] != 'scripts.data.sync_close_history' or (recovered and '--only-missing' in cmd)
            with self.subTest(recovered=recovered), patch('sys.argv',['daily','--deploy','--email']), \
                    patch.object(daily, 'run', side_effect=fake_run) as run, \
                    patch.object(daily.time, 'sleep') as sleep, \
                    patch.object(daily,'deploy',return_value=True) as publish, \
                    patch.object(daily,'_send_email',return_value=True) as send, \
                    self.assertLogs(daily.log,level='INFO'):
                self.assertEqual(daily.main(), 0 if recovered else 1)
                commands = [call.args[1] for call in run.call_args_list]
                modules = [c[2] for c in commands]
                first = modules.index('scripts.data.sync_close_history')
                self.assertNotIn('--only-missing',commands[first])
                self.assertEqual([c[3] for c in commands[first+1:first+3]], ['bars','boards'])
                self.assertIn('--only-missing',commands[first+3])
                sleep.assert_called_once()
                self.assertEqual(modules.count('scripts.data.sync_close_history'),2)
                self.assertEqual(modules.count('front.build_site'),int(recovered))
                self.assertEqual(publish.call_count,int(recovered))
                self.assertEqual(send.call_count,int(recovered))
                if recovered:
                    self.assertIn('--offline', commands[-1])
                    self.assertIn('--require-today', commands[-1])
