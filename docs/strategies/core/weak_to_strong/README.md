# 弱转强(竞价)

[总表](../../README.md) · 本项目主策略 · [算法](../../../../src/analysis/strategies/weak_to_strong/signal.py) · [评分实现](../../../../src/analysis/research_signals.py) · [页面](https://tocker-front.limanduck.workers.dev/#/weak_to_strong/study)

## 信号和评分

五日有一板或十日有两板，阴线后至少高开 1%，开盘近涨停剔除。R2a 控制高开上限 5% 和十日板数，所有收盘特征停在昨天。竞价 v3 单独按高开、板数与量比打分，盘前量或首笔代理不与日线混评。成交仅以开盘参照，确认后可能无法成交。

## 早期原件

初版以少量指数成分核对规则后扩大样本。旧 v1 持有上限 5 日，v2 缩至 1 日，检验短线溢价是否衰减。旧回放不能当作真实集合竞价量验证。

这些是当时的实跑文件，原股票池可能包含现已排除的品种。原件只说明版本来源，不参与主板排名或晋级。

| 旧样本标记 | 实验报告 | 原股票数 | 参数与统计 |
|---|---|---:|---|
| a_share | [v1](../../../../src/analysis/strategies/weak_to_strong/recall_answer/a_share__weak_to_strong_v1/v1_回测报告.md) | 5207 | [原始统计](../../../../src/analysis/strategies/weak_to_strong/recall_answer/a_share__weak_to_strong_v1/stats.json) |
| csi300 | [v1](../../../../src/analysis/strategies/weak_to_strong/recall_answer/csi300__weak_to_strong_v1/v1_回测报告.md) | 50 | [原始统计](../../../../src/analysis/strategies/weak_to_strong/recall_answer/csi300__weak_to_strong_v1/stats.json) |
| a_share | [v2](../../../../src/analysis/strategies/weak_to_strong/recall_answer/a_share__weak_to_strong_v2/v2_回测报告.md) | 5207 | [原始统计](../../../../src/analysis/strategies/weak_to_strong/recall_answer/a_share__weak_to_strong_v2/stats.json) |

## 变化历史

本轮研究目的为拆开高开幅度、昨日放量和首笔代理，避免偷看当天成交量。表中验证和复查为前三 5 日胜率 / 收益中位数，单位 %。点版本看榜首、分档区间和其他期限。

| 实跑版本 | 修改逻辑 | 验证 | 复查 | 采用情况 |
|---|---|---:|---:|---|
| [v3](results/main-r2-20261215/v3.md) | 对照。昨阴、近板、今高开 ≥ 1%，不设量门槛 | 44.26 / -1.81 | 39.59 / -3.24 | 未替换 |
| [v4a](results/main-r2-20261215/v4a.md) | 昨量 ≥ 前 5 日均量 1.5 倍，高开 1–4%，近 10 日 ≤ 3 板 | 43.10 / -1.34 | 38.59 / -2.78 | 未替换 |
| [v4b](results/main-r2-20261215/v4b.md) | 昨量 ≥ 1.2 倍，高开 1–4%，近 10 日 ≤ 3 板 | 42.37 / -1.34 | 39.76 / -2.42 | 未替换 |
| [v4c](results/main-r2-20261215/v4c.md) | 昨量 ≥ 1.5 倍，高开 1.5–4%，近 10 日 ≤ 3 板 | 44.63 / -0.98 | 41.16 / -2.69 | 未替换 |
| [auction](results/main-r2-20261215/auction.md) | 腾讯 09:30 首笔量代理 ≥ 1.5 倍，至少 2 天历史，独立观察 | — / — | — / — | 未替换 |
| [R2a](results/main-r2-20261215/R2a.md) | 检查追涨风险。抑制过热，按 20 日涨幅、昨日量比与波动排序 | 38.44 / -1.90 | 40.62 / -2.71 | 主策略 |
| [R2b](results/main-r2-20261215/R2b.md) | 检查追涨风险。回落确认，进一步限制 5 日涨幅及放量 | 34.84 / -2.16 | 39.25 / -2.61 | 未替换 |

本批 `main-r2-20261215`。两段均改善下探和风险调整表现，仅作风险优化，超额未稳定转正

盘前 v3 与表内日线 v3 分开。前者未积累足够已核实竞价量，见[竞价可比性](../../../research/astra-20261216/README.md)。

## 2026-12-16 前排优化

从 R2a 的冻结候选出发，单独检验适中高开和较低板数。参见[评分函数](../../../../src/analysis/front_rank.py)与[配对审计](../../../research/rank-p5-20261216/README.md)。

| 实跑版本 | 调整依据 | 验证前三 | 复查榜首 | 复查前三 |
|---|---|---:|---:|---:|
| [P1](results/rank-p5-20261216/P1.md) | 保留候选，按形态、波动与涨幅重排 | 41.37 / -1.62 | 41.06 / -2.40 | 43.98 / -1.48 |
| [P2](results/rank-p5-20261216/P2.md) | P1 限制过高波动与短期加速 | 44.44 / -1.42 | 26.67 / -2.28 | 30.56 / -2.28 |
| [P3](results/rank-p5-20261216/P3.md) | P1 加指数趋势确认和缩量偏好 | 38.12 / -1.90 | 45.68 / -1.44 | 39.45 / -3.43 |
| [P4](results/rank-p5-20261216/P4.md) | 保留候选，原分六成与 P1 四成混合 | 39.41 / -1.80 | 45.41 / -1.42 | 42.34 / -2.39 |
| [P5](results/rank-p5-20261216/P5.md) | P4 排除放大振幅的弱收盘，加入下行波动 | 40.99 / -1.42 | 41.67 / -2.10 | 42.35 / -2.17 |

P2 验证仅 23 个榜首日，P1 验证前三改善但榜首下降。P4、P5 的复查前三均低于 43%。竞价量不足，不能据昨量版本改变盘前策略。
