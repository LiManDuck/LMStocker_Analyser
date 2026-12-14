# 参考项目

两个参考仓已克隆到 \`reference_repo/\`（**不入 git**）：\`Sequoia-X\` 与 \`KHunter\`。

## Sequoia-X（sngyai/Sequoia-X）

- 定位：A 股量化选股系统（面向飞书推送）。
- 结构：\`sequoia_x/data/{engine,providers/*,selection}.py\`（TickFlow/BaoStock/AkShare/Tushare + SQLite 存储）、
  \`sequoia_x/strategy/*\`（7 个策略）、\`notify/feishu.py\`、\`main.py\`（\`--backfill\`/\`--sync-only\`）。
- 策略（仅选股逻辑）：
  - **TurtleTrade**：20日新高突破 + 成交额>1亿 + 阳线真涨（防诱多），按流通市值排序。
  - **MaVolume**：MA5 上穿 MA20 + 当日量 > 20日均量 1.5 倍。
  - **HighTightFlag**：40日涨幅>60% + 近10日振幅<15% + 缩量（量<20日均量0.6倍）。
  - **LimitUpShakeout**：昨涨停 + 今收阴 + 放量>昨量2倍 + 不破昨收。
  - **UptrendLimitDown**：上升趋势（昨MA20>MA60）+ 今日放量跌停。
  - **RpsBreakout**：RPS120 ≥ 90 + 收盘≥120日滚动最高价×0.90。
  - **PrivatePlacement**：近7日定向增发公告（公告类）。
- 可借鉴：provider 抽象、SQLite 存储、\`--backfill\`/\`--sync-only\` 增量同步、向量化写法。

## KHunter（ling-0729/KHunter）

- 定位：技术形态选股 + 调度 + Web + 交易模块（本仓只抽取选股逻辑，不引入交易/分仓）。
- 结构：\`strategy/\`（策略基类 + 15+ 策略 + 形态库/匹配器 + 并行执行器 + 注册表）、
  \`stock_analyzer/\`、\`scheduler/\`、\`web/\`、\`data/\`、\`tools/\`。
- 策略文件（供后续实现参考）：\`golden_triangle_strategy.py\`、\`immortal_guidance_strategy.py\`、
  \`low_stabilize_strategy.py\`、\`resistance_breakout.py\`、\`main_uptrend_dip_buy_strategy.py\`、
  \`morning_star.py\`、\`leader_strategy.py\`、\`new_stock_drawdown_strategy.py\`、\`multi_golden_cross.py\`、
  \`limit_up_pullback_strategy.py\`、\`oversold_rebound_strategy.py\`、\`multi_party_cannon.py\`、
  \`strategy_2560_selection.py\`；disabled：w_bottom / panic_reversal / golden_cross_not_green / low_td9。
- 可借鉴：\`pattern_library\` / \`pattern_feature_extractor\` 的形态抽象、parallel_strategy_executor、\`selection_date\` 参数。
