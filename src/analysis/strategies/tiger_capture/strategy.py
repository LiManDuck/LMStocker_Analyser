"""Tiger 共用实时信号。保留旧版配置，供原冻结研究按版本重现。"""
from ..tiger_live import TigerBranch
from .config import TigerCaptureConfig


class TigerCaptureStrategy(TigerBranch):
    name = 'tiger_capture'
    display_name = 'Tiger · 底部双涨停'
    description = '首板放量，区间整理 10–100 个交易日后再封板'
    lookback_days = 162

    def __init__(self):
        super().__init__()
        self.config: TigerCaptureConfig = self._build_config()

    def _build_config(self) -> TigerCaptureConfig:
        return TigerCaptureConfig.from_dict(self.params or {})
