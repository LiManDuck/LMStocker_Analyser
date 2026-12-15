# 底部双涨停(虎捕)

[总表](../../README.md) · 本项目主策略 · [算法](../../../../src/analysis/strategies/tiger_capture/signal.py) · [评分实现](../../../../src/analysis/research_signals.py) · [页面](https://tocker-front.limanduck.workers.dev/#/tiger_capture/study)

## 信号和评分

寻找相隔 10–90 日的 A、B 两板。B/A 成交量至少 1.5，检查整理期最低价、相对 A 的最高点和振幅。原分为 B 涨幅。样本极稀，九阳股份事件驱动的 R3 是事后检验，不能作为独立证据。

## 早期原件

最初在沪深300样本上查双板，v2 扩样，v3 检查近 20 日横盘与排除一字，v4 收紧破位容差至 2% 并切至主板。旧版含不同退出规则，优先参考后续同口径重跑。

这些是当时的实跑文件，原股票池可能包含现已排除的品种。原件只说明版本来源，不参与主板排名或晋级。

| 旧样本标记 | 实验报告 | 原股票数 | 参数与统计 |
|---|---|---:|---|
| csi300 | [v1](../../../../src/analysis/strategies/tiger_capture/recall_answer/csi300__tiger_capture_v1/底部两次涨停_v1_回测报告.md) | 278 | [原始统计](../../../../src/analysis/strategies/tiger_capture/recall_answer/csi300__tiger_capture_v1/stats.json) |
| a_share | [v2](../../../../src/analysis/strategies/tiger_capture/recall_answer/a_share__tiger_capture_v2/v2_回测报告.md) | 4934 | [原始统计](../../../../src/analysis/strategies/tiger_capture/recall_answer/a_share__tiger_capture_v2/stats.json) |
| csi300 | [v2](../../../../src/analysis/strategies/tiger_capture/recall_answer/csi300__tiger_capture_v2/v2_回测报告.md) | 278 | [原始统计](../../../../src/analysis/strategies/tiger_capture/recall_answer/csi300__tiger_capture_v2/stats.json) |
| a_share | [v3](../../../../src/analysis/strategies/tiger_capture/recall_answer/a_share__tiger_capture_v3/v3_回测报告.md) | 5206 | [原始统计](../../../../src/analysis/strategies/tiger_capture/recall_answer/a_share__tiger_capture_v3/stats.json) |
| csi300 | [v3](../../../../src/analysis/strategies/tiger_capture/recall_answer/csi300__tiger_capture_v3/v3_回测报告.md) | 278 | [原始统计](../../../../src/analysis/strategies/tiger_capture/recall_answer/csi300__tiger_capture_v3/stats.json) |
| main_board | [v4](../../../../src/analysis/strategies/tiger_capture/recall_answer/main_board__tiger_capture_v4/v4_回测报告.md) | 3086 | [原始统计](../../../../src/analysis/strategies/tiger_capture/recall_answer/main_board__tiger_capture_v4/stats.json) |

## 变化历史

本轮研究目的为检验严格双板是否因量比与整理约束漏掉支撑稳固的股票。表中验证和复查为前三 5 日胜率 / 收益中位数，单位 %。点版本看榜首、分档区间和其他期限。

| 实跑版本 | 修改逻辑 | 验证 | 复查 | 采用情况 |
|---|---|---:|---:|---|
| [v4](results/tiger-r3-20261215/v4.md) | 对照。双板间隔 10–90 日，B/A 量 ≥ 1.5，破位容差 2% | 37.50 / -0.84 | 60.00 / 2.48 | 主策略 |
| [v5a](results/tiger-r3-20261215/v5a.md) | 量比 ≥ 1.0，按缩量整理与回踩支撑排序 | 41.18 / -1.14 | 46.67 / -2.94 | 未替换 |
| [v5b](results/tiger-r3-20261215/v5b.md) | 间隔 ≥ 7 日，量比 ≥ 1.2，按回踩支撑排序 | 50.00 / 0.25 | 42.86 / -3.56 | 未替换 |
| [v5c](results/tiger-r3-20261215/v5c.md) | 破位容差 1%，横盘振幅 ≤ 10%，按支撑排序 | 33.33 / -0.55 | 66.67 / 1.78 | 未替换 |
| [R2a](results/tiger-r3-20261215/R2a.md) | 检查追涨风险。抑制过热，按 20 日涨幅、B/A 量比与波动排序 | 37.50 / -2.00 | 45.45 / -2.94 | 未替换 |
| [R2b](results/tiger-r3-20261215/R2b.md) | 检查追涨风险。回落确认，进一步限制 5 日涨幅及放量 | 33.33 / -3.42 | 55.56 / 1.78 | 未替换 |
| [R3a](results/tiger-r3-20261215/R3a.md) | 九阳股份漏选复核。仅用收盘判定整理期越线次数，盘中最高价上限仍保留 | 35.29 / -1.20 | 37.50 / -3.65 | 未替换 |
| [R3b](results/tiger-r3-20261215/R3b.md) | 九阳股份漏选复核。R3a 的首板前 20 日振幅上限放宽至 15% | 40.00 / -1.20 | 40.00 / -3.65 | 未替换 |
| [R3c](results/tiger-r3-20261215/R3c.md) | 九阳股份漏选复核。R3b 的 B/A 量比下限降至 2/3，保留 B 涨幅排名 | 44.78 / -0.94 | 34.48 / -4.57 | 未替换 |
| [R3d](results/tiger-r3-20261215/R3d.md) | 九阳股份漏选复核。R3c 要求整理期缩量且 B 收盘突破 A 高点 | 44.07 / -0.94 | 29.41 / -5.44 | 未替换 |
| [R3e](results/tiger-r3-20261215/R3e.md) | 九阳股份漏选复核。R3d 改用缩量、支撑、收盘位置和涨幅排序 | 42.37 / -1.09 | 29.41 / -5.44 | 未替换 |

本批 `tiger-r3-20261215`。基线训练或验证不足 30 个信号日，保留基线

## 2026-12-16 前排优化

从 v4 的冻结候选出发，单独检验首板支撑与整理缩量。参见[评分函数](../../../../src/analysis/front_rank.py)与[配对审计](../../../research/rank-p5-20261216/README.md)。

| 实跑版本 | 调整依据 | 验证前三 | 复查榜首 | 复查前三 |
|---|---|---:|---:|---:|
| [P1](results/rank-p5-20261216/P1.md) | 保留候选，按形态、波动与涨幅重排 | 37.50 / -0.84 | 55.56 / +1.78 | 60.00 / +2.48 |
| [P2](results/rank-p5-20261216/P2.md) | P1 限制过高波动与短期加速 | 25.00 / -2.85 | 66.67 / +2.48 | 66.67 / +2.48 |
| [P3](results/rank-p5-20261216/P3.md) | P1 加指数趋势确认和缩量偏好 | 42.86 / -0.55 | 50.00 / +2.37 | 66.67 / +8.20 |
| [P4](results/rank-p5-20261216/P4.md) | 保留候选，原分六成与 P1 四成混合 | 37.50 / -0.84 | 55.56 / +1.78 | 60.00 / +2.48 |
| [P5](results/rank-p5-20261216/P5.md) | P4 排除放大振幅的弱收盘，加入下行波动 | 37.50 / -0.84 | 55.56 / +1.78 | 60.00 / +2.48 |

原版训练和验证分别只有 10、7 个有效榜首日。多数日仅一只，重排很少改变候选。复查 P2 的高胜率只有 6 个榜首日支撑，不晋级。
