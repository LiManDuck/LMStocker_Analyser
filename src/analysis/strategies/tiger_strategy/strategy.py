#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""tiger 策略 —— Strategy 接口适配层（开发任务2 阶段2 子任务3）。

将 signal.find_signals 包装为 base.Strategy 子类，供 registry 实时选股/邮件报告与
通用回测 pipeline 复用。参数注入支持两种键名：
  - 阶段2 新键：直接对应 TigerConfig 字段（first_change_pct/volume_avg_days/...）
  - 阶段1 legacy 键：price_change_pct/lookback_days/volume_mult/retest_volume_mult/
    volume_avg_days/bottom_*/washout_enabled/washout_min_drawdown_pct/recent_days
    （供 tune_taiger.py 阶段1 标定脚本沿用，保持历史结果可复现）

策略 name 由 'taiger_strategy' 重命名为 'tiger_strategy'（对齐阶段2 spec 的文件夹/语义）。
"""
from typing import Optional, List
import numpy as np

from ..base import Strategy, StrategyResult, StrategySignal
from .config import TigerConfig
from .signal import find_signals


# 阶段1 legacy 默认值（与旧 taiger_strategy.py 顶部常量一致，保持 live 行为可复现）
_LEGACY_DEFAULTS = dict(
    first_change_pct=6.0, volume_avg_days=5, volume_mult=1.2,
    breakout_above_avg=False, max_interval_days=20, retest_volume_mult=1.0,
    breakout_high=True, washout_enabled=True, washout_mode='depth',
    washout_min_drawdown_pct=-3.0, bottom_enabled=True,
    bottom_lookback=60, bottom_quantile=0.6, recent_days=3,
)

# legacy 键名 → TigerConfig 字段名
_LEGACY_ALIASES = {
    'price_change_pct': 'first_change_pct',
    'lookback_days': 'max_interval_days',
    'retest_volume_mult': 'retest_volume_mult',
    'volume_mult': 'volume_mult',
    'volume_avg_days': 'volume_avg_days',
    'bottom_enabled': 'bottom_enabled',
    'bottom_quantile': 'bottom_quantile',
    'bottom_lookback': 'bottom_lookback',
    'washout_enabled': 'washout_enabled',
    'washout_min_drawdown_pct': 'washout_min_drawdown_pct',
    'recent_days': 'recent_days',
}
_LEGACY_KEYS = set(_LEGACY_ALIASES.keys())
# 仅这两个是"legacy 专属"键名(阶段2 已重命名为 first_change_pct/max_interval_days)；
# 其余 _LEGACY_ALIASES 键名与阶段2 字段同名，stage2 overlay 含它们不应误判为 legacy
# (否则 legacy 路径只拷贝别名键，会漏掉 min_avg_turnover 等阶段2 新字段)。
_LEGACY_ONLY_KEYS = {'price_change_pct', 'lookback_days'}


class TigerStrategy(Strategy):
    name = 'tiger_strategy'
    display_name = 'tiger策略(二次放量大涨突破)'
    description = '底部放量大涨→洗盘不破首日开盘→二次放量突破首日高点(次日开盘买入)'
    lookback_days = 60

    def __init__(self):
        super().__init__()
        self.config: TigerConfig = self._build_config()

    def _build_config(self) -> TigerConfig:
        p = self.params or {}
        # 检测是否为阶段1 legacy 参数集（仅看 legacy 专属键名）
        if any(k in p for k in _LEGACY_ONLY_KEYS):
            cfg = dict(_LEGACY_DEFAULTS)
            for legacy_key, field_name in _LEGACY_ALIASES.items():
                if legacy_key in p:
                    cfg[field_name] = p[legacy_key]
            return TigerConfig(**cfg)
        # 阶段2 新键：直接构造（忽略未知键）
        return TigerConfig.from_dict(p)

    # ---------- 实时打分 ----------
    def compute(self, code: str, history,
                benchmark_closes: Optional[np.ndarray] = None) -> Optional[StrategyResult]:
        signals = find_signals(code, history, self.config, restrict_recent=True)
        if not signals:
            return None
        best = max(signals, key=lambda s: s.score)
        v = best.values
        return StrategyResult(
            code=code,
            score=best.score,
            values=v,
            detail=(f"tiger: B日{best.signal_date} 量比{best.score:.2f}x "
                    f"A日{v.get('a_date')} A收{v.get('a_close'):.2f}")
        )

    # ---------- 回测信号枚举 ----------
    def generate_signals(self, code: str, history,
                         benchmark_closes: Optional[np.ndarray] = None) -> List[StrategySignal]:
        return find_signals(code, history, self.config, restrict_recent=False)


# 向后兼容旧类名（registry/tune_taiger 等历史引用可平滑迁移）
TaigerStrategy = TigerStrategy
