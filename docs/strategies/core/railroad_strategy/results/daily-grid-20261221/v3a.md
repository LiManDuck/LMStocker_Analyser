# railroad_strategy · v3a · daily-grid-20261221

[策略历史](../../README.md) · [本轮结论](../../../../../research/strategy-grid-20261221/README.md)

RPS > 185，回撤 ≤ 15%，偏好贴近 MA20

分别放宽回撤和移动双 RPS 门槛。D3 允许 25% 回撤，验证前三较好，复查前三 45.01% 低于 v3a 的 46.91%。保留 v3a。

价格窗口 2023-08-30 至 2026-12-18。主板日线。最早买入次日卖出。往返成本 0.10 个百分点。次一交易日开盘。入场后再过 5 个交易日收盘，净收益 =（收盘 ÷ 买价 − 1）× 100% − 成本，严格大于零为胜。开盘近板、停牌与未成熟不补位。

## 分期结果

各格为有效笔数 / 净胜率 / 净收益中位数，后两项单位为 %。原前三不补位。横线表示没有可算样本。

| 样本 | 信号 | 原榜首 | 原前三 | 全部 | 前三下十分位 % |
|---|---:|---|---|---|---:|
| 训练 | 827 | 151 / 42.38 / -1.70 | 396 / 42.93 / -1.55 | 784 / 42.35 / -1.67 | -10.96 |
| 验证 | 948 | 120 / 47.50 / -0.48 | 351 / 48.15 / -0.32 | 868 / 45.85 / -0.70 | -9.72 |
| 2026 复查 | 1265 | 216 / 49.07 / -0.18 | 582 / 46.91 / -0.63 | 1208 / 48.26 / -0.40 | -12.54 |
| 全期 | 3040 | 499 / 47.30 / -0.49 | 1365 / 46.52 / -0.68 | 2963 / 46.61 / -0.71 | -11.09 |

## 2026 年评分分层

训练期五等分切点为 41.03、49.15、55.64、62.62。同分不拆分。

| 档位 | 全部有效 / 命中率 % / 净收益中位数 % |
|---|---|
| 1 | 177 / 55.37 / 1.67 |
| 2 | 234 / 41.88 / -1.60 |
| 3 | 254 / 44.88 / -1.25 |
| 4 | 256 / 50.39 / 0.07 |
| 5 | 287 / 50.17 / 0.02 |

## 参数快照

```json
{
  "筛选": {
    "rps_sum_min": 185.0,
    "rps_mode": "cross_sectional",
    "rps_120_days": 120,
    "rps_250_days": 250,
    "c_above_ma20": true,
    "c_above_ma250_lookback": 30,
    "c_above_ma250_min_days": 25,
    "c_above_ma200_lookback": 30,
    "c_above_ma200_min_days": 25,
    "c_above_ma20_lookback": 10,
    "c_above_ma20_min_days": 9,
    "c_above_ma10_short_lookback": 4,
    "c_above_ma10_short_min_days": 3,
    "c_above_ma20_short_lookback": 4,
    "c_above_ma20_short_min_days": 3,
    "max_drawdown_20d": 0.15,
    "close_to_250d_high_min": 0.8,
    "ma20_rising_lookback": 5,
    "ma10_above_ma20_lookback": 5,
    "ma10_rising": true,
    "ma20_rising": true,
    "ma10_above_ma20": true,
    "use_sxhc42": true,
    "enable_turnover_filter": false,
    "max_turnover_rate": 10.0,
    "signal_dedup_bars": 8,
    "recent_days": 3,
    "min_avg_turnover": 0.0,
    "turnover_lookback": 20,
    "min_history_days": 270
  },
  "排序": {
    "算法": "rail",
    "去重交易日": 1,
    "评分规则": {
      "RPS": 40,
      "贴线": 35,
      "回撤": 25,
      "均线乖离上限": 0.15
    }
  }
}
```
