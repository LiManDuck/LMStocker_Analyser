# Tiger · 底部震荡向上 E2

[策略总表](../../README.md) · [Tiger 总报告](../../../research/tiger-v2-20261220/README.md) · [形态和评分](../../../../src/analysis/tiger.py) · [入场与月内结果](../../../../src/analysis/tiger_study.py) · [分支回测](https://tocker-front.limanduck.workers.dev/#/tiger_strategy/study)

## 信号和评分

A 为前一日未封板的收盘涨停，A 前收不高于前 60 日最低价的 120%，A 量严格大于前 60 日均量 1.5 倍且严格超过前 60 日最大量。A 与 B 之间有 10–90 个完整交易日。至首次触及 A 高点 110% 时不破 A 低点。中间日均高低振幅至少 3%，上影和下影各自达到昨收 0.8% 的天数分别不低于 25%。

20 × 时间分 + 20 × A 量能分 + 10 × 低位分 + 20 × 振幅分 + 30 × 双侧影线分。分项均限制在 0 到 1。时间分为中间日数 / 90，A 量能分为 A 量比 / 5，B/A 量能分为 B 对 A 量比 / 3，低位分为 1 减去 A 前收距低点的涨幅 / 20%。振幅分为日均振幅 / 6%，双侧影线分为两侧长影日占比较小值 / 50%。

信号次日开盘参考买入，最早再下一交易日可卖。一个自然月内触及首板收盘价两倍算胜，到期收盘净收益扣 0.10%，超额对照同日起止的沪深 300。

## 2026-12-20 · E1 → E2

震仓假设要求中间有反复冲高回落、下探回收的日线。振幅取（高 − 低）/ 昨收，上影取（高 − 开收较高者）/ 昨收，下影取（开收较低者 − 低）/ 昨收。频率分别计算，同一天可以两边都达标。首板和触发日不计入振幅与影线统计。峨眉山 2026-10-27 首板后 10 天平均振幅 4.98%，上影 9 天、下影 6 天，11 月 11 日触发。全期 275 条，259 笔成熟，命中 2 笔，净收益中位数 −3.11%。改为严格收涨超过 8% 或 9% 后分别命中 2/331 与 2/279，新增样本未新增命中。

按形态定义更新日更。当前实验不支持认定新版收益更好。[E2 实跑](../../../research/tiger-v2-20261220/E2.md) · [E1 同样本对照](../../../research/tiger-v2-20261220/E1.md) · [各因子实验](../../../research/tiger-v2-20261220/sweeps.md) · [逐笔](../../../research/tiger-v2-20261220/signals.csv)

## 历史定义 · Tiger · 峨眉山突破 E1

A 为前一日未封板的收盘涨停，A 前收不高于前 60 日最低价的 120%，A 量严格大于前 60 日均量 1.5 倍，超过前 60 日所有成交量加分。A 后至少隔一日，全程含触发日守住 A 低点，首次盘中到达 A 高点的 110% 发出信号。采用简化规则，不另判上影线。

40 × 天量 + 30 × 量能分 + 20 × 低位分 + 10 × min(中间日数 / 20, 1)。天量为 A 量严格大于前 60 日最大量时取 1，否则取 0。量能分 = min(A 量 / 前 60 日均量 / 5, 1)。低位分 = 1 − (A 前收 / 前 60 日最低价 − 1) / 0.2。

D 日发出信号，D+1 开盘为参考买点。买入至一个自然月后对应日，区间最高价达到 A 收盘价两倍即命中。可卖期从买入次一交易日起算。未成熟、不可入场及缺口另列，分档保留原排名。

## 2026-12-20 · 从泰格二次突破 v2合入 Tiger

此前要求两次放量大涨，现用首板守低和首次越过固定阈值表达试盘后进攻。为避免多条上影线的主观选择，采用简化触发，不对上影、回落幅度或再封板另设条件。峨眉山 2026-10-27 首板 10.10，量比 5.56，11 月 11 日首次达到 11.11，11 月 12 日开盘 10.60。到 12 月 12 日的最高价 14.42 未达到 20.20。全量 3,203 条，完整 2,875 笔，58 笔胜。60 日天量组 15/979（1.53%），未创天量组 43/1,896（2.27%）。保留天量加分作为待检验假设。

[本版 E1 实跑结果](../../../research/tiger-20261220/E1.md) · [全部信号](../../../research/tiger-20261220/signals.csv) · [两型对照与去重](../../../research/tiger-20261220/README.md)。本次按形态需求启用新版本，旧固定期百分比与新命中率的定义不同。

## 旧版条件与实现

[原信号](../../../../src/analysis/strategies/tiger_strategy/signal.py) · [旧版研究入口](https://tocker-front.limanduck.workers.dev/#/tiger_strategy/legacy)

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
