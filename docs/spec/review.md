# 项目 Review（2026-12-15）

> 范围：数据获取、存储、策略实现、前端数据链路、脚本调度。

## 已发现并修复

| # | 问题 | 影响 | 修复 |
|---|---|---|---|
| 1 | 深交所名录抓取失败时仅覆盖为沪市 2318 只 | 全市场池被污染 | save_master 改为合并 + 数量校验（<80% 告警），交易所抓取 4 次重试；a_share_list.json 也合并保存 |
| 2 | 日K缓存只按文件 mtime 7 天过期 | 数据停在旧日期但被当新数据用 | 增加数据新鲜度校验（最后一根 K 线落后 >2 天即过期）；一键日更默认 --force-history 全量重拉 |
| 3 | 回测 K 线截取最近 120 天 | 历史交易买卖点落在窗口外，图上无买卖点 | 新增 kline_window_payload（按交易日期窗口），build_site 默认读 800 根日K |
| 4 | 选股历史文件命名用「运行日期/信号日期」 | 非交易日/回测兜底日期导致文件错位、重复 | 统一改为「数据日期」(最后一根 K 线日期) |
| 5 | 历史兜底选股未过滤股票池 | 混入创业板/科创板 | _selection_from_history 过滤 universe |
| 6 | main_uptrend_dip_buy 用全量 swing high 判窗口内候选 | generate_signals 引入未来函数 | 只使用 j <= i - sw 的 swing high |
| 7 | 回测未注入 RPS / 全市场动量排名 | railroad/ref_rps_breakout 条件被跳过或失效、ref_low_stabilize 永不出信号 | StrategyBacktester.run 增加注入 |
| 8 | 大盘视图混入晚于数据日的涨跌停/概念戳（凌晨多抓到未收盘数据） | 图表日期和数据日不一致 | build_market_payload 按数据日期过滤 limit/概念 |
| 9 | akshare 请求可能长时间无返回（一次构建卡 18 分钟） | 日更被拖死 | market_data._retry 增加 daemon 线程硬超时；指数接口 15s |
| 10 | 新股历史不足请求 count 时每次重拉，慢网络下卡死 | build 卡在 aiohttp | history_fetcher 接受「未过期但短于 count」的缓存 |

## 仍需注意（未修复/妥协）

- **参考策略未接前端**：19 个参考策略只在 registry，前端仍 6 个主策略。
- **数据源限制**：ref_leader 缺封板时间/换手率/市值（只按K线近似）、Sequoia TurtleTrade 成交额用 volume×100×close 近似、ref_low_stabilize 的 TD 九转是简化的买入线状态机。
- **性能**：ref_oversold_rebound / ref_immortal_guidance 的 generate_signals 逐日重算指标（O(n²)），做全市场回测会慢。
- **存储**：仍是 JSON 文件；数据量增大后建议迁移 SQLite（参考 Sequoia-X），需按日期增量与索引。
- **交易日历**：依赖数据源自身交易日；尚未接入官方交易日历，节假日/凌晨抓数靠数据日期过滤兜底。
- **offensive_intraday**：1 分钟数据极慢，不进日更（已有文档说明）。
- **QQ 邮箱**：.env 未配置时发送会被跳过（只记录 WARNING）。
