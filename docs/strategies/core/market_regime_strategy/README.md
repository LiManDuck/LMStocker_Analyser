# 大盘阶段分析

[总表](../../README.md) · 本项目主策略 · [算法](../../../../src/analysis/strategies/market_regime_strategy/signal.py) · [评分实现](../../../../src/analysis/research_signals.py) · [页面](https://tocker-front.limanduck.workers.dev/#/market_regime_strategy/study)

## 信号和评分

指数 5、10、15、30 日涨幅按正负 2% 分状态。下跌和上涨看超额，横盘看绝对表现。要求当期存在的状态通过相应条件，按均分首次越线触发，20 日去重。状态来自重叠窗口，不能视为四份独立证据。

## 早期原件

旧 v1 测试强度 8 和止损退出。v2 提高至 25，改为固定观察 20 日，同时检查扩大样本后的信号密度。旧参数与退出方式一起变化，不能把改善归于单一阈值。

这些是当时的实跑文件，原股票池可能包含现已排除的品种。原件只说明版本来源，不参与主板排名或晋级。

| 旧样本标记 | 实验报告 | 原股票数 | 参数与统计 |
|---|---|---:|---|
| csi300 | [v1](../../../../src/analysis/strategies/market_regime_strategy/recall_answer/csi300__market_regime_v1/v1_回测报告.md) | 280 | [原始统计](../../../../src/analysis/strategies/market_regime_strategy/recall_answer/csi300__market_regime_v1/stats.json) |
| a_share | [v2](../../../../src/analysis/strategies/market_regime_strategy/recall_answer/a_share__market_regime_v2/v2_回测报告.md) | 5206 | [原始统计](../../../../src/analysis/strategies/market_regime_strategy/recall_answer/a_share__market_regime_v2/stats.json) |
| csi300 | [v2](../../../../src/analysis/strategies/market_regime_strategy/recall_answer/csi300__market_regime_v2/v2_回测报告.md) | 280 | [原始统计](../../../../src/analysis/strategies/market_regime_strategy/recall_answer/csi300__market_regime_v2/stats.json) |

## 变化历史

本轮研究目的为调低过于稀疏的触发线，再用涨幅与乖离过滤过热。表中验证和复查为前三 5 日胜率 / 收益中位数，单位 %。点版本看榜首、分档区间和其他期限。

| 实跑版本 | 修改逻辑 | 验证 | 复查 | 采用情况 |
|---|---|---:|---:|---|
| [历史归档](../../../../test/backtest_market_regime_strategy_stats.json) | 旧持有期与股票池，原文件未给出完整版本映射 | — | — | 仅存档 |
| [v2](results/main-r2-20261215/v2.md) | 对照。多窗口强度 > 25，首次越线，20 日去重 | 37.34 / -4.17 | 40.25 / -3.37 | 未替换 |
| [v3a](results/main-r2-20261215/v3a.md) | 强度 > 10，20 日涨幅 ≤ 25%，偏好温和超额 | 45.45 / -0.64 | 42.38 / -1.53 | 未替换 |
| [v3b](results/main-r2-20261215/v3b.md) | 强度 > 8，20 日涨幅 ≤ 25%，偏好温和超额 | 46.33 / -0.61 | 42.38 / -1.40 | 未替换 |
| [v3c](results/main-r2-20261215/v3c.md) | 强度 > 15，20 日涨幅 ≤ 25%，偏好温和超额 | 41.47 / -1.55 | 40.88 / -2.44 | 未替换 |
| [R2a](results/main-r2-20261215/R2a.md) | 检查追涨风险。抑制过热，按 20 日涨幅、当日量比与波动排序 | 48.56 / -0.44 | 46.77 / -0.55 | 未替换 |
| [R2b](results/main-r2-20261215/R2b.md) | 检查追涨风险。回落确认，进一步限制 5 日涨幅及放量 | 51.77 / 0.15 | 47.93 / -0.46 | 主策略 |

本批 `main-r2-20261215`。两段均改善下探和风险调整表现，仅作风险优化，超额未稳定转正

## 2026-12-16 前排优化

从 R2b 的冻结候选出发，单独检验适中超额与状态多样性。参见[评分函数](../../../../src/analysis/front_rank.py)与[配对审计](../../../research/rank-p5-20261216/README.md)。

| 实跑版本 | 调整依据 | 验证前三 | 复查榜首 | 复查前三 |
|---|---|---:|---:|---:|
| [P1](results/rank-p5-20261216/P1.md) | 保留候选，按形态、波动与涨幅重排 | 51.48 / +0.23 | 45.83 / -0.88 | 46.36 / -0.59 |
| [P2](results/rank-p5-20261216/P2.md) | P1 限制过高波动与短期加速 | 51.33 / +0.23 | 47.29 / -0.79 | 45.30 / -0.78 |
| [P3](results/rank-p5-20261216/P3.md) | P1 加指数趋势确认和缩量偏好 | 54.26 / +0.30 | 49.09 / -0.35 | 46.34 / -0.84 |
| [P4](results/rank-p5-20261216/P4.md) | 保留候选，原分六成与 P1 四成混合 | 51.48 / +0.09 | 45.83 / -0.88 | 49.27 / -0.13 |
| [P5](results/rank-p5-20261216/P5.md) | P4 排除放大振幅的弱收盘，加入下行波动 | 50.30 / +0.01 | 46.43 / -0.88 | 46.25 / -0.61 |

P1 训练和验证榜首均改善，但验证前三从 51.77% 降至 51.46%。P4 复查前三 49.27%，高分组也未形成稳定优势。
