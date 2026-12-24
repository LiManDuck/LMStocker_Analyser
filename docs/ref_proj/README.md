# 参考项目

[2026-12-24 沪深主板数据源与回测框架](2026-12/market-tools.md) 比较 RQData、天勤、vn.py、WonderTrader 和 CTP，附[竞价及分钟覆盖实测](2026-12/market-checks.md)。候选服务尚未接入。

[2026-12-16 全主题筛查与源码精读](2026-12/README.md) · [策略总表](../strategies/README.md)

[2026-12-15 扩展阅读](2026-12-15.md) 包括行情看板、游资复盘、QFO、Alphalens、Qlib 及其在本仓的取舍。另已克隆 QFO 与 Alphalens。

本地最早克隆到 \`reference_repo/\`（**不入 git**）：\`Sequoia-X\` 与 \`KHunter\`。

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

## 本仓实现状态（2026-12-15）

已按本仓 base.Strategy 接口实现并注册 **19 个参考策略**（只选股，无交易/通知模块）：

- **Sequoia-X**（src/analysis/strategies/ref_sequoia/）
  - ref_turtle_trade / ref_ma_volume / ref_high_tight_flag / ref_limit_up_shakeout / ref_uptrend_limit_down / ref_rps_breakout（RPS120 截面，注入方式同火车轨）
  - private_placement.py：定增公告事件（stock_qbzf_em，非 K 线策略，未注册进 Strategy）
- **KHunter**（src/analysis/strategies/ref_khunter/）
  - ref_morning_star / ref_multi_party_cannon / ref_new_stock_drawdown / ref_2560 / ref_multi_golden_cross / ref_resistance_breakout / ref_golden_triangle / ref_limit_up_pullback / ref_main_uptrend_dip_buy / ref_oversold_rebound / ref_low_stabilize / ref_immortal_guidance / ref_leader

数据限制与妥协：
- Sequoia-X TurtleTrade 需要「成交额」，本仓日K只有 volume → 用 volume(手)x100xclose 近似；
- KHunter 部分策略需要 tushare limit_list_d 的封板时间/换手率/流通市值 → ref_leader 只能按 K 线近似（严格二板、温和放量、非一字、近10日无其他涨停）；
- ref_low_stabilize 需要全市场 20 日动量倒数前 200：由 registry.run_momentum_scan 注入 make_momentum_lookup；
- 这些参考策略暂未加入前端页面（前端仍只展示 6 个主策略），只作为后端策略可用。
