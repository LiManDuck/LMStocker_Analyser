"""通用扫描和历史回测的分时策略入口，只读本地分钟快照。"""
from ..base import Strategy, StrategyResult
from .config import OffensiveIntradayConfig


class OffensiveIntraday(Strategy):
    name = "offensive_intraday"
    display_name = "进攻型分时"
    description = "完整分钟窗口内的独立拉升、回落与趋势强度"
    lookback_days = 4

    def __init__(self):
        super().__init__()
        self.config = OffensiveIntradayConfig(**self.params)

    def generate_signals(self, code, history, benchmark_closes=None):
        from ...research_signals import active_versions, events
        from src.data.observations import database, minute_series
        with database() as db:
            minutes = minute_series(db, code, history.dates[-1])
        return events(self.name,active_versions([self.name])[self.name],code,history,minutes=minutes)

    def compute(self, code, history, benchmark_closes=None):
        from ...research_signals import describe
        matches = self.generate_signals(code, history)
        if matches and matches[-1].signal_date == history.dates[-1]:
            s = matches[-1]
            return StrategyResult(code, s.score, s.values, describe(self.name, s.values))
        return None
