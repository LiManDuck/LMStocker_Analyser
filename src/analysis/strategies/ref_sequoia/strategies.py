#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""参考项目 Sequoia-X 的策略实现（只保留选股逻辑，去掉通知/交易模块）。

来源：reference_repo/Sequoia-X/sequoia_x/strategy/*.py
适配：本仓 base.Strategy 接口（compute = 最新一日是否满足；generate_signals = 历史逐日枚举）。
数据：本仓 StockHistory（OHLCV + dates），没有 turnover 字段，成交额用 volume(手) * 100 * close 近似。
"""
from typing import Optional, List
import numpy as np

from ..base import Strategy, StrategyResult, StrategySignal


def _ma(arr, n):
    arr = np.asarray(arr, dtype=float)
    out = np.full(len(arr), np.nan)
    if len(arr) >= n:
        cs = np.cumsum(np.r_[0.0, arr])
        out[n - 1:] = (cs[n:] - cs[:-n]) / n
    return out


def _amount(hist):
    """成交额近似：volume 为手 → 股 = *100；amount = close * volume * 100。"""
    return np.asarray(hist.closes, dtype=float) * np.asarray(hist.volumes, dtype=float) * 100.0


class _BaseRef(Strategy):
    lookback_days = 60
    signal_threshold = 0.0

    def _hist_arrays(self, history):
        c = np.asarray(history.closes, dtype=float)
        o = np.asarray(history.opens, dtype=float)
        h = np.asarray(history.highs, dtype=float)
        l = np.asarray(history.lows, dtype=float)
        v = np.asarray(history.volumes, dtype=float)
        d = list(getattr(history, 'dates', None) or [])
        return c, o, h, l, v, d

    def make_result(self, code, score, values, detail):
        return StrategyResult(code=code, score=float(score), values=values, detail=detail)


class RefTurtleTrade(_BaseRef):
    """海龟交易（Sequoia-X TurtleTrade）：20日新高突破 + 成交额过亿 + 阳线真涨。"""
    name = 'ref_turtle_trade'
    score_field = 'amount_yi'
    defaults = {'最低成交额元（严格大于）': 100000000.0}
    display_name = '参考·海龟突破(Sequoia-X)'
    description = '收盘突破前20日最高 + 成交额>1亿 + 实体阳线且真涨'
    lookback_days = 21

    def _cond(self, hist, i):
        c, o, h, l, v, d = self._hist_arrays(hist)
        if i < 20:
            return None
        high20 = float(np.max(h[i - 20:i]))
        if not (c[i] > high20):
            return None
        amt = float(_amount(hist)[i])
        if amt <= self.params['最低成交额元（严格大于）']:
            return None
        if not (c[i] > o[i] and c[i] > c[i - 1]):
            return None
        return {'high_20': round(high20, 3), 'amount_yi': round(amt / 1e8, 2),
                'close': round(float(c[i]), 3)}

    def compute(self, code, history, benchmark_closes=None):
        if history is None or len(history.closes) < self.lookback_days:
            return None
        v = self._cond(history, len(history.closes) - 1)
        if v is None:
            return None
        return self.make_result(code, v['amount_yi'], v,
                                '海龟突破: 收%.2f > 前20日高%.2f, 成交额%.2f亿' % (
                                    v['close'], v['high_20'], v['amount_yi']))

    def generate_signals(self, code, history, benchmark_closes=None):
        out = []
        n = len(history.closes)
        for i in range(self.lookback_days, n):
            v = self._cond(history, i)
            if v is None:
                continue
            out.append(StrategySignal(code=code, signal_date=str(history.dates[i]), signal_index=i,
                                      score=v['amount_yi'], values=v))
        return out


class RefMaVolume(_BaseRef):
    """均线+成交量（Sequoia-X MaVolume）：MA5 上穿 MA20 + 当日量 > 20日均量 1.5 倍。"""
    name = 'ref_ma_volume'
    score_field = 'vol_ratio'
    defaults = {'20日量比大于': 1.5}
    display_name = '参考·均线放量(Sequoia-X)'
    description = 'MA5 上穿 MA20（金叉）且当日成交量 > 20日均量 1.5 倍'
    lookback_days = 20

    def _cond(self, hist, i):
        c, o, h, l, v, d = self._hist_arrays(hist)
        if i < 20:
            return None
        ma5 = _ma(c, 5)[i]
        ma20 = _ma(c, 20)[i]
        pma5 = _ma(c, 5)[i - 1]
        pma20 = _ma(c, 20)[i - 1]
        if not (pma5 < pma20 and ma5 > ma20):
            return None
        vol20 = float(np.mean(v[i - 19:i + 1]))
        if vol20 <= 0:
            return None
        ratio = float(v[i] / vol20)
        if ratio <= self.params['20日量比大于']:
            return None
        return {'ma5': round(float(ma5), 3), 'ma20': round(float(ma20), 3),
                'vol_ratio': round(ratio, 2)}

    def compute(self, code, history, benchmark_closes=None):
        if history is None or len(history.closes) < self.lookback_days + 1:
            return None
        v = self._cond(history, len(history.closes) - 1)
        if v is None:
            return None
        return self.make_result(code, v['vol_ratio'], v,
                                '均线放量: MA5=%.2f MA20=%.2f 量比=%.2fx' % (
                                    v['ma5'], v['ma20'], v['vol_ratio']))

    def generate_signals(self, code, history, benchmark_closes=None):
        out = []
        n = len(history.closes)
        for i in range(self.lookback_days, n):
            v = self._cond(history, i)
            if v is None:
                continue
            out.append(StrategySignal(code=code, signal_date=str(history.dates[i]), signal_index=i,
                                      score=v['vol_ratio'], values=v))
        return out


class RefHighTightFlag(_BaseRef):
    """高旗形整理（Sequoia-X HighTightFlag）：40日大涨后近10日振幅<15%、缩量。"""
    name = 'ref_high_tight_flag'
    score_field = 'momentum'
    defaults = {'40日高低比大于': 1.6, '10日高低比小于': 1.15, '守高比例下限': 0.8, '20日量比小于': 0.6}
    display_name = '参考·高旗形整理(Sequoia-X)'
    description = '40日区间涨幅>60% + 近10日振幅<15% + 高位抗跌 + 缩量（量<20日均量0.6倍）'
    lookback_days = 40

    def _cond(self, hist, i):
        c, o, h, l, v, d = self._hist_arrays(hist)
        if i < 40:
            return None
        high40 = float(np.max(h[i - 39:i + 1]))
        low40 = float(np.min(l[i - 39:i + 1]))
        high10 = float(np.max(h[i - 9:i + 1]))
        low10 = float(np.min(l[i - 9:i + 1]))
        if low40 <= 0 or low10 <= 0:
            return None
        if not (high40 / low40 > self.params['40日高低比大于']):
            return None
        if not (high10 / low10 < self.params['10日高低比小于']):
            return None
        if not (low10 >= high40 * self.params['守高比例下限']):
            return None
        vol_ma20 = float(np.mean(v[i - 20:i]))
        if vol_ma20 <= 0:
            return None
        shrink = float(v[i] / vol_ma20)
        if shrink >= self.params['20日量比小于']:
            return None
        return {'momentum': round(high40 / low40, 2), 'amp10': round(high10 / low10, 2),
                'vol_ratio': round(shrink, 2)}

    def compute(self, code, history, benchmark_closes=None):
        if history is None or len(history.closes) < self.lookback_days:
            return None
        v = self._cond(history, len(history.closes) - 1)
        if v is None:
            return None
        return self.make_result(code, v['momentum'], v,
                                '高旗形: 40日涨幅%.2f倍, 近10日振幅%.2f, 缩量%.2fx' % (
                                    v['momentum'], v['amp10'], v['vol_ratio']))

    def generate_signals(self, code, history, benchmark_closes=None):
        out = []
        n = len(history.closes)
        for i in range(self.lookback_days, n):
            v = self._cond(history, i)
            if v is None:
                continue
            out.append(StrategySignal(code=code, signal_date=str(history.dates[i]), signal_index=i,
                                      score=v['momentum'], values=v))
        return out


class RefLimitUpShakeout(_BaseRef):
    """涨停洗盘（Sequoia-X LimitUpShakeout）：昨涨停 + 今收阴放量 + 不破昨收。"""
    name = 'ref_limit_up_shakeout'
    score_field = 'vol_ratio'
    defaults = {'昨收倍数下限': 1.095, '今昨量比大于': 2.0}
    display_name = '参考·涨停洗盘(Sequoia-X)'
    description = '昨日涨停 + 今日收阴 + 放量>昨日2倍 + 今日最低不破昨收'
    lookback_days = 3

    def _cond(self, hist, i):
        c, o, h, l, v, d = self._hist_arrays(hist)
        if i < 2:
            return None
        if not (c[i - 1] >= c[i - 2] * self.params['昨收倍数下限']):
            return None
        if not (c[i] < o[i]):
            return None
        if not (v[i] > v[i - 1] * self.params['今昨量比大于']):
            return None
        if not (l[i] >= c[i - 1]):
            return None
        return {'y_close': round(float(c[i - 1]), 3), 'open': round(float(o[i]), 3),
                'vol_ratio': round(float(v[i] / v[i - 1]) if v[i - 1] > 0 else 0.0, 2)}

    def compute(self, code, history, benchmark_closes=None):
        if history is None or len(history.closes) < self.lookback_days:
            return None
        v = self._cond(history, len(history.closes) - 1)
        if v is None:
            return None
        return self.make_result(code, v['vol_ratio'], v,
                                '涨停洗盘: 昨收%.2f 今开%.2f 量比%.1fx' % (
                                    v['y_close'], v['open'], v['vol_ratio']))

    def generate_signals(self, code, history, benchmark_closes=None):
        out = []
        n = len(history.closes)
        for i in range(self.lookback_days, n):
            v = self._cond(history, i)
            if v is None:
                continue
            out.append(StrategySignal(code=code, signal_date=str(history.dates[i]), signal_index=i,
                                      score=v['vol_ratio'], values=v))
        return out


class RefUptrendLimitDown(_BaseRef):
    """上升趋势跌停（Sequoia-X UptrendLimitDown）：MA20>MA60 + 放量跌停错杀。"""
    name = 'ref_uptrend_limit_down'
    score_field = 'vol_ratio'
    defaults = {'收盘倍数上限': 0.905, '20日量比大于': 2.0}
    display_name = '参考·上升趋势跌停(Sequoia-X)'
    description = '昨日MA20>MA60 + 今日close<=昨收*0.905 + 今日量>20日均量2倍'
    lookback_days = 61

    def _cond(self, hist, i):
        c, o, h, l, v, d = self._hist_arrays(hist)
        if i < 60:
            return None
        ma20_prev = _ma(c, 20)[i - 1]
        ma60_prev = _ma(c, 60)[i - 1]
        if np.isnan(ma20_prev) or np.isnan(ma60_prev) or not (ma20_prev > ma60_prev):
            return None
        if not (c[i] <= c[i - 1] * self.params['收盘倍数上限']):
            return None
        vol20 = float(np.mean(v[i - 19:i + 1]))
        if vol20 <= 0:
            return None
        ratio = float(v[i] / vol20)
        if ratio <= self.params['20日量比大于']:
            return None
        return {'ma20': round(float(ma20_prev), 3), 'ma60': round(float(ma60_prev), 3),
                'vol_ratio': round(ratio, 2), 'drop_pct': round((c[i] / c[i - 1] - 1) * 100, 2)}

    def compute(self, code, history, benchmark_closes=None):
        if history is None or len(history.closes) < self.lookback_days:
            return None
        v = self._cond(history, len(history.closes) - 1)
        if v is None:
            return None
        return self.make_result(code, v['vol_ratio'], v,
                                '趋势跌停: MA20=%.2f MA60=%.2f 跌幅=%.2f%% 量比=%.1fx' % (
                                    v['ma20'], v['ma60'], v['drop_pct'], v['vol_ratio']))

    def generate_signals(self, code, history, benchmark_closes=None):
        out = []
        n = len(history.closes)
        for i in range(self.lookback_days, n):
            v = self._cond(history, i)
            if v is None:
                continue
            out.append(StrategySignal(code=code, signal_date=str(history.dates[i]), signal_index=i,
                                      score=v['vol_ratio'], values=v))
        return out


class RefRpsBreakout(_BaseRef):
    """RPS 极强动量突破（Sequoia-X RpsBreakout）：RPS120>=90 + 收盘≥120日滚动高点*0.9。

    截面 RPS 需要全市场排名：由 registry / build_site 注入 _rps_lookup(code, date)。
    未注入时退化为仅检查「收盘接近120日高点」，detail 标注近似。
    """
    name = 'ref_rps_breakout'
    score_field = 'rps120'
    defaults = {'距120日高点比例下限': 0.9, 'RPS可得时下限': 90.0}
    display_name = '参考·RPS突破(Sequoia-X)'
    description = 'RPS120>=90（全市场截面）+ 收盘≥120日滚动最高*0.90'
    lookback_days = 121
    rps_periods = (120,)

    def __init__(self):
        super().__init__()
        self._rps_lookup = None

    def _cond(self, hist, i, code):
        c, o, h, l, v, d = self._hist_arrays(hist)
        if i < 120:
            return None
        roll_high = float(np.max(h[i - 119:i + 1]))
        if roll_high <= 0 or c[i] < roll_high * self.params['距120日高点比例下限']:
            return None
        rps = None
        if self._rps_lookup is not None:
            try:
                val = self._rps_lookup(code, str(hist.dates[i]))
                rps = float(val[0]) if isinstance(val, (list, tuple)) else float(val)
            except Exception:
                rps = None
        if rps is not None and rps < self.params['RPS可得时下限']:
            return None
        return {'rps120': None if rps is None else round(rps, 1),
                'roll_high': round(roll_high, 3), 'close': round(float(c[i]), 3)}

    def compute(self, code, history, benchmark_closes=None):
        if history is None or len(history.closes) < self.lookback_days:
            return None
        v = self._cond(history, len(history.closes) - 1, code)
        if v is None:
            return None
        return self.make_result(code, v['rps120'] if v['rps120'] is not None else 0.0, v,
                                'RPS突破: RPS120=%s 收=%.2f 120日高=%.2f' % (
                                    v['rps120'], v['close'], v['roll_high']))

    def generate_signals(self, code, history, benchmark_closes=None):
        out = []
        n = len(history.closes)
        for i in range(self.lookback_days, n):
            v = self._cond(history, i, code)
            if v is None:
                continue
            out.append(StrategySignal(code=code, signal_date=str(history.dates[i]), signal_index=i,
                                      score=v['rps120'] if v['rps120'] is not None else 0.0, values=v))
        return out


REF_SEQUOIA_STRATEGIES = [
    RefTurtleTrade, RefMaVolume, RefHighTightFlag, RefLimitUpShakeout,
    RefUptrendLimitDown, RefRpsBreakout,
]
