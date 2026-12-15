# 金三角(KHunter)

[总表](../../README.md) · [KHunter](https://github.com/ling-0729/KHunter) · [算法](../../../../src/analysis/strategies/ref_khunter/strategies.py) · [页面](https://tocker-front.limanduck.workers.dev/#/ref_golden_triangle/study)

## 信号和评分

C点MA10上穿MA20；A点MA5上穿MA10、B点MA5上穿MA20（C点前3日内）；C点涨幅≥1%且量比≥1.1；均线多头且MA60向上。按形态量比从高到低排序。均线交点对窗口和复权敏感。

## 变化历史

本轮研究目的为检验原始排序在主板股票池的前排可靠性，统一处理缺口、成本及近涨停。表中验证和复查为前三 5 日胜率 / 收益中位数，单位 %。点版本看榜首、分档区间和其他期限。

| 实跑版本 | 修改逻辑 | 验证 | 复查 | 采用情况 |
|---|---|---:|---:|---|
| [历史归档](../../../../test/backtest_ref_golden_triangle_stats.json) | 旧持有期与股票池，原文件未给出完整版本映射 | — | — | 仅存档 |
| [S1](results/ref-s1-20261216/S1.md) | 检验原始排序在主板股票池的前排可靠性，统一处理缺口、成本及近涨停 | 37.81 / -1.62 | 37.62 / -2.02 | 研究选版 |

本批 `ref-s1-20261216`。保留单一参考版本，不据个别年份表现启用日更。

