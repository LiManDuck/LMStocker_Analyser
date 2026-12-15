# 涨停洗盘(Sequoia-X)

[总表](../../README.md) · [Sequoia-X](https://github.com/sngyai/Sequoia-X) · [算法](../../../../src/analysis/strategies/ref_sequoia/strategies.py) · [页面](https://tocker-front.limanduck.workers.dev/#/ref_limit_up_shakeout/study)

## 信号和评分

昨日涨停 + 今日收阴 + 放量>昨日2倍 + 今日最低不破昨收。按形态量比从高到低排序。日线无法辨别真实筹码交换，昨收支撑可能次日直接失效。

## 变化历史

本轮研究目的为检验原始排序在主板股票池的前排可靠性，统一处理缺口、成本及近涨停。表中验证和复查为前三 5 日胜率 / 收益中位数，单位 %。点版本看榜首、分档区间和其他期限。

| 实跑版本 | 修改逻辑 | 验证 | 复查 | 采用情况 |
|---|---|---:|---:|---|
| [历史归档](../../../../test/backtest_ref_limit_up_shakeout_stats.json) | 旧持有期与股票池，原文件未给出完整版本映射 | — | — | 仅存档 |
| [S1](results/ref-s1-20261216/S1.md) | 检验原始排序在主板股票池的前排可靠性，统一处理缺口、成本及近涨停 | 41.86 / -1.62 | 46.48 / -0.83 | 研究选版 |

本批 `ref-s1-20261216`。保留单一参考版本，不据个别年份表现启用日更。

