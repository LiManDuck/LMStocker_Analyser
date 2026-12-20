# Tiger · 底部双涨停 J2

[策略总表](../../README.md) · [Tiger 总报告](../../../research/tiger-v2-20261220/README.md) · [形态和评分](../../../../src/analysis/tiger.py) · [入场与月内结果](../../../../src/analysis/tiger_study.py) · [分支回测](https://tocker-front.limanduck.workers.dev/#/tiger_capture/study)

## 信号和评分

A 为前一日未封板的收盘涨停，A 前收不高于前 60 日最低价的 120%，A 量严格大于前 60 日均量 1.5 倍且严格超过前 60 日最大量。A 与 B 之间有 10–90 个完整交易日。两板之间无涨停，每日最高涨幅严格小于 7%，均在 A 低点的 96% 与 A 高点的 104% 之间。B 收盘涨停且成交量至少为 A 的 1.5 倍。

70 × 时间分 + 10 × A 量能分 + 10 × 低位分 + 10 × B/A 量能分。分项均限制在 0 到 1。时间分为中间日数 / 90，A 量能分为 A 量比 / 5，B/A 量能分为 B 对 A 量比 / 3，低位分为 1 减去 A 前收距低点的涨幅 / 20%。振幅分为日均振幅 / 6%，双侧影线分为两侧长影日占比较小值 / 50%。

信号次日开盘参考买入，最早再下一交易日可卖。一个自然月内触及首板收盘价两倍算胜，到期收盘净收益扣 0.10%，超额对照同日起止的沪深 300。

## 2026-12-20 · J1 → J2

吸筹假设要求整理期很少急拉，第二次封板要有新的量能确认。7% 按当日最高价除以前收计算，触线即排除，收盘回落仍排除。保留首板原始价格区间。全期 4 条，2 笔成熟，0 笔命中，净收益中位数 +8.01%。仅撤掉二板量门槛，成熟样本增加到 17 笔，仍无命中。样本不足以判断打分是否有效。

按形态定义更新日更。当前实验不支持认定新版收益更好。[J2 实跑](../../../research/tiger-v2-20261220/J2.md) · [J1 同样本对照](../../../research/tiger-v2-20261220/J1.md) · [各因子实验](../../../research/tiger-v2-20261220/sweeps.md) · [逐笔](../../../research/tiger-v2-20261220/signals.csv)

## 历史定义 · Tiger · 九阳吸筹 J1

A 为前一日未封板的收盘涨停，A 前收不高于前 60 日最低价的 120%，A 量严格大于前 60 日均量 1.5 倍，超过前 60 日所有成交量加分。A、B 两次收盘涨停之间有 10–100 个完整交易日，期间无涨停，各日低点不低于 A 低点的 96%，高点不高于 A 高点的 104%。以 B 日为信号。

0.8 × 中间日数 + 10 × 天量 + 5 × 量能分 + 5 × 低位分。天量为 A 量严格大于前 60 日最大量时取 1，否则取 0。量能分 = min(A 量 / 前 60 日均量 / 5, 1)。低位分 = 1 − (A 前收 / 前 60 日最低价 − 1) / 0.2。

D 日发出信号，D+1 开盘为参考买点。买入至一个自然月后对应日，区间最高价达到 A 收盘价两倍即命中。可卖期从买入次一交易日起算。未成熟、不可入场及缺口另列，分档保留原排名。

## 2026-12-20 · 从虎捕 v4合入 Tiger

吸筹假设重视整理时间与全区间守位，撤销旧版的 B/A 量要求，改为首板相对前 60 日放量。九阳股份 2026-07-27 首板量比 1.491896 且随后越过上界。9 月 11 至 28 日仅隔 9 个交易日，最高 10.13 也超过未取整上界 10.1296。两组均被排除，未据样本放宽参数。全量 101 条，94 笔完整，0 笔胜。现有证据不支持把整理更久解读为月内倍价概率更高。

[本版 J1 实跑结果](../../../research/tiger-20261220/J1.md) · [全部信号](../../../research/tiger-20261220/signals.csv) · [两型对照与去重](../../../research/tiger-20261220/README.md)。本次按形态需求启用新版本，旧固定期百分比与新命中率的定义不同。

## 旧版条件与实现

[原信号](../../../../src/analysis/strategies/tiger_capture/signal.py) · [旧版研究入口](https://tocker-front.limanduck.workers.dev/#/tiger_capture/legacy)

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
