# 启明星(KHunter)

[总表](../../README.md) · [KHunter](https://github.com/ling-0729/KHunter) · [算法](../../../../src/analysis/strategies/ref_khunter/strategies.py) · [页面](https://tocker-front.limanduck.workers.dev/#/ref_morning_star/study)

## 信号和评分

三日形态：长阴 + 小实体 + 长阳（涨幅>5%且收盘破MA5，阳量≥阴量1.5倍）。按阳线涨幅从高到低排序。最后一日反弹过大时次日可能回吐。

## 变化历史

本轮研究目的为检验原始排序在主板股票池的前排可靠性，统一处理缺口、成本及近涨停。表中验证和复查为前三 5 日胜率 / 收益中位数，单位 %。点版本看榜首、分档区间和其他期限。

| 实跑版本 | 修改逻辑 | 验证 | 复查 | 采用情况 |
|---|---|---:|---:|---|
| [历史归档](../../../../test/backtest_ref_morning_star_stats.json) | 旧持有期与股票池，原文件未给出完整版本映射 | — | — | 仅存档 |
| [S1](results/ref-s1-20261216/S1.md) | 检验原始排序在主板股票池的前排可靠性，统一处理缺口、成本及近涨停 | 45.67 / -1.53 | 40.00 / -2.40 | 研究选版 |

本批 `ref-s1-20261216`。保留单一参考版本，不据个别年份表现启用日更。

