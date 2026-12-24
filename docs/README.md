# 研究与开发导航

[策略总表](strategies/README.md) · [正式研究台](https://tocker-front.limanduck.workers.dev/#/lab) · [开发入口](../AGENT.md)

[2026-12-21 代码审查](reviews/2026-12-21/README.md) · [优先级、复现与验收](../ai-work/审查待办_2026-12-21.md) · [系统架构](spec/architecture.md)

[2026-12-24 数据源与回测框架选型](ref_proj/2026-12/market-tools.md) · [竞价与分钟数据缺口复查](ref_proj/2026-12/market-checks.md)

## 看策略与实验

[历史走势回顾 · 底部首板回封与次日午后直拉回落](research/shape-review-20261224/README.md) · [查看分时和后续结果](https://tocker-front.limanduck.workers.dev/#/shapes)

[主板逐因子实验](research/strategy-grid-20261221/README.md) · [短线看盘、主升浪与按月更新](spec/panorama.md)

[Tiger 底部双涨停与底部震荡向上](research/tiger-v3-20261221/README.md) · [32 个因子的 242 次观察](research/tiger-v3-20261221/sweeps.md) · [第一版](research/tiger-20261220/README.md)

| 问题 | 入口 |
|---|---|
| 分时如何入库、筛选和退出 | [分时权重、止跌后进攻与首板退出](research/minute-20261216/README.md) 、[W1 / W3 逐波确认](research/strategy-grid-20261221/README.md#逐波量价确认) 和 [本地分钟库](spec/data_sources.md#历史分钟档案) |
| 每个策略如何打分、何时改过、哪版在用 | [39 项策略说明](strategies/README.md)，按 core、astra、khunter、sequoia-x、legacy 分类。说明页按版本链接 `results/批次/版本.md` |
| 排名靠前、分数又高的样本是否稳定 | [八项主策略 P1–P5](research/rank-p5-20261216/README.md) 和 [设计依据](research/rank-p5-20261216/design.md)。单版示例见[火车轨 P2](strategies/core/railroad_strategy/results/rank-p5-20261216/P2.md) |
| 行业、日线、短线题材、指数和组合实验 | [Astra 实验](research/astra-20261216/README.md) 和 [预案](research/astra-20261216/design.md)，含独立历史复核、同业与竞价覆盖 |
| 之前的选版依据与失效案例 | [主板专项](spec/factor_study.md)、[原版本表](research/main-r2-20261215/versions.csv) 和 [虎捕追加实验](research/tiger-r3-20261215/versions.csv) |
| 参考资料与后续实验 | [GitHub 逐仓索引与站外资料](ref_proj/2026-12/README.md)、[重点精读](ref_proj/2026-12/readings.md)、[移植来源](ref_proj/README.md) 和 [待办](todo/README.md) |

## 复现与维护

- [全仓策略开发规范](spec/strategy_versions.md) 涵盖参数版本、打分分层、单因子实验、归档与前端验收。

- [架构](spec/architecture.md)、[参数语义](spec/strategies.md)、[行情和数据权限](spec/data_sources.md)、[站点使用](spec/frontend.md)。
- [脚本快速入门](../scripts/README.md)、[分类索引](脚本索引.md)、[运行命令与两项定时任务](spec/scripts.md)、[早期审查](spec/review.md)。
- [本轮需求](../ai-work/开发需求_astra_2026-12-21.md) 与 [开发记录](../ai-work/开发记录_2026-12-21.md)。早期需求、开发指导、`stratrge_source/` 原始设计和 [旧笔记](spec/legacy_agent_notes.md) 保留原路径作为历史材料。

选股、排名、回测和跟踪统一限沪深主板。当前正式站日线样本截至 2026-12-18，较早批次以各自冻结日为准。2026 年数据已参与研究。指数与行业统计须连同各表的样本、时间窗口和可获得信息一起阅读。
