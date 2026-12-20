"""Tiger 合成日线，边界、未来隔离、成交与统计复核。"""
import unittest
from datetime import date, timedelta

import numpy as np

from src.analysis.tiger import ORIGINAL_VERSIONS, EMEI, JIUYANG, PARAMS, find_signals, limit_flags
from src.analysis.tiger_study import add_month, observe, rank_rows, totals
from src.data.history_fetcher import StockHistory


def daily(gap=10, n=40):
    b = 61 + gap
    size = b + n + 1
    closes = np.full(size, 10.)
    closes[60] = 11.
    closes[61:b] = 10.5
    closes[b] = 11.55
    closes[b + 1:] = 12.
    high, low = closes + .1, closes - .1
    high[60], low[60] = 11., 10.
    high[b], low[b] = 11.55, 10.4
    opens = closes.copy()
    opens[60], opens[b] = 10., 10.5
    volume = np.full(size, 100.)
    volume[60] = 200.
    days = [(date(2027, 1, 1) + timedelta(i)).isoformat() for i in range(size)]
    return StockHistory("600001", closes, volume, high, low, opens, days)


def signals(h, key=JIUYANG, calendar=None):
    return find_signals(key, h.code, h, calendar, version=ORIGINAL_VERSIONS[key], limits=limit_flags(h.code, h, snapshot=False))


def observed(h, dates=None):
    day_list = dates or h.dates
    s = signals(h)[0]
    return observe(JIUYANG, s, "模拟", h, limit_flags(h.code, h, snapshot=False), day_list,
                   {d: i for i, d in enumerate(day_list)}, horizon=None)


class TigerShapes(unittest.TestCase):
    def test_interval_and_score(self):
        self.assertFalse(signals(daily(9)))
        ten, hundred = signals(daily())[0], signals(daily(100))[0]
        self.assertEqual(ten.values["interval"], 10)
        self.assertGreater(hundred.score, ten.score)
        self.assertFalse(signals(daily(101)))
        self.assertTrue(ten.values["volume_record"])

    def test_strict_volume_and_low(self):
        h = daily()
        h.volumes[60] = 150.
        self.assertFalse(signals(h))
        h.volumes[60] = 150.01
        self.assertTrue(signals(h))
        h.lows[0] = 8.
        self.assertFalse(signals(h))
        h.lows[0] = 9.
        h.volumes[0], h.volumes[60] = 200., 200.
        self.assertFalse(signals(h)[0].values["volume_record"])

    def test_closed_bounds_and_intervening_board(self):
        h = daily()
        h.lows[63], h.highs[64] = 9.6, 11.44
        self.assertTrue(signals(h))
        h.highs[64] = 11.441
        self.assertFalse(signals(h))
        h.highs[64], h.lows[63] = 11.44, 9.599
        self.assertFalse(signals(h))
        h.lows[63] = 10.
        h.closes[64] = 10.
        h.closes[65], h.highs[65] = 11., 11.
        self.assertFalse(signals(h))

    def test_missing_trade_and_market_boundary(self):
        h = daily()
        calendar = h.dates[:64] + ["2027-03-05-extra"] + h.dates[64:]
        self.assertFalse(signals(h, calendar=calendar))
        h.volumes[63] = 0.
        self.assertFalse(signals(h))
        h = daily()
        for code in ("300001", "688001", "920001"):
            h.code = code
            self.assertFalse(signals(h))

    def test_emei_first_high_and_no_lookahead(self):
        h = daily()
        h.highs[66] = 12.10
        selected = signals(h, EMEI)
        self.assertEqual(len(selected), 1)
        self.assertEqual(selected[0].signal_index, 66)
        h.highs[67:] = 20.
        self.assertEqual(signals(h, EMEI), selected)
        h.lows[65] = 9.99
        self.assertFalse(signals(h, EMEI))
        h.lows[65], h.highs[61] = 10., 12.10
        self.assertFalse(signals(h, EMEI))

    def test_emei_has_no_hundred_day_limit(self):
        h = daily(gap=150)
        h.highs[165] = 12.10
        self.assertEqual(signals(h, EMEI)[0].values["interval"], 104)


