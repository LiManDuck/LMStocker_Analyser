"""主板研究和日更共同使用的可复现信号版本。"""
import json
from pathlib import Path
from dataclasses import asdict, dataclass, field, replace
from functools import partial

import numpy as np

from .strategies.base import StrategySignal
from .factor_spec import SCORES, heat_spec
from .front_rank import BASE, TRAIT, EXPERIMENTS, rerank
from .strategies.bottom_volume_board.signal import find_signals as bottom
from .strategies.conditional_strength import ActiveConfig, BalancedConfig, activity_score, conditional_signals
from .strategies.market_regime_strategy.signal import evaluate_day
from .strategies.offensive_intraday.signal import find_signals as pulse
from .strategies.registry import get_strategy
from .strategies.tiger_capture.signal import find_signals as capture
from .strategies.tiger_strategy.signal import find_signals as tiger
from .strategies.trailroad_strategy.signal import find_signals as railroad
from .strategies.weak_to_strong.signal import find_signals as weak
from .strategies.weak_to_strong.signal import limit_up_pct_for_code

CAP = "tiger_capture"
TIGER = "tiger_strategy"
RAIL = "railroad_strategy"
REGIME = "market_regime_strategy"
BOTTOM = "bottom_volume_board"
WEAK = "weak_to_strong"
PULSE = "offensive_intraday"
REBOUND = "index_rebound"
SURGE = 'bottom_surge'
RALLY = 'volume_rally'
MINUTE_KEYS = (PULSE, REBOUND, SURGE, RALLY)
PROB = "conditional_strength"


@dataclass(frozen=True)
class Variant:
    tag: str
    note: str
    params: dict = field(default_factory=dict)
    style: str = "raw"
    cooldown: int = 1

    def config(self, key):
        if self.style == 'tiger':
            from .tiger import PARAMS
            from copy import deepcopy
            return deepcopy(PARAMS[self.tag])
        if self.style=='short':
            from .strategies.offensive_intraday.short import CONFIGS
            return CONFIGS[self.tag]
        base = get_strategy(key).config
        if self.style == 'balanced':
            base = BalancedConfig(**asdict(base))
        if self.style == 'active':
            base = ActiveConfig(**asdict(base))
        return replace(base, **self.params)


