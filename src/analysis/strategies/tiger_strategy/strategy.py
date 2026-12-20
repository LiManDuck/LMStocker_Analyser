"""Tiger 共用实时信号。保留旧版配置，供原冻结研究按版本重现。"""
from ..tiger_live import TigerBranch
from .config import TigerConfig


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


class TigerStrategy(TigerBranch):
    name = 'tiger_strategy'
    display_name = 'Tiger · 底部震荡向上'
    description = '底部放量首板后守低，首次冲至首板最高价的 110%'
    lookback_days = 162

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


TaigerStrategy = TigerStrategy
