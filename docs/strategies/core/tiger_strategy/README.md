# 泰格二次突破

[总表](../../README.md) · 本项目主策略 · [算法](../../../../src/analysis/strategies/tiger_strategy/signal.py) · [评分实现](../../../../src/analysis/research_signals.py) · [页面](https://tocker-front.limanduck.workers.dev/#/tiger_strategy/study)

## 信号和评分

A 与 B 涨幅均超过 6%，相对前 40 日均量放大，关注低位、洗盘深度至少 3%、A 开盘支撑、B 站上 A 高点及 B 前 20 日均额约 3 亿。基线按 B/A 成交量排序。极端放量可能意味着分歧。

## 早期原件

[原策略笔记](../../../stratrge_source/tiger_strategy/%282026-04-10%29趋势的一种交易系统_泰格.md) 的强阳与整理要求先按 7% 和 60 日均量实现。旧实验比较严格与放宽的形态、开收盘退出，再在[超参实验](../../../../ai-work/tiger_超参实验_2026-07-09.md)加入成交额过滤，检验低流动性对胜率的影响。

这些是当时的实跑文件，原股票池可能包含现已排除的品种。原件只说明版本来源，不参与主板排名或晋级。

| 旧样本标记 | 实验报告 | 原股票数 | 参数与统计 |
|---|---|---:|---|
| 阶段二 | [6% / 5 日均量开盘退出](../../../../src/analysis/strategies/tiger_strategy/recall_answer/stage2_pc6_va5_vm1.2_lb20_rvm1_bavgoff_depth-3_boon_q0.6_buy-b1_open_sell-open/total_analysis.md) | 4580 | [原始统计](../../../../src/analysis/strategies/tiger_strategy/recall_answer/stage2_pc6_va5_vm1.2_lb20_rvm1_bavgoff_depth-3_boon_q0.6_buy-b1_open_sell-open/stats.json) |
| 阶段二 | [6% / 5 日均量收盘退出](../../../../src/analysis/strategies/tiger_strategy/recall_answer/stage2_pc6_va5_vm1.2_lb20_rvm1_bavgoff_depth-3_boon_q0.6_buy-b1_open_sell-close/total_analysis.md) | 4580 | [原始统计](../../../../src/analysis/strategies/tiger_strategy/recall_answer/stage2_pc6_va5_vm1.2_lb20_rvm1_bavgoff_depth-3_boon_q0.6_buy-b1_open_sell-close/stats.json) |
| 阶段二 | [7% / 60 日均量开盘退出](../../../../src/analysis/strategies/tiger_strategy/recall_answer/stage2_pc7_va60_vm2_lb50_rvm1.5_bavgon_a_open_booff_buy-b1_open_sell-open/total_analysis.md) | 4580 | [原始统计](../../../../src/analysis/strategies/tiger_strategy/recall_answer/stage2_pc7_va60_vm2_lb50_rvm1.5_bavgon_a_open_booff_buy-b1_open_sell-open/stats.json) |
| 阶段二 | [7% / 60 日均量收盘退出](../../../../src/analysis/strategies/tiger_strategy/recall_answer/stage2_pc7_va60_vm2_lb50_rvm1.5_bavgon_a_open_booff_buy-b1_open_sell-close/total_analysis.md) | 4580 | [原始统计](../../../../src/analysis/strategies/tiger_strategy/recall_answer/stage2_pc7_va60_vm2_lb50_rvm1.5_bavgon_a_open_booff_buy-b1_open_sell-close/stats.json) |

## 变化历史

本轮研究目的为调整均量窗口与流动性，检验极端放量对前排的影响。表中验证和复查为前三 5 日胜率 / 收益中位数，单位 %。点版本看榜首、分档区间和其他期限。

| 实跑版本 | 修改逻辑 | 验证 | 复查 | 采用情况 |
|---|---|---:|---:|---|
| [v2](results/main-r2-20261215/v2.md) | 对照。6% 双阳，40 日均量，洗盘 ≥ 3%，前 20 日均额 ≥ 3 亿 | 52.38 / 0.98 | 41.42 / -1.96 | 主策略 |
| [v3a](results/main-r2-20261215/v3a.md) | 60 日均量，按低位、缩量和收盘强度排序 | 52.63 / 0.98 | 40.39 / -2.50 | 未替换 |
| [v3b](results/main-r2-20261215/v3b.md) | 均额放宽至 1 亿，B/A 量 ≥ 1.2 | 45.83 / -0.47 | 42.20 / -1.42 | 未替换 |
| [v3c](results/main-r2-20261215/v3c.md) | 取消绝对金额门槛，保留底部与洗盘 | 42.42 / -0.93 | 41.43 / -1.42 | 未替换 |
| [R2a](results/main-r2-20261215/R2a.md) | 检查追涨风险。抑制过热，按 20 日涨幅、B/A 量比与波动排序 | 50.00 / 0.43 | 45.93 / -0.99 | 未替换 |
| [R2b](results/main-r2-20261215/R2b.md) | 检查追涨风险。回落确认，进一步限制 5 日涨幅及放量 | 52.94 / 0.87 | 48.21 / -0.48 | 未替换 |

本批 `main-r2-20261215`。基线训练或验证不足 30 个信号日，保留基线

## 2026-12-16 前排优化

从 v2 的冻结候选出发，单独检验回踩支撑与整理缩量。参见[评分函数](../../../../src/analysis/front_rank.py)与[配对审计](../../../research/rank-p5-20261216/README.md)。

| 实跑版本 | 调整依据 | 验证前三 | 复查榜首 | 复查前三 |
|---|---|---:|---:|---:|
| [P1](results/rank-p5-20261216/P1.md) | 保留候选，按形态、波动与涨幅重排 | 52.38 / +0.98 | 43.61 / -1.83 | 42.38 / -1.81 |
| [P2](results/rank-p5-20261216/P2.md) | P1 限制过高波动与短期加速 | 55.56 / +0.98 | 43.14 / -2.00 | 43.55 / -1.91 |
| [P3](results/rank-p5-20261216/P3.md) | P1 加指数趋势确认和缩量偏好 | 57.14 / +1.13 | 41.07 / -2.53 | 42.37 / -1.20 |
| [P4](results/rank-p5-20261216/P4.md) | 保留候选，原分六成与 P1 四成混合 | 52.38 / +0.98 | 41.35 / -1.91 | 42.01 / -1.83 |
| [P5](results/rank-p5-20261216/P5.md) | P4 排除放大振幅的弱收盘，加入下行波动 | 52.38 / +0.98 | 38.35 / -2.21 | 43.12 / -1.69 |

原版验证只有 20 个有效榜首日，无法有效选择。P3 训练榜首 57.5%，但验证只剩 14 日。保留 v2，不以少数放量成功样本抬高评分。