VARIANTS = {
    RALLY: [
        Variant('V1','1–5 分钟上涨 ≥3%，均量 ≥此前 20 分钟的 2 倍，黄线抬升后回撤 <1%，自首根拉升分钟收盘起始终站上黄线',
                dict(gain_pct=3.,strict_gain=False)),
        Variant('V2','1–5 分钟涨幅严格大于 4.5%，均量 ≥此前 20 分钟的 2 倍，黄线抬升后回撤 <1%，自首根拉升分钟收盘起始终站上黄线'),
    ],
    SURGE: [Variant('M1','昨收距前60日低点≤25%，量≥前30日最大量2.5倍，一分钟角度>80°，单位为0.2个百分点/分')],
    CAP: [
        Variant("v4", "双板间隔 10–90 日，B/A 量 ≥ 1.5，破位容差 2%"),
        Variant("v5a", "量比 ≥ 1.0，按缩量整理与回踩支撑排序", dict(retest_volume_mult=1.), "support"),
        Variant("v5b", "间隔 ≥ 7 日，量比 ≥ 1.2，按回踩支撑排序",
                dict(min_interval_days=7, retest_volume_mult=1.2), "support"),
        Variant("v5c", "破位容差 1%，横盘振幅 ≤ 10%，按支撑排序",
                dict(break_tolerance_pct=1., sideways_range_pct=10.), "support"),
    ],
    TIGER: [
        Variant("v2", "6% 双阳，40 日均量，洗盘 ≥ 3%，前 20 日均额 ≥ 3 亿"),
        Variant("v3a", "60 日均量，按低位、缩量和收盘强度排序", dict(volume_avg_days=60), "support"),
        Variant("v3b", "均额放宽至 1 亿，B/A 量 ≥ 1.2", dict(min_avg_turnover=1e8, retest_volume_mult=1.2), "support"),
        Variant("v3c", "取消绝对金额门槛，保留底部与洗盘", dict(min_avg_turnover=0.), "support"),
    ],
    RAIL: [
        Variant("v2", "双 RPS > 185，回撤 ≤ 25%，8 日去重"),
        Variant("v3a", "RPS > 185，回撤 ≤ 15%，偏好贴近 MA20", dict(max_drawdown_20d=.15), "rail"),
        Variant("v3b", "RPS > 190，距年高 ≤ 15%，10 日去重",
                dict(rps_sum_min=190., close_to_250d_high_min=.85, signal_dedup_bars=10), "rail"),
        Variant("v3c", "RPS > 180，控制乖离，回撤 ≤ 20%", dict(rps_sum_min=180., max_drawdown_20d=.2), "rail"),
    ],
    REGIME: [
        Variant("v2", "多窗口强度 > 25，首次越线，20 日去重"),
        Variant("v3a", "强度 > 10，20 日涨幅 ≤ 25%，偏好温和超额", dict(signal_threshold=10.), "moderate"),
        Variant("v3b", "强度 > 8，20 日涨幅 ≤ 25%，偏好温和超额", dict(signal_threshold=8.), "moderate"),
        Variant("v3c", "强度 > 15，20 日涨幅 ≤ 25%，偏好温和超额", dict(signal_threshold=15.), "moderate"),
    ],
    BOTTOM: [
        Variant("v2", "首板量 ≥ 3 倍，维持 ≥ 1 倍，同股 10 日去重", cooldown=10),
        Variant("v3a", "位置 ≤ 60%，后续量 ≥ 1.2 倍，观察低点抬升",
                dict(bottom_pos_max=.6, vol_sustain=1.2, min_days_after=5), "base", 10),
        Variant("v3b", "位置 ≤ 70%，首板量 ≥ 2.5 倍，低点抬升",
                dict(bottom_pos_max=.7, vol_mult=2.5, min_days_after=5), "base", 10),
        Variant("v3c", "首板量 ≥ 4 倍，低点抬升，整理 5–15 日",
                dict(vol_mult=4., min_days_after=5, max_days_after=15), "base", 10),
    ],
    WEAK: [
        Variant("v3", "昨阴、近板、今高开 ≥ 1%，不设量门槛", dict(volume_mode="gap")),
        Variant("v4a", "昨量 ≥ 前 5 日均量 1.5 倍，高开 1–4%，近 10 日 ≤ 3 板", {}, "gap"),
        Variant("v4b", "昨量 ≥ 1.2 倍，高开 1–4%，近 10 日 ≤ 3 板", dict(vol_ratio=1.2), "gap"),
        Variant("v4c", "昨量 ≥ 1.5 倍，高开 1.5–4%，近 10 日 ≤ 3 板", dict(open_up_pct=1.5), "gap"),
        Variant("auction", "腾讯 09:30 首笔量代理 ≥ 1.5 倍，至少 2 天历史，独立观察", dict(volume_mode="auction"), "auction"),
    ],
    PULSE: [
        Variant("v3", "连续 3 个完整交易日，至少 2 次独立脉冲，排除窗口涨停"),
        Variant("v4a", "脉冲涨幅 > 1.2%，至少 3 次", dict(pulse_min_pct=1.2, min_pulses=3)),
        Variant("v4b", "量比 > 3，至少 2 次独立脉冲", dict(pulse_vol_mult=3.)),
        Variant("v4c", "2 日窗口，至少 2 次独立脉冲", dict(window_days=2)),
        Variant("v5a", "三日最少三次独立脉冲，分钟缺口重置", dict(min_pulses=3,strict_clock=True)),
        Variant("v5b", "v5a 要求末日至少一次，末日强度占 50%",
                dict(min_pulses=3,min_last_pulses=1,last_weight=.5,strict_clock=True)),
        Variant("v5c", "v5b 要求至少两日进攻，末日权重 65%，收盘保留末次拉升一半",
                dict(min_pulses=3,min_last_pulses=1,min_active_days=2,last_weight=.65,close_retention=.5,strict_clock=True)),
        Variant("v5d", "v5c 提高至四次且末日两次，末日权重 75%",
                dict(min_pulses=4,min_last_pulses=2,min_active_days=2,last_weight=.75,close_retention=.5,strict_clock=True)),
    ],
    REBOUND: [
        Variant("B1", "五分钟加速跌，确认止跌两分钟，随后四分钟拉升至少 0.9%"),
        Variant("B2", "缩紧抗跌幅度与抢跑上限，排除煤炭并要求相对强度",
                dict(max_loss=.30,max_early_gain=.35,excess=.65,exclude_coal=True)),
        Variant("B3", "B2 要求更深急跌、拉升至少 1.2%、斜率每分钟 0.24 个百分点且放量",
                dict(max_loss=.30,max_early_gain=.35,excess=.65,exclude_coal=True,
                     drop=.22,rise=1.2,slope=.24,volume_ratio=1.4)),
    ],
    PROB: [
        Variant("v1", "120 日，三态调和均值 ≥ 50，单项 ≥ 35"),
        Variant("v2a", "80 日，均值 ≥ 50，单项 ≥ 40", dict(window=80, floor=40., min_count=7)),
        Variant("v2b", "120 日，均值 ≥ 52，单项 ≥ 40", dict(threshold=52., floor=40.)),
        Variant("v2c", "180 日，均值 ≥ 50，单项 ≥ 40", dict(window=180, floor=40., min_count=15)),
    ],
}


