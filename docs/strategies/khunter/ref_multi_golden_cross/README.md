# 多金叉共振(KHunter)

[总表](../../README.md) · [KHunter](https://github.com/ling-0729/KHunter) · [算法](../../../../src/analysis/strategies/ref_khunter/strategies.py) · [页面](https://tocker-front.limanduck.workers.dev/#/ref_multi_golden_cross/study)

## 信号和评分

MA5上穿MA20 + KDJ金叉 + MACD金叉，三者在最近3根内且日期差≤1天。按形态量比从高到低排序。三种指标都由同一组收盘价驱动，日期接近不代表独立。

## 变化历史

本轮研究目的为检验原始排序在主板股票池的前排可靠性，统一处理缺口、成本及近涨停。表中验证和复查为前三 5 日胜率 / 收益中位数，单位 %。点版本看榜首、分档区间和其他期限。

| 实跑版本 | 修改逻辑 | 验证 | 复查 | 采用情况 |
|---|---|---:|---:|---|
| [历史归档](../../../../test/backtest_ref_multi_golden_cross_stats.json) | 旧持有期与股票池，原文件未给出完整版本映射 | — | — | 仅存档 |
| [S1](results/ref-s1-20261216/S1.md) | 检验原始排序在主板股票池的前排可靠性，统一处理缺口、成本及近涨停 | 42.15 / -1.26 | 38.49 / -2.43 | 研究选版 |

本批 `ref-s1-20261216`。保留单一参考版本，不据个别年份表现启用日更。

