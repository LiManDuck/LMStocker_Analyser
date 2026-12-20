"""Tiger 两个策略键共享同一套日更与回测信号入口。"""
from .base import Strategy, StrategyResult


class TigerBranch(Strategy):
    def generate_signals(self, code, history, benchmark_closes=None):
        from ..research_signals import active_versions, events
        return events(self.name, active_versions([self.name])[self.name], code, history, benchmark_closes)

    def compute(self, code, history, benchmark_closes=None):
        from ..research_signals import describe
        signals = self.generate_signals(code, history, benchmark_closes)
        if not signals or signals[-1].signal_date != history.dates[-1]:
            return None
        s = signals[-1]
        return StrategyResult(code, s.score, s.values, describe(self.name, s.values))
