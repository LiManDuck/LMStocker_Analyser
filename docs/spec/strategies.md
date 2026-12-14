# 策略清单与版本语义（前端展示）

> 前端只展示 6 个策略：tiger_capture / railroad_strategy / market_regime_strategy /
> weak_to_strong / offensive_intraday / bottom_volume_board。
> 12-1月动量、12-1周、52周新高 已从**前端展示**移除（后端代码保留，见 \`src/analysis/strategies/\`）。

| 策略 | name | 选股口径 | 前端展示 |
|---|---|---|---|
| 底部双涨停(虎捕) | tiger_capture | 双涨停间隔 + 回踩不破 + 横盘 + 剔除一字板 | ✅ 多版本回测 |
| 较顺向火车轨 | railroad_strategy | RPS120+RPS250 + 均线多头 + 小回撤 + 信号去重 | ✅ 8 版本 |
| 大盘阶段分析 | market_regime_strategy | 个股相对大盘的多窗口强弱 | ✅ 3 版本 |
| 弱转强(竞价) | weak_to_strong | 前期涨停 + 昨日绿线 + 竞价高开放量 | ✅ 3 版本 |
| 进攻型分时 | offensive_intraday | 1分钟脉冲 + 5维强弱分 | ✅ 1 版本 |
| 底部爆量首板(埋伏) | bottom_volume_board | 爆量首板 + 量能不萎缩 + 不破首板开盘 + 震荡 | ✅ 无常规回测（事后连板分析） |

## 回测版本语义

版本语义由 \`front/strategies/base.py:version_note()\` 从各 \`recall_answer/*/stats.json\` 的 config 自动翻译，前端在「历史回测」页展示（下拉当前版本 + 可展开全部版本）。

- **tiger_capture**：6 个版本
  - \`main_board__tiger_capture_v4\`：主板；双涨停间隔 10~90 日；破位容差 2%；中间高点容差 9.9%；横盘 20 日/振幅 12%；剔除一字板；回撤止损 8%；阴线止损 5%。
  - \`a_share__tiger_capture_v3\`：全A股；破位容差 5%；中间高点 9.9%；横盘；剔除一字板；回撤止损 8%。
  - \`a_share__tiger_capture_v2\`：全A股；中间高点容差 5%。
  - \`csi300__tiger_capture_v2/v3\`：沪深300 池。
  - \`csi300__tiger_capture_v1\`：初版（无中间高点/横盘过滤）。
- **railroad_strategy**：8 个参数组合（a_share_etf / csi300 × rps_sum 185/190 × dd 0.15/0.2/0.25 × h 0.8/0.85/0.9 × dedup 8/10 × sell open/close）。
- **market_regime_strategy**：3 个版本
  - v1：信号阈值 8；stop 退出；最大持有 40 日。
  - v2（csi300/a_share）：信号阈值 25；fixed_hold 20 日。
- **weak_to_strong**：a_share v1（持有 5 日）/ v2（持有 1 日）/ csi300 v1。
- **offensive_intraday**：a_share v1。
- **bottom_volume_board**：按用户要求不做常规回测；用 \`run_bottom_volume_recall.py --mode analyze\` 做事后连板分析，基线连板率约 14.6%（量比 3.0 约 15.2%）。

## 数据依赖（各策略）

- 日K（腾讯 fqkline，缓存）：全部策略。
- 分钟数据（新浪）：仅 offensive_intraday（单独触发，不进日更）。
- 9:25 竞价快照（东财 spot / 盘前分时）：仅弱转强实时脚本 \`run_weak_auction.py\`。

## 已知妥协

- 弱转强「爆量」：3 年历史日K 无竞价量，回测用当日全天量/前5日均量近似；实盘脚本用东财实时量比。
- 火车轨 RPS 用全市场横截面排名（\`_rps_lookup\`）；单股近似仅作兜底。
- 历史选股重算用「切片历史」模拟当日可见数据（\`run_recompute.py\`）；分钟策略不做历史重算。

## 参考仓策略（后端已实现，前端未展示）

共 19 个：Sequoia-X 6 个技术策略 + KHunter 13 个，外加上定增公告脚本 ref_sequoia/private_placement.py。
接口：compute() / generate_signals()；可用 registry.list_strategies() 查看；registry.run_momentum_scan(universe, strategy_names=[...]) 运行。
ref_rps_breakout 的 RPS 与 ref_low_stabilize 的全市场动量排名由 registry 注入（build_site 未使用它们）。
