# 主升低吸(KHunter)

[总表](../../README.md) · [KHunter](https://github.com/ling-0729/KHunter) · [算法](../../../../src/analysis/strategies/ref_khunter/strategies.py) · [页面](https://tocker-front.limanduck.workers.dev/#/ref_main_uptrend_dip_buy/study)

## 信号和评分

一拉(近60日 swing high 涨幅30~100%，前45日低点L) → 二调(回撤≥18%且不破L、<一拉涨幅-8%) → 突破R(阳线≥5%、收>R、超出≤2%、量比≥1.8、收>MA5)。按形态量比从高到低排序。摆动高低点随观察窗口变化，仅按当日可见窗口确认。

## 变化历史

本轮研究目的为检验原始排序在主板股票池的前排可靠性，统一处理缺口、成本及近涨停。表中验证和复查为前三 5 日胜率 / 收益中位数，单位 %。点版本看榜首、分档区间和其他期限。

| 实跑版本 | 修改逻辑 | 验证 | 复查 | 采用情况 |
|---|---|---:|---:|---|
| [历史归档](../../../../test/backtest_ref_main_uptrend_dip_buy_stats.json) | 旧持有期与股票池，原文件未给出完整版本映射 | — | — | 仅存档 |
| [S1](results/ref-s1-20261216/S1.md) | 检验原始排序在主板股票池的前排可靠性，统一处理缺口、成本及近涨停 | 50.00 / -0.01 | 43.52 / -1.61 | 研究选版 |

本批 `ref-s1-20261216`。保留单一参考版本，不据个别年份表现启用日更。

