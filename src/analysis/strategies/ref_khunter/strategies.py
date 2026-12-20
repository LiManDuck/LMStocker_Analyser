#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""参考项目 KHunter 的策略实现（第一批：纯 K 线形态/均线类，只保留选股逻辑）。

来源：reference_repo/KHunter/strategy/*.py
适配：本仓 base.Strategy 接口。默认参数取自参考项目 default_params。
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


def _ema(arr, span):
    arr = np.asarray(arr, dtype=float)
    alpha = 2.0 / (span + 1.0)
    out = np.empty_like(arr)
    if len(arr) == 0:
        return out
    out[0] = arr[0]
    for i in range(1, len(arr)):
        out[i] = alpha * arr[i] + (1 - alpha) * out[i - 1]
    return out


class _BaseRef(Strategy):
    lookback_days = 20
    signal_threshold = 0.0

    def make_result(self, code, score, values, detail):
        return StrategyResult(code=code, score=float(score), values=values, detail=detail)

    def hist(self, history):
        return (np.asarray(history.closes, dtype=float),
                np.asarray(history.opens, dtype=float),
                np.asarray(history.highs, dtype=float),
                np.asarray(history.lows, dtype=float),
                np.asarray(history.volumes, dtype=float),
                list(getattr(history, 'dates', None) or []))


class RefMorningStar(_BaseRef):
    """启明星（KHunter MorningStarStrategy）。"""
    name = 'ref_morning_star'
    score_field = 'rise_pct'
    defaults = {'末阳实体涨幅大于（%）': 5.0, '首阴实体比例大于': 0.03, '次日实体相对上限': 0.3, '今昨量比下限': 1.5}
    display_name = '参考·启明星(KHunter)'
    description = '三日形态：长阴 + 小实体 + 长阳（涨幅>5%且收盘破MA5，阳量≥阴量1.5倍）'
    lookback_days = 5

    def _cond(self, hist, i):
        c, o, h, l, v, d = self.hist(hist)
        if i < 4:
            return None
        # 第三根(最新) 阳线，涨幅>5%，收盘>MA5
        if not (c[i] > o[i]):
            return None
        rise = (c[i] - o[i]) / o[i] * 100.0 if o[i] > 0 else 0.0
        if rise <= self.params['末阳实体涨幅大于（%）']:
            return None
        ma5 = float(np.mean(c[i - 4:i + 1]))
        if not (c[i] > ma5):
            return None
        # 第一根(最旧) 长阴线，实体>3%
        first_body = abs(c[i - 2] - o[i - 2]) / o[i - 2] if o[i - 2] > 0 else 0.0
        if not (c[i - 2] < o[i - 2] and first_body > self.params['首阴实体比例大于']):
            return None
        # 第二根 小实体
        second_body = abs(c[i - 1] - o[i - 1]) / o[i - 1] if o[i - 1] > 0 else 0.0
        if second_body > first_body * self.params['次日实体相对上限']:
            return None
        # 成交量：阳线 >= 阴线 * 1.5
        if v[i] < v[i - 1] * self.params['今昨量比下限']:
            return None
        return {'rise_pct': round(rise, 2), 'ma5': round(ma5, 3),
                'vol_ratio': round(float(v[i] / v[i - 1]) if v[i - 1] > 0 else 0.0, 2)}

    def compute(self, code, history, benchmark_closes=None):
        if history is None or len(history.closes) < self.lookback_days:
            return None
        v = self._cond(history, len(history.closes) - 1)
        if v is None:
            return None
        return self.make_result(code, v['rise_pct'], v,
                                '启明星: 阳线涨幅%.2f%% 突破MA5 %.2f 量比%.2fx' % (
                                    v['rise_pct'], v['ma5'], v['vol_ratio']))

    def generate_signals(self, code, history, benchmark_closes=None):
        out = []
        n = len(history.closes)
        for i in range(max(self.lookback_days, 4), n):
            v = self._cond(history, i)
            if v is None:
                continue
            out.append(StrategySignal(code=code, signal_date=str(history.dates[i]),
                                      signal_index=i, score=v['rise_pct'], values=v))
        return out


class RefMultiPartyCannon(_BaseRef):
    """多方炮（KHunter MultiPartyCannonStrategy）：两阳夹一阴。"""
    name = 'ref_multi_party_cannon'
    score_field = 'vol_ratio'
    defaults = {'首阳实体比例下限': 0.03,
                '阴阳实体比上限': 0.5,
                '回落上限': 0.5,
                '末阳实体比例下限': 0.03,
                '阴阳量比上限': 0.8}
    display_name = '参考·多方炮(KHunter)'
    description = '两阳夹一阴：第一阳涨幅>3%，第二阴实体≤第一阳50%且缩量≤80%，第三阳涨幅>3%且破前收、放量'
    lookback_days = 20

    def _cond(self, hist, i):
        c, o, h, l, v, d = self.hist(hist)
        if i < 19:
            return None
        j2, j1, j0 = i - 2, i - 1, i
        if not (c[j2] > o[j2]):
            return None
        first_rise = (c[j2] - o[j2]) / o[j2] if o[j2] > 0 else 0.0
        if first_rise < self.params['首阳实体比例下限']:
            return None
        if not (c[j1] < o[j1]):
            return None
        body1 = abs(c[j2] - o[j2])
        body2 = abs(c[j1] - o[j1])
        if body2 > body1 * self.params['阴阳实体比上限']:
            return None
        rise_abs = c[j2] - o[j2]
        if rise_abs <= 0:
            return None
        fallback_ratio = (c[j2] - c[j1]) / rise_abs
        if fallback_ratio > self.params['回落上限']:
            return None
        if not (c[j0] > o[j0]):
            return None
        third_rise = (c[j0] - o[j0]) / o[j0] if o[j0] > 0 else 0.0
        if third_rise < self.params['末阳实体比例下限']:
            return None
        if not (c[j0] > c[j2]):
            return None
        if v[j1] > v[j2] * self.params['阴阳量比上限']:
            return None
        if v[j0] <= v[j2]:
            return None
        ma20 = float(np.mean(c[i - 19:i + 1]))
        if not (c[i] >= ma20):
            return None
        return {'first_rise': round(first_rise * 100, 2),
                'third_rise': round(third_rise * 100, 2),
                'vol_ratio': round(float(v[j0] / v[j2]) if v[j2] > 0 else 0.0, 2),
                'ma20': round(ma20, 3)}

    def compute(self, code, history, benchmark_closes=None):
        if history is None or len(history.closes) < self.lookback_days:
            return None
        v = self._cond(history, len(history.closes) - 1)
        if v is None:
            return None
        return self.make_result(code, v['vol_ratio'], v,
                                '多方炮: 首阳%.2f%% 第三阳%.2f%% 量比%.2fx' % (
                                    v['first_rise'], v['third_rise'], v['vol_ratio']))

    def generate_signals(self, code, history, benchmark_closes=None):
        out = []
        n = len(history.closes)
        for i in range(self.lookback_days, n):
            v = self._cond(history, i)
            if v is None:
                continue
            out.append(StrategySignal(code=code, signal_date=str(history.dates[i]),
                                      signal_index=i, score=v['vol_ratio'], values=v))
        return out


class RefNewStockDrawdown(_BaseRef):
    """次新腰斩（KHunter NewStockDrawdownStrategy）。"""
    name = 'ref_new_stock_drawdown'
    score_field = 'abs(drawdown_pct)'
    defaults = {'上市最多交易日': 120, '最低价': 1.0, '最高价': 500.0, '回撤上限（有符号）': -0.5}
    display_name = '参考·次新腰斩(KHunter)'
    description = '上市以来K线≤120根 + 自上市最高价回撤≥50% + K线≥20根 + 股价1~500'
    lookback_days = 20

    def _listed_from_start(self, code, history):
        if not getattr(history, 'dates', None):
            return False
        if not hasattr(self,'_listing'):
            from src.data.stock_master import load_master
            self._listing = {c:r.get('list_date') for c,r in load_master().items()}
        return self._listing.get(code) == history.dates[0]

    def _cond(self, hist, i, cmax=None):
        c, o, h, l, v, d = self.hist(hist)
        n = i + 1  # 截至信号日的 K 线根数
        if n < self.lookback_days or n > self.params['上市最多交易日']:
            return None
        if not (self.params['最低价'] <= c[i] <= self.params['最高价']):
            return None
        high_max = float(cmax[i]) if cmax is not None else float(np.max(h[:i + 1]))
        if high_max <= 0:
            return None
        dd = c[i] / high_max - 1.0
        if dd > self.params['回撤上限（有符号）']:
            return None
        return {'bars': n, 'drawdown_pct': round(dd * 100, 2), 'high_max': round(high_max, 3)}

    def compute(self, code, history, benchmark_closes=None):
        if not self._listed_from_start(code,history) or len(history.closes) < self.lookback_days:
            return None
        v = self._cond(history, len(history.closes) - 1)
        if v is None:
            return None
        return self.make_result(code, abs(v['drawdown_pct']), v,
                                '次新腰斩: 上市%d根, 回撤%.2f%%, 最高%.2f' % (
                                    v['bars'], v['drawdown_pct'], v['high_max']))

    def generate_signals(self, code, history, benchmark_closes=None):
        if not self._listed_from_start(code,history):
            return []
        out = []
        n = len(history.closes)
        _cmax = np.maximum.accumulate(np.asarray(history.highs, dtype=float))
        for i in range(self.lookback_days - 1, min(n, self.params['上市最多交易日'])):
            v = self._cond(history, i, _cmax)
            if v is None:
                continue
            out.append(StrategySignal(code=code, signal_date=str(history.dates[i]),
                                      signal_index=i, score=abs(v['drawdown_pct']), values=v))
        return out


class Ref2560(_BaseRef):
    """2560战法（KHunter Strategy2560Selection）：股价上穿MA25 + 5/60日均量金叉。"""
    name = 'ref_2560'
    score_field = 'vol_ratio'
    defaults = {'涨幅下限': 0.05, '5日量比下限': 1.5}
    display_name = '参考·2560战法(KHunter)'
    description = '收盘上穿MA25 + 5日均量线上穿60日均量线 + 收盘>MA10 + 涨幅≥5% + 量≥5日均量1.5倍'
    lookback_days = 61

    def _cond(self, hist, i, ind=None):
        c, o, h, l, v, d = self.hist(hist)
        if i < 60:
            return None
        if ind is None:
            ma25, ma10, vma5, vma60 = _ma(c, 25), _ma(c, 10), _ma(v, 5), _ma(v, 60)
        else:
            ma25, ma10, vma5, vma60 = ind
        if not (c[i] > ma25[i] and c[i - 1] <= ma25[i - 1]):
            return None
        if not (vma5[i] > vma60[i] and vma5[i - 1] <= vma60[i - 1]):
            return None
        if not (c[i] > ma10[i]):
            return None
        chg = (c[i] - c[i - 1]) / c[i - 1] if c[i - 1] > 0 else 0.0
        if chg < self.params['涨幅下限']:
            return None
        vr = float(v[i] / vma5[i]) if vma5[i] > 0 else 0.0
        if vr < self.params['5日量比下限']:
            return None
        return {'ma10': round(float(ma10[i]), 3), 'ma25': round(float(ma25[i]), 3),
                'chg_pct': round(chg * 100, 2), 'vol_ratio': round(vr, 2)}

    def compute(self, code, history, benchmark_closes=None):
        if history is None or len(history.closes) < self.lookback_days:
            return None
        v = self._cond(history, len(history.closes) - 1)
        if v is None:
            return None
        return self.make_result(code, v['vol_ratio'], v,
                                '2560: 上穿MA25 %.2f 涨幅%.2f%% 量比%.2fx' % (
                                    v['ma25'], v['chg_pct'], v['vol_ratio']))

    def generate_signals(self, code, history, benchmark_closes=None):
        out = []
        n = len(history.closes)
        _c = np.asarray(history.closes, dtype=float)
        _v = np.asarray(history.volumes, dtype=float)
        _ind = (_ma(_c, 25), _ma(_c, 10), _ma(_v, 5), _ma(_v, 60))
        for i in range(self.lookback_days, n):
            v = self._cond(history, i, _ind)
            if v is None:
                continue
            out.append(StrategySignal(code=code, signal_date=str(history.dates[i]),
                                      signal_index=i, score=v['vol_ratio'], values=v))
        return out


class RefMultiGoldenCross(_BaseRef):
    """多金叉共振（KHunter MultiGoldenCrossStrategy）：MA/KDJ/MACD 三金叉共振。"""
    name = 'ref_multi_golden_cross'
    score_field = 'vol_ratio'
    defaults = {'共振窗口': 3, '量比下限': 1.0, '自然日差上限': 1}
    display_name = '参考·多金叉共振(KHunter)'
    description = 'MA5上穿MA20 + KDJ金叉 + MACD金叉，三者在最近3根内且日期差≤1天'
    lookback_days = 30

    def _indicators(self, hist):
        c, o, h, l, v, d = self.hist(hist)
        n = len(c)
        ma_s = np.array([np.mean(c[max(0, i - 4):i + 1]) for i in range(n)])
        ma_l = np.array([np.mean(c[max(0, i - 19):i + 1]) for i in range(n)])
        low9 = np.array([np.min(l[max(0, i - 8):i + 1]) for i in range(n)])
        high9 = np.array([np.max(h[max(0, i - 8):i + 1]) for i in range(n)])
        denom = high9 - low9
        rsv = np.divide((c - low9) * 100, denom, out=np.full_like(c, 50.), where=denom > 0)
        k = _ema(rsv, 3)  # alpha=1/3
        dd = _ema(k, 3)
        dig = 3 * k - 2 * dd
        dif = _ema(c, 12) - _ema(c, 26)
        dea = _ema(dif, 9)
        vol_ma = np.array([np.mean(v[max(0, i - 4):i + 1]) if i >= 0 else np.nan for i in range(n)])
        return ma_s, ma_l, k, dd, dif, dea, vol_ma, dig

    def _check_at(self, hist, i, ind=None):
        c, o, h, l, v, d = self.hist(hist)
        n = len(c)
        if ind is None:
            ma_s, ma_l, K, D, DIF, DEA, vma, J = self._indicators(hist)
        else:
            ma_s, ma_l, K, D, DIF, DEA, vma, J = ind
        if i < 2 or i >= n:
            return None
        lookback = min(self.params['共振窗口'], i + 1)
        lo = i - lookback + 1
        ma_cross = (ma_s[lo:i + 1] > ma_l[lo:i + 1]) & (np.r_[ma_s[lo - 1] if lo > 0 else ma_s[lo], ma_s[lo:i]] <= np.r_[ma_l[lo - 1] if lo > 0 else ma_l[lo], ma_l[lo:i]])
        kdj_cross = (K[lo:i + 1] > D[lo:i + 1]) & (np.r_[K[lo - 1] if lo > 0 else K[lo], K[lo:i]] <= np.r_[D[lo - 1] if lo > 0 else D[lo], D[lo:i]])
        macd_cross = (DIF[lo:i + 1] > DEA[lo:i + 1]) & (np.r_[DIF[lo - 1] if lo > 0 else DIF[lo], DIF[lo:i]] <= np.r_[DEA[lo - 1] if lo > 0 else DEA[lo], DEA[lo:i]])
        if not (ma_cross.any() and kdj_cross.any() and macd_cross.any()):
            return None
        if not (c[i] >= ma_s[i] and c[i] >= ma_l[i]):
            return None
        vr = float(v[i] / vma[i]) if vma[i] > 0 else 0.0
        if vr < self.params['量比下限']:
            return None
        dates = [ma_cross, kdj_cross, macd_cross]
        cs = []
        for sig in dates:
            idx = int(np.argmax(sig))  # first True from old to new
            cs.append(d[int(lo + idx)])
        # 共振：日期差（自然日）<= 1
        from datetime import datetime as _dt
        try:
            ds = [_dt.strptime(str(x)[:10], '%Y-%m-%d') for x in cs]
            if (max(ds) - min(ds)).days > self.params['自然日差上限']:
                return None
        except Exception:
            pass
        return {'ma5': round(float(ma_s[i]), 3), 'ma20': round(float(ma_l[i]), 3),
                'vol_ratio': round(vr, 2), 'K': round(float(K[i]), 1), 'D': round(float(D[i]), 1)}

    def compute(self, code, history, benchmark_closes=None):
        if history is None or len(history.closes) < self.lookback_days:
            return None
        v = self._check_at(history, len(history.closes) - 1)
        if v is None:
            return None
        return self.make_result(code, v['vol_ratio'], v,
                                '多金叉: MA5=%.2f MA20=%.2f 量比%.2fx' % (
                                    v['ma5'], v['ma20'], v['vol_ratio']))

    def generate_signals(self, code, history, benchmark_closes=None):
        out = []
        n = len(history.closes)
        _ind = self._indicators(history)
        for i in range(self.lookback_days, n):
            v = self._check_at(history, i, _ind)
            if v is None:
                continue
            out.append(StrategySignal(code=code, signal_date=str(history.dates[i]),
                                      signal_index=i, score=v['vol_ratio'], values=v))
        return out


class RefResistanceBreakout(_BaseRef):
    """阻力位突破（KHunter ResistanceBreakoutStrategy）。"""
    name = 'ref_resistance_breakout'
    score_field = 'vol_ratio'
    defaults = {'距峰值最少天数': 10, '平台振幅上限（%）': 25.0, '涨幅大于（%）': 5.0, '量比下限': 1.8}
    display_name = '参考·阻力位突破(KHunter)'
    description = '前70日平台窄幅(振幅≤25%)，平台最高点距今≥10日，今日涨幅>5%并放量(≥前5日均量1.8倍)突破平台高点'
    lookback_days = 71

    def _cond(self, hist, i):
        c, o, h, l, v, d = self.hist(hist)
        if i < 70:
            return None
        win = slice(i - 70, i)  # 前70日（不含今日）
        win_high = float(np.max(h[win]))
        win_low = float(np.min(l[win]))
        if win_high <= 0 or win_low <= 0:
            return None
        peak_rel = int(np.argmax(h[win]))
        peak_pos = (i - 70) + peak_rel
        days_since_peak = i - peak_pos
        if days_since_peak < self.params['距峰值最少天数']:
            return None
        rng = (win_high - win_low) / win_low * 100.0
        if rng > self.params['平台振幅上限（%）']:
            return None
        if c[i] < win_high:
            return None
        chg = (c[i] - c[i - 1]) / c[i - 1] * 100.0 if c[i - 1] > 0 else 0.0
        if chg <= self.params['涨幅大于（%）']:
            return None
        vol_ma = float(np.mean(v[i - 5:i]))
        if vol_ma <= 0:
            return None
        vr = float(v[i] / vol_ma)
        if vr < self.params['量比下限']:
            return None
        return {'platform_high': round(win_high, 3), 'platform_low': round(win_low, 3),
                'range_pct': round(rng, 1), 'change_pct': round(chg, 2),
                'vol_ratio': round(vr, 2), 'peak_days': days_since_peak}

    def compute(self, code, history, benchmark_closes=None):
        if history is None or len(history.closes) < self.lookback_days:
            return None
        v = self._cond(history, len(history.closes) - 1)
        if v is None:
            return None
        return self.make_result(code, v['vol_ratio'], v,
                                '阻力突破: 平台%.2f~%.2f(振幅%.1f%%) 涨幅%.2f%% 量比%.2fx' % (
                                    v['platform_low'], v['platform_high'], v['range_pct'],
                                    v['change_pct'], v['vol_ratio']))

    def generate_signals(self, code, history, benchmark_closes=None):
        out = []
        n = len(history.closes)
        for i in range(self.lookback_days, n):
            v = self._cond(history, i)
            if v is None:
                continue
            out.append(StrategySignal(code=code, signal_date=str(history.dates[i]),
                                      signal_index=i, score=v['vol_ratio'], values=v))
        return out


REF_KHUNTER_STRATEGIES = [
    RefMorningStar, RefMultiPartyCannon, RefNewStockDrawdown, Ref2560,
    RefMultiGoldenCross, RefResistanceBreakout,
]


class RefGoldenTriangle(_BaseRef):
    """金三角（KHunter GoldenTriangleStrategy）：MA5/10/20 三个金叉共振。"""
    name = 'ref_golden_triangle'
    score_field = 'vol_ratio'
    defaults = {'交叉间隔上限': 3, '涨幅下限': 0.01, '量比下限': 1.1}
    display_name = '参考·金三角(KHunter)'
    description = 'C点MA10上穿MA20；A点MA5上穿MA10、B点MA5上穿MA20（C点前3日内）；C点涨幅≥1%且量比≥1.1；均线多头且MA60向上'
    lookback_days = 30

    def _cond(self, hist, i, mas=None):
        c, o, h, l, v, d = self.hist(hist)
        if i < 60:
            return None
        if mas is None:
            s5, s10, s20, s60 = _ma(c, 5), _ma(c, 10), _ma(c, 20), _ma(c, 60)
        else:
            s5, s10, s20, s60 = mas
        if np.isnan(s60[i]) or np.isnan(s60[i - 1]):
            return None
        # C点：MA10 上穿 MA20（当天）
        if not (s10[i - 1] < s20[i - 1] and s10[i] >= s20[i]):
            return None
        c_idx = i
        # 找 A(5上10)/B(5上20) 在 [c_idx-3, c_idx]
        a_idx = b_idx = None
        for k in range(c_idx, max(-1, c_idx - self.params['交叉间隔上限'] - 1), -1):
            if k < 1:
                break
            if a_idx is None and s5[k - 1] < s10[k - 1] and s5[k] >= s10[k]:
                a_idx = k
            if b_idx is None and s5[k - 1] < s20[k - 1] and s5[k] >= s20[k]:
                b_idx = k
        if a_idx is None or b_idx is None:
            return None
        if c_idx - a_idx > self.params['交叉间隔上限'] or c_idx - b_idx > self.params['交叉间隔上限']:
            return None
        # C点涨幅 >= 1%
        gain = c[c_idx] / c[c_idx - 1] - 1.0 if c[c_idx - 1] > 0 else 0.0
        if gain < self.params['涨幅下限']:
            return None
        # C点量比（当日量 / 前5日均量含当日）
        vma5 = float(np.mean(v[c_idx - 4:c_idx + 1]))
        if vma5 <= 0:
            return None
        vr = float(v[c_idx] / vma5)
        if vr < self.params['量比下限']:
            return None
        # 均线多头排列
        if not (s5[i] >= s10[i] >= s20[i] >= s60[i]):
            return None
        if not (s60[i] > s60[i - 1]):
            return None
        return {'gain_pct': round(gain * 100, 2), 'vol_ratio': round(vr, 2),
                's5': round(float(s5[i]), 3), 's10': round(float(s10[i]), 3),
                's20': round(float(s20[i]), 3), 's60': round(float(s60[i]), 3),
                'ac_interval': c_idx - a_idx}

    def compute(self, code, history, benchmark_closes=None):
        if history is None or len(history.closes) < self.lookback_days:
            return None
        v = self._cond(history, len(history.closes) - 1)
        if v is None:
            return None
        return self.make_result(code, v['vol_ratio'], v,
                                '金三角: C点涨幅%.2f%% 量比%.2fx 均线多头' % (
                                    v['gain_pct'], v['vol_ratio']))

    def generate_signals(self, code, history, benchmark_closes=None):
        out = []
        n = len(history.closes)
        _c = np.asarray(history.closes, dtype=float)
        _mas = (_ma(_c, 5), _ma(_c, 10), _ma(_c, 20), _ma(_c, 60))
        for i in range(self.lookback_days, n):
            v = self._cond(history, i, _mas)
            if v is None:
                continue
            out.append(StrategySignal(code=code, signal_date=str(history.dates[i]),
                                      signal_index=i, score=v['vol_ratio'], values=v))
        return out


class RefLimitUpPullback(_BaseRef):
    """涨停回马枪（KHunter LimitUpPullbackStrategy）：涨停后回调企稳、今日放量上涨。"""
    name = 'ref_limit_up_pullback'
    score_field = 'vol_ratio'
    defaults = {'首板涨幅下限': 0.095,
                '首板5日量比下限': 2.2,
                '当日涨幅大于': 0.02,
                '今昨量比下限': 1.5,
                '整理振幅上限': 0.15,
                '收盘区间下界': 0.95,
                '收盘区间上界': 1.05,
                '缩量上限': 0.5}
    display_name = '参考·涨停回马枪(KHunter)'
    description = '近6日有放量涨停(量≥前5日均量2.2倍)，之后回调1~9日、幅度≤15%、不破涨停收盘95%，今日涨>2%且量≥昨1.5倍、站上MA5'
    lookback_days = 10

    def _limit_up_days(self, hist, i):
        c, o, h, l, v, d = self.hist(hist)
        res = []
        for j in range(max(1, i - 5), i + 1):
            if j < 1:
                continue
            if c[j - 1] <= 0:
                continue
            if c[j] / c[j - 1] - 1.0 < self.params['首板涨幅下限']:
                continue
            prev5 = float(np.mean(v[max(0, j - 5):j])) if j >= 1 else 0.0
            if prev5 <= 0:
                continue
            if v[j] / prev5 < self.params['首板5日量比下限']:
                continue
            res.append(j)
        return res

    def _cond(self, hist, i):
        c, o, h, l, v, d = self.hist(hist)
        if i < self.lookback_days:
            return None
        lus = self._limit_up_days(hist, i)
        if not lus:
            return None
        # 选股日条件
        rise = (c[i] - c[i - 1]) / c[i - 1] if c[i - 1] > 0 else 0.0
        if rise <= self.params['当日涨幅大于']:
            return None
        v_ratio = v[i] / v[i - 1] if v[i - 1] > 0 else 0.0
        if v_ratio < self.params['今昨量比下限']:
            return None
        ma5 = float(np.mean(c[i - 4:i + 1]))
        if not (c[i] > ma5):
            return None
        for j in lus:
            lu_close = c[j]
            # 回调窗口：j+1 .. i（最多最近9天，但 j 在 i-5..i 内）
            w0 = max(j + 1, i - 8)
            if w0 > i:
                continue
            highs = h[w0:i + 1]
            lows = l[w0:i + 1]
            closes = c[w0:i + 1]
            vols = v[w0:i + 1]
            if len(closes) == 0:
                continue
            hi = float(np.max(highs))
            lo = float(np.min(lows))
            if hi <= 0:
                continue
            pr = (hi - lo) / hi
            if pr < 0.0 or pr > self.params['整理振幅上限']:
                continue
            if np.any(closes < lu_close * self.params['收盘区间下界']) or np.any(closes > lu_close * self.params['收盘区间上界']):
                continue
            if not np.any(closes < lu_close):
                continue
            if not np.any(vols <= v[j] * self.params['缩量上限']):
                continue
            if len(closes) < 1 or len(closes) > 9:
                continue
            return {'lu_date': str(d[j]), 'pullback_days': int(len(closes)),
                    'pullback_range': round(pr * 100, 2), 'today_rise': round(rise * 100, 2),
                    'vol_ratio': round(v_ratio, 2)}
        return None

    def compute(self, code, history, benchmark_closes=None):
        if history is None or len(history.closes) < self.lookback_days:
            return None
        v = self._cond(history, len(history.closes) - 1)
        if v is None:
            return None
        return self.make_result(code, v['vol_ratio'], v,
                                '涨停回马枪: 涨停%s 回调%d日 今日涨%.2f%% 量比%.2fx' % (
                                    v['lu_date'], v['pullback_days'], v['today_rise'], v['vol_ratio']))

    def generate_signals(self, code, history, benchmark_closes=None):
        out = []
        n = len(history.closes)
        for i in range(self.lookback_days, n):
            v = self._cond(history, i)
            if v is None:
                continue
            out.append(StrategySignal(code=code, signal_date=str(history.dates[i]),
                                      signal_index=i, score=v['vol_ratio'], values=v))
        return out


REF_KHUNTER_STRATEGIES += [RefGoldenTriangle, RefLimitUpPullback]


def _swing_highs(highs, w=2):
    w = max(1, int(w))
    n = len(highs)
    out = []
    for j in range(w, n - w):
        if highs[j] > float(np.max(highs[j - w:j])) and highs[j] > float(np.max(highs[j + 1:j + w + 1])):
            out.append(j)
    return out


class RefMainUptrendDipBuy(_BaseRef):
    """主升低吸（KHunter MainUptrendDipBuyStrategy）。"""
    name = 'ref_main_uptrend_dip_buy'
    score_field = 'vol_ratio'
    defaults = {'前涨幅下限（%）': 30.0,
                '前涨幅上限（%）': 100.0,
                '回撤下限（%）': 18.0,
                '实体下限（%）': 5.0,
                '突破上限（%）': 2.0,
                '量比下限': 1.8}
    display_name = '参考·主升低吸(KHunter)'
    description = '一拉(近60日 swing high 涨幅30~100%，前45日低点L) → 二调(回撤≥18%且不破L、<一拉涨幅-8%) → 突破R(阳线≥5%、收>R、超出≤2%、量比≥1.8、收>MA5)'
    lookback_days = 106

    def _cond(self, hist, i, sh_all=None):
        c, o, h, l, v, d = self.hist(hist)
        n = i + 1
        if n < 106:
            return None
        sw = 2
        if sh_all is None:
            sh_all = _swing_highs(h[:n], sw)
        # 只用「右窗口已在历史数据内」的 swing high，避免未来函数
        sh_all = [j for j in sh_all if j <= i - sw]
        last = i
        win_lo = last - 60
        cand = [j for j in sh_all if win_lo <= j <= last - 1]
        if not cand:
            return None
        hi = None
        for j in sorted(cand, key=lambda x: (-float(h[x]), -x)):
            if j - 45 < 0:
                continue
            seg = l[j - 45:j]
            lo = float(np.min(seg))
            if lo <= 0:
                continue
            rp = (float(h[j]) - lo) / lo * 100.0
            if rp < self.params['前涨幅下限（%）'] or rp > self.params['前涨幅上限（%）']:
                continue
            hi = j
            H, L, l_idx, rally_pct = float(h[j]), lo, (j - 45) + int(np.argmin(seg)), rp
            break
        if hi is None:
            return None
        if hi >= last:
            return None
        p_slice = l[hi + 1:last + 1]
        P = float(np.min(p_slice))
        if P <= 0:
            return None
        pullback_pct = (H - P) / H * 100.0
        if pullback_pct < self.params['回撤下限（%）']:
            return None
        if P <= L:
            return None
        if pullback_pct >= rally_pct - 8.0:
            return None
        after = [j for j in sh_all if hi < j <= last - 1]
        if not after:
            return None
        ri = max(after)
        R = float(h[ri])
        if R <= 0 or R >= H:
            return None
        C = float(c[last]); O = float(o[last]); V = float(v[last])
        if O <= 0 or C <= 0 or V <= 0:
            return None
        body_pct = (C - O) / O * 100.0
        if body_pct < self.params['实体下限（%）']:
            return None
        if C <= R:
            return None
        breakout_pct = (C - R) / R * 100.0
        if breakout_pct > self.params['突破上限（%）']:
            return None
        if last - 5 < 0:
            return None
        vol_ma = float(np.mean(v[last - 5:last]))
        if vol_ma <= 0:
            return None
        vr = V / vol_ma
        if vr < self.params['量比下限']:
            return None
        ma5 = float(np.mean(c[last - 4:last + 1]))
        if C <= ma5:
            return None
        return {'rally_pct': round(rally_pct, 2), 'pullback_pct': round(pullback_pct, 2),
                'r_price': round(R, 3), 'breakout_pct': round(breakout_pct, 2),
                'body_pct': round(body_pct, 2), 'vol_ratio': round(vr, 2),
                'ma5': round(ma5, 3)}

    def compute(self, code, history, benchmark_closes=None):
        if history is None or len(history.closes) < self.lookback_days:
            return None
        v = self._cond(history, len(history.closes) - 1)
        if v is None:
            return None
        return self.make_result(code, v['vol_ratio'], v,
                                '主升低吸: 一拉%.1f%% 二调%.1f%% 破R%.2f 量比%.2fx' % (
                                    v['rally_pct'], v['pullback_pct'], v['r_price'], v['vol_ratio']))

    def generate_signals(self, code, history, benchmark_closes=None):
        out = []
        n = len(history.closes)
        h = np.asarray(history.highs, dtype=float)
        sh_all = _swing_highs(h, 2)
        for i in range(self.lookback_days, n):
            v = self._cond(history, i, sh_all)
            if v is None:
                continue
            out.append(StrategySignal(code=code, signal_date=str(history.dates[i]),
                                      signal_index=i, score=v['vol_ratio'], values=v))
        return out


REF_KHUNTER_STRATEGIES += [RefMainUptrendDipBuy]


def _td_buy_events(closes):
    """简化 TD 九转（买入线）：返回 [(idx, type), ...]，type=buy_setup/buy_countdown，seq=9 完成。"""
    c = np.asarray(closes, dtype=float)
    n = len(c)
    out = []
    setup_cnt = 0
    cd_active = False
    cd_cnt = 0
    for i in range(n):
        if not cd_active:
            if i >= 4 and c[i] < c[i - 4]:
                setup_cnt += 1
            else:
                setup_cnt = 0
            if setup_cnt == 9:
                out.append((i, 'buy_setup'))
                setup_cnt = 0
                cd_active = True
        else:
            if i >= 2 and c[i] <= c[i - 2]:
                cd_cnt += 1
                if cd_cnt == 9:
                    out.append((i, 'buy_countdown'))
                    cd_cnt = 0
                    cd_active = False
            else:
                cd_cnt = 0
    return out


def _bottom_fractals(highs, lows):
    """底分型位置（正序；左右各 1 根）。"""
    h = np.asarray(highs, dtype=float)
    l = np.asarray(lows, dtype=float)
    n = len(h)
    out = []
    for p in range(1, n - 1):
        if l[p] < l[p - 1] and l[p] < l[p + 1] and h[p] < h[p - 1] and h[p] < h[p + 1]:
            out.append(p)
    return out


def _ma_all(c, n):
    return np.array([np.mean(c[max(0, i - n + 1):i + 1]) if i + 1 >= n else np.nan for i in range(len(c))])


def _macd_arrays(c):
    dif = _ema(c, 12) - _ema(c, 26)
    dea = _ema(dif, 9)
    return dif, dea, (dif - dea) * 2


class RefOversoldRebound(_BaseRef):
    """超跌反弹（KHunter OversoldReboundStrategy）。"""
    name = 'ref_oversold_rebound'
    score_field = 'decline_pct'
    defaults = {'跌幅下限': 0.5,
                '反弹上限': 0.3,
                '当日涨幅大于': 0.01,
                '量比下限': 1.3,
                '阴线实体大于': 0.03,
                '次日实体相对上限': 0.5}
    display_name = '参考·超跌反弹(KHunter)'
    description = '排除次新(>120根) + 现价较120日高点腰斩(≥50%) + 反弹≤30% + 今日阳线涨>1%且放量1.3倍 + MACD底背离 + (底分型/九转/启明星)之一'
    lookback_days = 120

    def _cond(self, hist, i, ctx=None):
        c, o, h, l, v, d = self.hist(hist)
        if i + 1 <= 120:
            return None
        max_high = float(np.max(h[i - 119:i + 1]))
        if max_high <= 0:
            return None
        decline = 1.0 - c[i] / max_high
        if decline < self.params['跌幅下限']:
            return None
        min_low = float(np.min(l[i - 99:i + 1]))
        if min_low <= 0:
            return None
        rebound = (c[i] - min_low) / min_low
        if rebound > self.params['反弹上限']:
            return None
        if not (c[i] > o[i] and c[i] > c[i - 1]):
            return None
        gain = (c[i] - c[i - 1]) / c[i - 1] if c[i - 1] > 0 else 0.0
        if gain <= self.params['当日涨幅大于']:
            return None
        if i < 5 or float(np.mean(v[i - 5:i])) <= 0:
            return None
        vr = v[i] / float(np.mean(v[i - 5:i]))
        if vr < self.params['量比下限']:
            return None
        # MACD 底背离（窗口20）
        if ctx is None:
            dif, dea, macd = _macd_arrays(c[:i + 1])
        else:
            dif, dea, macd = ctx[0], ctx[1], ctx[2]
        win_low = l[i - 19:i + 1]
        win_macd = macd[i - 19:i + 1]
        min_low_idx = int(np.argmin(win_low))
        if not (win_macd[min_low_idx] > float(np.min(win_macd))):
            return None
        features = ['MACD底背离']
        # 底分型（近三根，中间最低）
        if (l[i - 1] < l[i] and l[i - 1] < l[i - 2]
                and h[i - 1] < h[i] and h[i - 1] < h[i - 2] and c[i] > o[i]):
            features.append('底分型')
        # 九转：今日完成 buy countdown 9
        if ctx is None:
            ev = _td_buy_events(c[:i + 1])
        else:
            ev = [(idx, typ) for idx, typ in ctx[3] if idx <= i]
        if ev and ev[-1][0] == i and ev[-1][1] == 'buy_countdown':
            features.append('低位九转')
        # 启明星（宽松）
        b2 = abs(c[i - 2] - o[i - 2]) / o[i - 2] if o[i - 2] > 0 else 0.0
        b1 = abs(c[i - 1] - o[i - 1]) / o[i - 1] if o[i - 1] > 0 else 0.0
        if c[i - 2] < o[i - 2] and b2 > self.params['阴线实体大于'] and b1 <= b2 * self.params['次日实体相对上限'] and c[i] > o[i]:
            features.append('启明星')
        if len(features) < 2:
            return None
        return {'decline_pct': round(decline * 100, 2), 'rebound_pct': round(rebound * 100, 2),
                'gain_pct': round(gain * 100, 2), 'vol_ratio': round(vr, 2),
                'features': features}

    def compute(self, code, history, benchmark_closes=None):
        if history is None or len(history.closes) < self.lookback_days:
            return None
        v = self._cond(history, len(history.closes) - 1)
        if v is None:
            return None
        return self.make_result(code, v['decline_pct'], v,
                                '超跌反弹: 跌%.1f%% 反弹%.1f%% 涨%.2f%% 量比%.2fx %s' % (
                                    v['decline_pct'], v['rebound_pct'], v['gain_pct'],
                                    v['vol_ratio'], ','.join(v['features'])))

    def generate_signals(self, code, history, benchmark_closes=None):
        out = []
        n = len(history.closes)
        _c = np.asarray(history.closes, dtype=float)
        _ctx = (*_macd_arrays(_c), _td_buy_events(_c))
        for i in range(self.lookback_days, n):
            v = self._cond(history, i, _ctx)
            if v is None:
                continue
            out.append(StrategySignal(code=code, signal_date=str(history.dates[i]),
                                      signal_index=i, score=v['decline_pct'], values=v))
        return out


class RefLowStabilize(_BaseRef):
    """低位企稳（KHunter LowStabilizeStrategy）：低动量 + (低位九转 或 第二底分型) + 阳线温和放量。"""
    name = 'ref_low_stabilize'
    score_field = 'vol_growth_pct'
    defaults = {'量增下限': 0.2, '底分型最少次数': 2}
    display_name = '参考·低位企稳(KHunter)'
    description = '近20日动量倒数前200 + 当日阳线且量较昨日+20%以上 + (近3根内低位九转 或 当日确认近30日第二个底分型)'
    lookback_days = 40

    def __init__(self):
        super().__init__()
        self._momentum_lookup = None

    def _cond(self, hist, i, code, td_events=None, fractals=None):
        c, o, h, l, v, d = self.hist(hist)
        if i + 1 < 40:
            return None
        if self._momentum_lookup is None:
            return None
        try:
            uni = self._momentum_lookup(str(d[i])[:10])
        except Exception:
            return None
        if not uni or str(code) not in uni:
            return None
        if not (c[i] > o[i]):
            return None
        if i < 1 or v[i - 1] <= 0:
            return None
        vol_growth = v[i] / v[i - 1] - 1.0
        if vol_growth < self.params['量增下限'] - 1e-9:
            return None
        # TD9（近 3 根内完成 buy_setup 或 buy_countdown 9）
        if td_events is None:
            td_events = _td_buy_events(c[:i + 1])
        td_hit = any(idx >= i - 2 and idx <= i for idx, _ in td_events)
        # 第二底分型（近30日内>=2个，且最新底分型确认根=今日 => 最新 p = i-1）
        if fractals is None:
            fractals = _bottom_fractals(h[:i + 1], l[:i + 1])
        recent_f = [p for p in fractals if i - 29 <= p <= i - 1]
        frac_hit = bool(recent_f) and max(recent_f) == i - 1 and len(recent_f) >= self.params['底分型最少次数']
        if not (td_hit or frac_hit):
            return None
        feats = []
        if td_hit:
            feats.append('九转')
        if frac_hit:
            feats.append('第二底分型')
        return {'vol_growth_pct': round(vol_growth * 100, 2), 'features': feats}

    def compute(self, code, history, benchmark_closes=None):
        if history is None or len(history.closes) < self.lookback_days:
            return None
        v = self._cond(history, len(history.closes) - 1, code)
        if v is None:
            return None
        return self.make_result(code, v['vol_growth_pct'], v,
                                '低位企稳: 放量%.2f%% 特征=%s' % (
                                    v['vol_growth_pct'], ','.join(v['features'])))

    def generate_signals(self, code, history, benchmark_closes=None):
        out = []
        n = len(history.closes)
        c = np.asarray(history.closes, dtype=float)
        h = np.asarray(history.highs, dtype=float)
        l = np.asarray(history.lows, dtype=float)
        td_events_all = _td_buy_events(c)
        fractals_all = _bottom_fractals(h, l)
        for i in range(self.lookback_days, n):
            td = [(idx, typ) for idx, typ in td_events_all if idx <= i]
            fr = [p for p in fractals_all if p <= i - 1]
            v = self._cond(history, i, code, td_events=td, fractals=fr)
            if v is None:
                continue
            out.append(StrategySignal(code=code, signal_date=str(history.dates[i]),
                                      signal_index=i, score=v['vol_growth_pct'], values=v))
        return out


class RefImmortalGuidance(_BaseRef):
    """仙人指路（KHunter ImmortalGuidanceStrategy）。"""
    name = 'ref_immortal_guidance'
    score_field = 'surge_pct'
    defaults = {'拟合优度下限': 0.5, '影线日冲高下限': 0.08, '上影长度比例下限': 0.04, '5日量比下限': 1.5}
    display_name = '参考·仙人指路(KHunter)'
    description = '近20日趋势向上(R²≥0.5) + 前1~3日出现长上影信号日(冲高≥8%、上影≥4%、量比≥1.5、多头均线) + 今日收盘≥上影线50%位置且收盘>MA5'
    lookback_days = 24

    def _cond(self, hist, i, mas=None):
        c, o, h, l, v, d = self.hist(hist)
        if i < 20:
            return None
        # 趋势：最近20根收盘的线性回归斜率/R²
        y = c[i - 19:i + 1]
        x = np.arange(len(y))
        slope = float(np.polyfit(x, y, 1)[0]) if len(y) > 1 else 0.0
        y_pred = np.polyval(np.polyfit(x, y, 1), x)
        ss_res = float(np.sum((y - y_pred) ** 2))
        ss_tot = float(np.sum((y - np.mean(y)) ** 2))
        r2 = 1.0 - ss_res / ss_tot if ss_tot > 0 else 0.0
        if not (slope > 0 and r2 >= self.params['拟合优度下限']):
            return None
        if mas is None:
            ma5, ma10, ma20 = _ma_all(c, 5), _ma_all(c, 10), _ma_all(c, 20)
        else:
            ma5, ma10, ma20 = mas
        if not (c[i] >= ma5[i]):
            return None
        if v[i] <= 0:
            return None
        for off in (1, 2, 3):
            j = i - off
            if j < 1:
                continue
            prev_close = c[j - 1]
            if prev_close <= 0:
                continue
            surge = (h[j] - prev_close) / prev_close
            if surge < self.params['影线日冲高下限']:
                continue
            up = h[j] - max(o[j], c[j])
            ratio = up / h[j] if h[j] > 0 else 0.0
            if ratio < self.params['上影长度比例下限']:
                continue
            vma5 = float(np.mean(v[max(0, j - 5):j]))
            if vma5 <= 0 or v[j] / vma5 < self.params['5日量比下限']:
                continue
            if not (ma5[j] > ma10[j] > ma20[j] > 0):
                continue
            half = (max(o[j], c[j]) + h[j]) / 2.0
            if np.any(c[j + 1:i] >= half):
                continue
            if c[i] >= half:
                return {'surge_pct': round(surge * 100, 2), 'upper_shadow': round(ratio * 100, 2),
                        'half_price': round(half, 3), 'days': off,
                        'trend_r2': round(r2, 3)}
        return None

    def compute(self, code, history, benchmark_closes=None):
        if history is None or len(history.closes) < self.lookback_days:
            return None
        v = self._cond(history, len(history.closes) - 1)
        if v is None:
            return None
        return self.make_result(code, v['surge_pct'], v,
                                '仙人指路: 信号日涨%.2f%% 上影%.2f%% 确认价%.2f R²%.2f' % (
                                    v['surge_pct'], v['upper_shadow'], v['half_price'], v['trend_r2']))

    def generate_signals(self, code, history, benchmark_closes=None):
        out = []
        n = len(history.closes)
        _c = np.asarray(history.closes, dtype=float)
        _mas = (_ma_all(_c, 5), _ma_all(_c, 10), _ma_all(_c, 20))
        for i in range(self.lookback_days, n):
            v = self._cond(history, i, _mas)
            if v is None:
                continue
            out.append(StrategySignal(code=code, signal_date=str(history.dates[i]),
                                      signal_index=i, score=v['surge_pct'], values=v))
        return out


class RefLeader(_BaseRef):
    """龙头策略（KHunter LeaderStrategy，近似版）。

    数据限制：本仓没有 tushare limit_list_d 的封板时间/换手率/流通市值，
    这里只用 K 线近似：严格第 2 板 + 量能温和放大 + 非开盘涨停 + 近10日无其他涨停。
    """
    name = 'ref_leader'
    score_field = 'vol_ratio'
    defaults = {'主板封板近似涨幅': 0.095, '今昨量比上限': 2.0, '排查前板窗口': 10}
    display_name = '参考·龙头(KHunter·近似)'
    description = '严格第2板(近似) + 昨量<今量≤昨量2倍 + 非一字板 + 近10日除昨日外无其他涨停（缺封板时间/换手/市值）'
    lookback_days = 14

    def _limit_pct(self, code):
        code = str(code).zfill(6)
        if code.startswith(('30', '68')):
            return 0.195
        if code.startswith(('43', '83', '87', '88', '920')):
            return 0.295
        return self.params['主板封板近似涨幅']

    def _limit_up(self, code, prev_close, close):
        if prev_close <= 0 or close <= 0:
            return False
        return close / prev_close - 1.0 >= self._limit_pct(code)

    def _cond(self, hist, i, code):
        c, o, h, l, v, d = self.hist(hist)
        if i < 12:
            return None
        # 今日涨停、昨日涨停、前日不涨停（严格第2板）
        if not self._limit_up(code, c[i - 1], c[i]):
            return None
        if not self._limit_up(code, c[i - 2], c[i - 1]):
            return None
        if i >= 3 and self._limit_up(code, c[i - 3], c[i - 2]):
            return None
        # 量能温和放大
        if v[i - 1] <= 0 or not (v[i - 1] < v[i] <= v[i - 1] * self.params['今昨量比上限']):
            return None
        # 非一字板/开盘涨停（open < 涨停价）
        limit_price = round(c[i - 1] * (1.0 + self._limit_pct(code) + 0.005), 3)
        if o[i] >= limit_price:
            return None
        # 近10日除昨日外无其他涨停
        for k in range(max(1, i - self.params['排查前板窗口']), i - 1):
            if self._limit_up(code, c[k - 1], c[k]):
                return None
        return {'vol_ratio': round(float(v[i] / v[i - 1]), 2),
                'limit_pct': round(self._limit_pct(code) * 100, 1)}

    def compute(self, code, history, benchmark_closes=None):
        if history is None or len(history.closes) < self.lookback_days:
            return None
        v = self._cond(history, len(history.closes) - 1, code)
        if v is None:
            return None
        return self.make_result(code, v['vol_ratio'], v,
                                '龙头(近似): 2板 量比%.2fx ↑%.1f%%' % (v['vol_ratio'], v['limit_pct']))

    def generate_signals(self, code, history, benchmark_closes=None):
        out = []
        n = len(history.closes)
        for i in range(self.lookback_days, n):
            v = self._cond(history, i, code)
            if v is None:
                continue
            out.append(StrategySignal(code=code, signal_date=str(history.dates[i]),
                                      signal_index=i, score=v['vol_ratio'], values=v))
        return out


REF_KHUNTER_STRATEGIES += [RefOversoldRebound, RefLowStabilize, RefImmortalGuidance, RefLeader]


def make_momentum_lookup(history_map, window: int = 20, limit: int = 200):
    """构造「全市场近N日动量倒数前M」查找器：(date_str) -> set(code)。带缓存。"""
    import bisect
    cache = {}

    def lookup(date):
        key = str(date)[:10]
        if key in cache:
            return cache[key]
        arr = []
        for code, h in history_map.items():
            ds = getattr(h, 'dates', None) or []
            idx = bisect.bisect_left(ds, key)
            if idx < len(ds) and str(ds[idx]) == key and idx >= window:
                c = h.closes
                base = float(c[idx - window])
                if base > 0:
                    arr.append((float(c[idx] / base - 1.0), code))
        arr.sort()
        res = {code for _, code in arr[:limit]}
        cache[key] = res
        return res

    return lookup
