# 量化火车轨

[总表](../../README.md) · 本项目主策略 · [算法](../../../../src/analysis/strategies/trailroad_strategy/signal.py) · [评分实现](../../../../src/analysis/research_signals.py) · [页面](https://tocker-front.limanduck.workers.dev/#/railroad_strategy/study)

## 信号和评分

同日主板 RPS120 和 RPS250 相加，原门槛 185，结合均线多头和右侧趋势。近 20 日高点至后续低点的跌幅不等于完整路径最大回撤。v3a 限制回落 15% 和 MA20 上方乖离 15%，RPS、贴线、回撤分别占 40、35、25 分。

## 早期原件

源自[陶博士文章整理](../../../stratrge_source/railroad_strategy/readme.md)。早期版本分别调整相对强度、回落上限、离年高的距离和去重期，另对比开盘和收盘退出。保留[原汇总](../../../../src/analysis/strategies/trailroad_strategy/recall_answer/TOTAL_ANALYSIS.md)和[跌破 MA20 的专项](../../../../src/analysis/strategies/trailroad_strategy/recall_answer/weak_exit/weak_exit_main_board_ma20.json)。

这些是当时的实跑文件，原股票池可能包含现已排除的品种。原件只说明版本来源，不参与主板排名或晋级。

| 旧样本标记 | 实验报告 | 原股票数 | 参数与统计 |
|---|---|---:|---|
| a_share_etf | [RPS 185.0，回落 15%，高点比 0.8，去重 8 日，开盘退出](../../../../src/analysis/strategies/trailroad_strategy/recall_answer/a_share_etf__railroad_rps185_dd0.15_h0.8_dedup8_tooff_buy-b1_open_sell-open/total_analysis.md) | 2491 | [原始统计](../../../../src/analysis/strategies/trailroad_strategy/recall_answer/a_share_etf__railroad_rps185_dd0.15_h0.8_dedup8_tooff_buy-b1_open_sell-open/stats.json) |
| csi300 | [RPS 185.0，回落 15%，高点比 0.8，去重 8 日，开盘退出](../../../../src/analysis/strategies/trailroad_strategy/recall_answer/csi300__railroad_rps185_dd0.15_h0.8_dedup8_tooff_buy-b1_open_sell-open/total_analysis.md) | 278 | [原始统计](../../../../src/analysis/strategies/trailroad_strategy/recall_answer/csi300__railroad_rps185_dd0.15_h0.8_dedup8_tooff_buy-b1_open_sell-open/stats.json) |
| a_share_etf | [RPS 185.0，回落 25%，高点比 0.8，去重 8 日，开盘退出](../../../../src/analysis/strategies/trailroad_strategy/recall_answer/a_share_etf__railroad_rps185_dd0.25_h0.8_dedup8_tooff_buy-b1_open_sell-open/total_analysis.md) | 2491 | [原始统计](../../../../src/analysis/strategies/trailroad_strategy/recall_answer/a_share_etf__railroad_rps185_dd0.25_h0.8_dedup8_tooff_buy-b1_open_sell-open/stats.json) |
| csi300 | [RPS 185.0，回落 25%，高点比 0.8，去重 8 日，开盘退出](../../../../src/analysis/strategies/trailroad_strategy/recall_answer/csi300__railroad_rps185_dd0.25_h0.8_dedup8_tooff_buy-b1_open_sell-open/total_analysis.md) | 278 | [原始统计](../../../../src/analysis/strategies/trailroad_strategy/recall_answer/csi300__railroad_rps185_dd0.25_h0.8_dedup8_tooff_buy-b1_open_sell-open/stats.json) |
| a_share_etf | [RPS 185.0，回落 25%，高点比 0.8，去重 8 日，收盘退出](../../../../src/analysis/strategies/trailroad_strategy/recall_answer/a_share_etf__railroad_rps185_dd0.25_h0.8_dedup8_tooff_buy-b1_open_sell-close/total_analysis.md) | 2491 | [原始统计](../../../../src/analysis/strategies/trailroad_strategy/recall_answer/a_share_etf__railroad_rps185_dd0.25_h0.8_dedup8_tooff_buy-b1_open_sell-close/stats.json) |
| a_share_etf | [RPS 185.0，回落 25%，高点比 0.9，去重 8 日，开盘退出](../../../../src/analysis/strategies/trailroad_strategy/recall_answer/a_share_etf__railroad_rps185_dd0.25_h0.9_dedup8_tooff_buy-b1_open_sell-open/total_analysis.md) | 2491 | [原始统计](../../../../src/analysis/strategies/trailroad_strategy/recall_answer/a_share_etf__railroad_rps185_dd0.25_h0.9_dedup8_tooff_buy-b1_open_sell-open/stats.json) |
| csi300 | [RPS 185.0，回落 25%，高点比 0.9，去重 8 日，开盘退出](../../../../src/analysis/strategies/trailroad_strategy/recall_answer/csi300__railroad_rps185_dd0.25_h0.9_dedup8_tooff_buy-b1_open_sell-open/total_analysis.md) | 278 | [原始统计](../../../../src/analysis/strategies/trailroad_strategy/recall_answer/csi300__railroad_rps185_dd0.25_h0.9_dedup8_tooff_buy-b1_open_sell-open/stats.json) |
| a_share_etf | [RPS 190.0，回落 20%，高点比 0.85，去重 10 日，开盘退出](../../../../src/analysis/strategies/trailroad_strategy/recall_answer/a_share_etf__railroad_rps190_dd0.2_h0.85_dedup10_tooff_buy-b1_open_sell-open/total_analysis.md) | 2491 | [原始统计](../../../../src/analysis/strategies/trailroad_strategy/recall_answer/a_share_etf__railroad_rps190_dd0.2_h0.85_dedup10_tooff_buy-b1_open_sell-open/stats.json) |

## 变化历史

本轮研究目的为区分强趋势延续与追高，检验回撤、乖离和排名窗口。表中验证和复查为前三 5 日胜率 / 收益中位数，单位 %。点版本看榜首、分档区间和其他期限。

| 实跑版本 | 修改逻辑 | 验证 | 复查 | 采用情况 |
|---|---|---:|---:|---|
| [v2](results/main-r2-20261215/v2.md) | 对照。双 RPS > 185，回撤 ≤ 25%，8 日去重 | 51.42 / 0.44 | 41.58 / -2.04 | 未替换 |
| [v3a](results/main-r2-20261215/v3a.md) | RPS > 185，回撤 ≤ 15%，偏好贴近 MA20 | 48.15 / -0.32 | 46.34 / -0.74 | 主策略 |
| [v3b](results/main-r2-20261215/v3b.md) | RPS > 190，距年高 ≤ 15%，10 日去重 | 45.43 / -1.18 | 43.75 / -1.35 | 未替换 |
| [v3c](results/main-r2-20261215/v3c.md) | RPS > 180，控制乖离，回撤 ≤ 20% | 45.68 / -0.71 | 44.68 / -0.78 | 未替换 |
| [R2a](results/main-r2-20261215/R2a.md) | 检查追涨风险。抑制过热，按 20 日涨幅、当日量比与波动排序 | 44.80 / -0.84 | 46.77 / -0.60 | 未替换 |
| [R2b](results/main-r2-20261215/R2b.md) | 检查追涨风险。回落确认，进一步限制 5 日涨幅及放量 | 47.56 / -0.64 | 49.69 / -0.10 | 未替换 |

本批 `main-r2-20261215`。两段均改善下探和风险调整表现，仅作风险优化，超额未稳定转正

## 2026-12-16 前排优化

从 v3a 的冻结候选出发，单独检验MA20 贴合与双周期排名均衡。参见[评分函数](../../../../src/analysis/front_rank.py)与[配对审计](../../../research/rank-p5-20261216/README.md)。

| 实跑版本 | 调整依据 | 验证前三 | 复查榜首 | 复查前三 |
|---|---|---:|---:|---:|
| [P1](results/rank-p5-20261216/P1.md) | 保留候选，按形态、波动与涨幅重排 | 49.00 / -0.29 | 46.48 / -0.64 | 46.86 / -0.69 |
| [P2](results/rank-p5-20261216/P2.md) | P1 限制过高波动与短期加速 | 55.71 / +0.59 | 58.51 / +1.21 | 52.91 / +0.27 |
| [P3](results/rank-p5-20261216/P3.md) | P1 加指数趋势确认和缩量偏好 | 46.69 / -0.66 | 47.06 / -0.64 | 52.03 / +0.46 |
| [P4](results/rank-p5-20261216/P4.md) | 保留候选，原分六成与 P1 四成混合 | 46.57 / -0.60 | 51.42 / +0.18 | 46.69 / -0.56 |
| [P5](results/rank-p5-20261216/P5.md) | P4 排除放大振幅的弱收盘，加入下行波动 | 46.84 / -0.56 | 48.82 / -0.22 | 46.82 / -0.49 |

P2 是唯一通过训练和验证前排规则的候选。复查前三胜率 52.91%，但验证档 5 仅 18 日，档 1 和档 5 的胜率次序倒置。早期 2,658 笔胜率 48.91%。保留 v3a，优先积累 P2 后续数据。

### daily-grid-20261221

分别放宽回撤和移动双 RPS 门槛。D3 允许 25% 回撤，验证前三较好，复查前三 45.01% 低于 v3a 的 46.91%。保留 v3a。

研究选择 D3。训练与验证两段前排综合胜率优先，其次看前三中位数。

各格为原前三有效笔数 / 净胜率 % / 净收益中位数 %。除首笔量代理用入场后 1 日外，其余按入场后 5 日统计。

| 版本 | 变化 | 训练 | 验证 | 2026 复查 |
|---|---|---|---|---|
| [v3a](results/daily-grid-20261221/v3a.md) | RPS > 185，回撤 ≤ 15%，偏好贴近 MA20 | 396 / 42.93 / -1.55 | 351 / 48.15 / -0.32 | 582 / 46.91 / -0.63 |
| [D1](results/daily-grid-20261221/D1.md) | v3a 仅改回撤上限为 0.1 | 346 / 41.04 / -2.03 | 325 / 49.23 / -0.24 | 513 / 47.56 / -0.59 |
| [D2](results/daily-grid-20261221/D2.md) | v3a 仅改回撤上限为 0.2 | 430 / 43.02 / -1.29 | 359 / 48.47 / -0.32 | 613 / 45.35 / -0.84 |
| [D3](results/daily-grid-20261221/D3.md) | v3a 仅改回撤上限为 0.25 | 439 / 43.96 / -1.31 | 358 / 49.72 / -0.16 | 631 / 45.01 / -1.00 |
| [D4](results/daily-grid-20261221/D4.md) | v3a 仅改双 RPS 下限为 180.0 | 442 / 43.66 / -1.20 | 358 / 47.49 / -0.36 | 646 / 47.06 / -0.40 |
| [D5](results/daily-grid-20261221/D5.md) | v3a 仅改双 RPS 下限为 190.0 | 316 / 42.41 / -1.60 | 325 / 47.38 / -0.54 | 475 / 44.84 / -0.97 |
