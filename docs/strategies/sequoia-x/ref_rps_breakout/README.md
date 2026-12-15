# RPS突破(Sequoia-X)

[总表](../../README.md) · [Sequoia-X](https://github.com/sngyai/Sequoia-X) · [算法](../../../../src/analysis/strategies/ref_sequoia/strategies.py) · [页面](https://tocker-front.limanduck.workers.dev/#/ref_rps_breakout/study)

## 信号和评分

RPS120>=90（主板截面）+ 收盘≥120日滚动最高*0.90。按120 日 RPS从高到低排序。强度需用同期主板截面，异常缺价会改变百分位。

## 变化历史

本轮研究目的为检验原始排序在主板股票池的前排可靠性，统一处理缺口、成本及近涨停。表中验证和复查为前三 5 日胜率 / 收益中位数，单位 %。点版本看榜首、分档区间和其他期限。

| 实跑版本 | 修改逻辑 | 验证 | 复查 | 采用情况 |
|---|---|---:|---:|---|
| [历史归档](../../../../test/backtest_ref_rps_breakout_stats.json) | 旧持有期与股票池，原文件未给出完整版本映射 | — | — | 仅存档 |
| [S1](results/ref-s1-20261216/S1.md) | 检验原始排序在主板股票池的前排可靠性，统一处理缺口、成本及近涨停 | 47.93 / -0.36 | 39.56 / -4.35 | 研究选版 |

本批 `ref-s1-20261216`。保留单一参考版本，不据个别年份表现启用日更。