class TigerOutcomes(unittest.TestCase):
    def test_calendar_month(self):
        self.assertEqual(add_month("2024-01-31"), "2024-02-29")
        self.assertEqual(add_month("2026-01-31"), "2026-02-28")
        self.assertEqual(add_month("2026-12-31"), "2027-01-31")

    def test_entry_day_only_hit_not_sellable(self):
        h = daily()
        h.highs[72] = 22.
        row = observed(h)
        self.assertEqual((row["price"], row["start"], row["target"]), (12., h.dates[72], 22.))
        self.assertTrue(row["win"])
        self.assertFalse(row["sellable_win"])
        h.highs[h.dates.index(row["end"])] = 22.
        self.assertTrue(observed(h)["sellable_win"])
        h.highs[72:] = 12.
        h.highs[60], h.highs[71] = 11., 11.55
        h.highs[h.dates.index(row["end"]) + 1] = 22.
        self.assertFalse(observed(h)["win"])

    def test_immature_gap_and_no_entry(self):
        h = daily(n=4)
        h.highs[73] = 22.
        row = observed(h)
        self.assertEqual(row["status"], "提前触及")
        self.assertIsNone(row["win"])
        h.volumes[74] = 0.
        self.assertEqual(observed(h)["status"], "区间缺口")
        h.volumes[72] = 0.
        self.assertEqual(observed(h)["status"], "停牌或缺口")
        h.opens[72], h.volumes[72] = 12.71, 200.
        self.assertEqual(observed(h)["status"], "开盘近涨停")
        self.assertEqual(observed(daily(n=0))["status"], "待开盘")

    def test_group_dedup_original_rank_no_replacement(self):
        first = observed(daily())
        duplicate = dict(first, key=EMEI, version="E1", score=95)
        other = dict(duplicate, code="000002", score=90)
        rows = [duplicate, first, other]
        rank_rows(rows)
        self.assertTrue(first["primary"])
        self.assertFalse(duplicate["primary"])
        self.assertEqual(other["rank"], 2)
        stats = totals(rows)
        self.assertEqual(stats["all"]["signals"], 2)
        self.assertEqual(stats[EMEI]["signals"], 2)
        self.assertEqual(stats[JIUYANG]["signals"], 1)


class TigerV2(unittest.TestCase):
    def scenario(self, key, gap=10):
        h = daily(gap)
        b = 61 + gap
        h.volumes[b] = 300.
        if key == EMEI:
            h.highs[61:b] = 10.7
            h.lows[61:b] = 10.3
            h.highs[b] = 12.10
        return h

    def test_two_types_shared_min_max_days(self):
        for key in (JIUYANG, EMEI):
            for gap, expected in [(9, False), (10, True), (90, True), (91, False)]:
                h = self.scenario(key, gap)
                self.assertEqual(bool(find_signals(key, h.code, h)), expected, (key, gap))
                h.volumes[0] = h.volumes[60]
                self.assertFalse(find_signals(key, h.code, h))

    def test_second_volume_and_seven_percent_intraday(self):
        h = self.scenario(JIUYANG)
        h.volumes[71] = 299.99
        self.assertFalse(find_signals(JIUYANG, h.code, h, version="J2"))
        self.assertTrue(find_signals(JIUYANG, h.code, h, version="J3"))
        h.volumes[71] = 300.
        h.highs[65] = 10.5 * 1.07
        self.assertFalse(find_signals(JIUYANG, h.code, h))
        h.highs[65] -= .001
        self.assertTrue(find_signals(JIUYANG, h.code, h))

    def test_body_cannot_replace_long_wicks(self):
        h = self.scenario(EMEI)
        v = find_signals(EMEI, h.code, h)[0].values
        self.assertEqual((v['upper_days'], v['lower_days']), (10, 10))
        h.opens[61:69] = h.highs[61:69]
        self.assertFalse(find_signals(EMEI, h.code, h))
        h.opens[68] = h.closes[68]
        self.assertTrue(find_signals(EMEI, h.code, h))
        h.lows[71] = 9.99
        self.assertFalse(find_signals(EMEI, h.code, h))

    def test_optional_parameter_and_strict_rise(self):
        from copy import deepcopy
        params = deepcopy(PARAMS['E2'])
        h = self.scenario(EMEI)
        h.closes[60] = 10.8
        params['anchor']['close_rule'] = 8.
        self.assertFalse(find_signals(EMEI, h.code, h, params=params))
        h.closes[60] += .01
        self.assertTrue(find_signals(EMEI, h.code, h, params=params))
        params['anchor']['close_rule'] = 9.
        self.assertFalse(find_signals(EMEI, h.code, h, params=params))
        h.closes[60] = 11.
        params['box']['amplitude_min_pct'] = 4.
        self.assertFalse(find_signals(EMEI, h.code, h, params=params))
        params['box']['amplitude_min_pct'] = None
        self.assertTrue(find_signals(EMEI, h.code, h, params=params))
        self.assertEqual(PARAMS['E2']['box']['amplitude_min_pct'], 3.)