# 第二轮假设先登记再观察早期复核段。所有量价特征以信号决策时点为界。
for key, params, days in (
    (CAP, dict(retest_volume_mult=1.), 1),
    (TIGER, dict(min_avg_turnover=1e8), 1),
    (RAIL, dict(max_drawdown_20d=.15), 1),
    (REGIME, dict(signal_threshold=8.), 1),
    (BOTTOM, dict(min_days_after=5, bottom_pos_max=.7, vol_mult=2.5), 10),
    (WEAK, dict(volume_mode="gap"), 1),
    (PROB, dict(threshold=49., floor=40.), 1),
):
    VARIANTS[key].extend([
        Variant("R2a", "抑制过热，按 20 日涨幅、当日量比与波动排序", params, "cool", days),
        Variant("R2b", "回落确认，进一步限制 5 日涨幅及放量", params, "reset", days),
    ])


# 另开批次，保留 R2a 原始候选门槛和冷却。活动过滤不改变旧版评分。
VARIANTS[PROB].append(Variant('C1', 'R2a 排序，60/120 日箱宽 ≥30/40%，20 日振幅中位 ≥3%，收涨 ≥3% 至少两天',
                              dict(threshold=49., floor=40.), 'active'))


VARIANTS[PROB].append(Variant('V1', 'R2a 排序，60/120 日箱宽 ≥25/35%，20 日振幅中位 ≥2.5%，收涨 ≥3% 至少一天，波动率 ≤3.5%',
                              dict(threshold=49., floor=40., box60_min=25., box120_min=35.,
                                   median_range_min=2.5, rally_days_min=1), 'balanced'))


# 九阳股份案例触发的事后假设，逐级只改变一个限制，保留 v4 作为独立对照。
_close_test = dict(count_close_only=True)
_range_test = dict(**_close_test, sideways_range_pct=15.)
_volume_test = dict(**_range_test, retest_volume_mult=2/3)
VARIANTS[CAP].extend([
    Variant("R3a", "仅用收盘判定整理期越线次数，盘中最高价上限仍保留", _close_test),
    Variant("R3b", "R3a 的首板前 20 日振幅上限放宽至 15%", _range_test),
    Variant("R3c", "R3b 的 B/A 量比下限降至 2/3，保留 B 涨幅排名", _volume_test),
    Variant("R3d", "R3c 要求整理期缩量且 B 收盘突破 A 高点", dict(**_volume_test, confirm_breakout=True)),
    Variant("R3e", "R3d 改用缩量、支撑、收盘位置和涨幅排序",
            dict(**_volume_test, confirm_breakout=True), "support"),
])


for key, parent in BASE.items():
    original = next(v for v in VARIANTS[key] if v.tag == parent)
    VARIANTS[key].extend(replace(original,tag=tag,style='rank',note=f"{parent} · {TRAIT[key]} · {note}")
                         for tag,note in EXPERIMENTS.items())


def heat_score(key, s, h, strict):
    i = s.signal_index - int(key == WEAK)
    if i < 60:
        return None
    c = h.closes
    r5, r20, r60 = [float(c[i]/c[i-w]-1) for w in (5, 20, 60)]
    volatility = float(np.std(c[i-19:i+1]/c[i-20:i]-1))
    volume = float(h.volumes[i]/max(1., h.volumes[i-20:i].mean()))
    # 双虎以放量突破为必要形态，限制 B/A 量比，不对 B 日施加缩量要求。
    breakout = key in (TIGER, CAP)
    ratio = s.values["vol_ratio"] if breakout else volume
    p = heat_spec(key, strict)
    max_rise = p['二十日涨幅上限']
    if r20 > max_rise or r60 > p['六十日涨幅上限'] or ratio > p['量比上限']:
        return None
    if p['五日涨幅上限'] is not None and r5 > p['五日涨幅上限']:
        return None
    if key == WEAK and (s.values["limit_up_10d"] > p['近十日板数上限'] or s.values["open_up_pct"] > p['高开上限百分数']):
        return None
    if key == BOTTOM:
        window = h.lows[s.values["board_index"]+1:i+1]
        if min(window[-2:]) <= min(window[:len(window)//2]):
            return None
    # 比例均有界。分数只用于同一形态内部排序。
    def unit(x):
        return min(1., max(0., float(x)))
    fit = {PROB: (s.score-45)/12, RAIL: (s.score-180)/20,
           REGIME: s.score/16, WEAK: 1-abs(s.values.get("open_up_pct", 2)-2)/3,
           BOTTOM: s.values.get("sustain_ratio", 0)/3}.get(key, .5)
    s.values.update(r5=round(100*r5, 2), r20=round(100*r20, 2), r60=round(100*r60, 2),
                    vol20=round(volume, 2), sigma20=round(100*volatility, 2), shape_score=s.score)
    return (p['形态']*unit(fit) + p['二十日涨幅']*unit(1-r20/max_rise) + p['量比']*unit(1.5-ratio/1.5)
            + p['五日涨幅']*unit(1-r5/.2) + p['波动']*unit(1-volatility/.065))


def regime_events(code, h, bench, cfg):
    """向量化筛掉不过线的日期，用原函数复核边界并输出相同字段。"""
    if bench is None or len(bench) != len(h.dates) or len(h.dates) <= cfg.min_history_days:
        return []
    if not (cfg.down_weight == cfg.up_weight == cfg.sideways_weight == 1.
            and cfg.require_strong and cfg.entry_mode == "cross" and cfg.windows):
        from .strategies.market_regime_strategy.signal import find_entry_signals
        return find_entry_signals(code, h, cfg, bench)
    data = np.zeros(len(bench))
    for w in cfg.windows:
        with np.errstate(divide="ignore", invalid="ignore"):
            sr = h.closes[w:] / h.closes[:-w] - 1
            mr = bench[w:] / bench[:-w] - 1
        data[w:] += np.where(np.abs(mr * 100) >= cfg.regime_threshold_pct, sr - mr, sr)
    threshold = cfg.signal_threshold * len(cfg.windows) / 100
    previous = last = -999
    result = []
    for i in np.flatnonzero(data > threshold - 1e-10):
        if i < cfg.min_history_days:
            continue
        score, values = evaluate_day(h.closes, bench, i, cfg)
        if score is None or score <= cfg.signal_threshold or not values["is_strong"]:
            continue
        if i > previous + 1 and i - last >= cfg.dedup_days:
            last = i
            result.append(StrategySignal(code, h.dates[i], int(i), float(score), values))
        previous = i
    return result


def intraday_events(code, h, minutes, cfg):
    if not minutes:
        return []
    index = {d: i for i, d in enumerate(h.dates)}
    result = []
    for s in pulse(code, minutes, cfg):
        i = index.get(s.signal_date)
        if i is None or i < cfg.window_days:
            continue
        if s.values["window_dates"].split(",") != h.dates[i-cfg.window_days+1:i+1]:
            continue
        cs = h.closes[i-cfg.window_days:i+1]
        if cfg.price_max and cs[-1] >= cfg.price_max:
            continue
        if cfg.exclude_limitup_in_window and np.any(cs[1:] / cs[:-1] >= 1 + limit_up_pct_for_code(code)/100):
            continue
        result.append(replace(s, signal_index=i))
    return result


def quality(signal, h, style):
    p = SCORES.get(style)
    v, i = signal.values, signal.signal_index
    c = h.closes[i]
    def unit(x):
        return min(1., max(0., float(x)))
    if style == "support":
        a = int(v["a_index"])
        contraction = h.volumes[a+1:i].mean() / max(1, h.volumes[a])
        support = h.lows[a+1:i].min() / h.opens[a]
        strength = (c - h.lows[i]) / max(.01, h.highs[i] - h.lows[i])
        rise = c / h.closes[max(0, i-20)] - 1
        v.update(contraction=round(float(contraction), 3), support=round(float(support), 3))
        return p['缩量']*unit(1.3-contraction) + p['支撑']*unit((support-.97)*12) + p['收盘位置']*unit(strength) + p['二十日涨幅']*unit(1-rise*3)
    if style == "rail":
        distance = c / v["ma20"] - 1
        v["ma20_gap"] = round(float(distance)*100, 2)
        if distance > p['均线乖离上限']:
            return None
        return p['RPS']*unit((v["rps_sum"]-180)/20) + p['贴线']*unit(1-distance/p['均线乖离上限']) + p['回撤']*unit(1-v["max_drawdown_20d"]/25)
    if style == "moderate":
        rise = c / h.closes[i-20] - 1
        v["rise20"] = round(float(rise)*100, 2)
        if rise > p['二十日涨幅上限']:
            return None
        return p['原始强度']*unit(signal.score/20) + p['二十日涨幅']*unit(1-rise/p['二十日涨幅上限']) + p['五日涨幅']*unit(1-abs(c/h.closes[i-5]-1)/.15)
    if style == "base":
        lows = h.lows[v["board_index"]+1:i+1]
        mid = len(lows)//2
        lift = lows[mid:].min() / lows[:mid].min() - 1
        if p['要求抬升'] and lift <= 0:
            return None
        v["lift"] = round(float(lift)*100, 2)
        return p['低点抬升']*unit(lift/.06) + p['维持量']*unit(v["sustain_ratio"]/3) + p['底部位置']*(1-v["bottom_pos"])
    if style in ("gap", "auction"):
        if style == "gap" and (v["open_up_pct"] > p['高开上限百分数'] or v["limit_up_10d"] > p['近十日板数上限']):
            return None
        return weak_score(v["open_up_pct"], v["limit_up_10d"], v["vol_ratio"], style)
    return signal.score


def weak_score(gap, boards, ratio, style='auction'):
    p = SCORES[style]
    return round(p['高开']*max(0, 1-abs(gap-2)/3) + p['量比']*min(1, ratio/3) + p['板数']/max(1, boards), 3)


def events(key, version, code, h, bench=None, lookup=None, minutes=None, auction=None, legs=None, calendar=None):
    if version.style == "tiger":
        from .tiger import find_signals
        return find_signals(key, code, h, calendar=calendar, version=version.tag)
    if version.style=='rank':
        parent = next(v for v in VARIANTS[key] if v.tag == BASE[key])
        rows = events(key,parent,code,h,bench,lookup,minutes,auction,legs)
        return [r for s in rows if (r:=rerank(key,version.tag,s,h,bench)) is not None]
    if key == PULSE and version.style=='short':
        from .strategies.offensive_intraday.short import signals
        return signals(code,h,minutes,version.tag)
    cfg = version.config(key)
    if key == RALLY:
        from .strategies.volume_rally import signals
        return signals(code,h,minutes,cfg)
    if key == SURGE:
        from .strategies.bottom_surge import signals
        return signals(code,h,minutes,cfg)
    if key == PULSE:
        return intraday_events(code, h, minutes, cfg)
    if key == REBOUND:
        from .strategies.index_rebound import candidates as rebound
        return rebound(code, h, minutes, legs, cfg)
    detect = {PROB: lambda c, history, config: conditional_signals(c, history, bench, config),
              CAP: capture, TIGER: tiger, BOTTOM: bottom,
              RAIL: partial(railroad, rps_lookup=lookup),
              WEAK: partial(weak, auction=auction),
              REGIME: lambda c, history, config: regime_events(c, history, bench, config)}[key]
    if key == RAIL and lookup is None:
        raise ValueError("火车轨缺少主板截面排名")
    candidates = detect(code, h, cfg)
    if key == BOTTOM:
        # 同日多个首板只保留最近锚点。
        candidates = sorted({s.signal_index: s for s in candidates}.values(), key=lambda s: s.signal_index)
    result = []
    last = -version.cooldown
    for s in candidates:
        i = s.signal_index
        if i - last < version.cooldown or h.volumes[i if key != WEAK else i-1] <= 0:
            continue
        if version.style in ("cool", "reset", "active", "balanced"):
            score = heat_score(key, s, h, version.style == "reset")
            if score is not None and version.style in ("active", "balanced"):
                score = activity_score(s, h, cfg, score)
        else:
            score = quality(s, h, version.style)
        if score is None or not np.isfinite(score):
            continue
        last = i
        result.append(replace(s, score=round(float(score), 4)))
    return result


def local_events(strategy, version, code, history, benchmark, recent=False, calendar=None):
    """通用回测和扫描入口。仅分时和竞价量版本需要额外数据。"""
    minutes = auction = legs = None
    key = strategy.name
    if key in MINUTE_KEYS or (key == WEAK and version.tag == "auction"):
        from src.data.observations import database, minute_series
        with database() as db:
            if key == REBOUND:
                from .strategies.index_rebound import index_context
                legs = index_context(db, history.dates[-1])
            if key in MINUTE_KEYS:
                minutes = minute_series(db, code, history.dates[-1], 5 if recent else None)
            else:
                auction = dict(db.execute("SELECT day,volume FROM auction WHERE code=?", (code,)))
    if key == RALLY:
        from .strategies.volume_rally import series
        minutes=series(code,history,minutes,history.dates[-1:] if recent else history.dates)
    return events(key, version, code, history, benchmark, getattr(strategy, "_rps_lookup", None),
                  minutes, auction, legs, calendar=calendar)


def active_versions(keys):
    config = Path(__file__).resolve().parents[2]/"config"/"research.json"
    configured = json.loads(config.read_text())["versions"]
    from .strategies.offensive_intraday.short import TESTS
    selected = {}
    for k in keys:
        if k not in VARIANTS:
            continue
        tag = configured[k]
        if k in (CAP, TIGER) and tag in ('J1', 'E1', 'J2', 'E2', 'J3'):
            from .tiger import VERSION_KEYS, NOTE_BY_TAG
            if VERSION_KEYS.get(tag)!=k:
                raise ValueError(f"Tiger 分支与版本不匹配 {k} {tag}")
            selected[k] = Variant(tag, NOTE_BY_TAG[tag], style='tiger')
        elif k == PULSE and tag in TESTS:
            selected[k] = Variant(tag, TESTS[tag][0], style='short')
        else:
            selected[k] = next(v for v in VARIANTS[k] if v.tag == tag)
    return selected


def describe(key, v):
    if key == PROB:
        detail = (f"箱宽 60/120 日 {v['box60']:.1f}%/{v['box120']:.1f}% · "
                  f"20 日振幅中位 {v['median_range20']:.1f}% · 收涨 ≥3% 共 {v['rally_days20']} 天 · "
                  if 'box60' in v else '')
        return detail + " · ".join(f"{label} {v[k]:.1f}%（{v[k+'_n']} 日）"
                          for k, label in (("resist","抗跌"),("attack","横盘进攻"),("follow","跟涨")))
    if key in (TIGER, CAP) and "target" in v:
        action = '二板确认' if key == CAP else f"首次触及 {v['trigger_price']:.2f}"
        if key == CAP and v.get('b_vol_ratio') is not None:
            action += f" · 二板量 {v['b_vol_ratio']:.2f} 倍 · 盘中最大涨幅 {v['max_intraday_pct']:.2f}%"
        if key == TIGER and v.get('amplitude_pct') is not None:
            action += f" · 振幅均值 {v['amplitude_pct']:.2f}% · 上下影各 {v['upper_days']}/{v['lower_days']} 日"
        record = ' · 60 日天量' if v.get('volume_record') else ''
        return (f"首板 {v['a_date']} · 量比 {v['vol_ratio']:.2f} 倍{record} · "
                f"整理 {int(v['interval'])} 日 · {action} · 首板收盘 × 2 参考 {v['target']:.2f}")
    if key in (TIGER, CAP):
        return f"A 日 {v['a_date']} · B/A 量 {v['vol_ratio']:.2f} 倍 · B 涨幅 {v['b_change']:.2f}%"
    if key == RAIL:
        return f"RPS {v['rps120']} / {v['rps250']} · 20 日回撤 {v['max_drawdown_20d']}% · MA20 {v['ma20']:.2f}"
    if key == BOTTOM:
        return f"首板 {v['board_date']} · 爆量 {v['vol_ratio']} 倍 · 维持 {v['sustain_ratio']} 倍 · 整理 {v['days_after']} 日"
    if key == REGIME:
        return f"均超额 {v['avg_excess_pct']:+.2f}% · {v['detail']}"
    if key == WEAK:
        label = "首笔量" if v["volume_mode"] == "auction" else "昨量"
        return f"高开 {v['open_up_pct']:.2f}% · {label} {v['vol_ratio']} 倍 · 10 日 {v['limit_up_10d']} 板"
    if key == REBOUND:
        return (f"指数 {v['fall_start']}–{v['trough']} 跌 {v['index_drop']}%，个股 {v['stock_hold']:+.2f}% · "
                f"{v['confirm']} 止跌确认 · {v['attack']}–{v['finish']} 拉升 {v['attack_gain']}% · "
                f"斜率 {v['attack_slope']}%/分 · 量比 {v['attack_volume']}")
    if key == RALLY:
        clock=lambda t:t[:2]+':'+t[2:]
        gain=str(v['gain']) if 4.5<v['gain']<4.505 else f"{v['gain']:.2f}"
        return (f"{clock(v['base_time'])}–{clock(v['finish'])} +{gain}% · {v['ratio']:.2f} 倍量 · "
                f"黄线上移 {v['yellow_gain']:.2f}% · 最大回撤 {v['yellow_draw']:.3f}%")
    if key == SURGE:
        return (f"前 {v['volume_days']} 日最大量的 {v['peak_multiple']:.2f} 倍 · "
                f"{v['attack']}–{v['finish']} 拉升 {v['minute_gain']:.2f}% · {v['angle']:.2f}°")
    if key == PULSE and v.get('wave_days'):
        valid=[(d,w) for d,waves in v['wave_days'].items() for w in waves if not w['rejected']]
        d,w=max(valid,key=lambda item:item[1]['score'])
        return (f"今日 {v['last_cnt']} 波 · 最强 {d[5:]} {w['end'][:2]}:{w['end'][2:]} "
                f"+{w['gain']:.2f}% · 整段量 {w['ratio']:.2f} 倍 · 波后回吐 {w['after']:.0%} · 换手 {v['turnover']:.2f}%")
    if key == PULSE and 'pair_gap' in v:
        return (f"当日 {v['last_cnt']} 次 · {v['pair_start']}–{v['pair_end']} 间隔 {v['pair_gap']} 分钟 · "
                f"双脉冲较弱一次 {v['pair_strength']:.2f}% · 强度 {v['last_force']:.1f} · 换手 {v['turnover']:.2f}%")
    if key == PULSE and 'turnover' in v:
        return (f"近三日 {v['prior_cnt']} / {v['prev_cnt']} / {v['last_cnt']} 次 · "
                f"强度 {v['prev_force']:.1f} → {v['last_force']:.1f} · 流通 {v['float_cap']:.1f} 亿 · "
                f"换手 {v['turnover']:.2f}%（股本 {v['float_asof']}）· 前置量 {v['warm5']:.2f} 倍")
    if key == PULSE:
        return f"{v['cnt']} 次脉冲 · 末日 {v['last_cnt']} 次 / {v['last_score']:.1f} 分 · 最大拉升 {v['max_zf']}% · 回落 {v['pullback']}% · 窗口 {v['zf_3d']:+.2f}%"
    return ""
