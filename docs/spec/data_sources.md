# 数据来源与调用限制

各策略的依赖数据形式（确认）：

| 数据 | 形态/字段 | 用途 | 来源与函数 | 限制/策略 |
|---|---|---|---|---|
| 日K历史 | 每只 ~800 根 OHLCV + dates | 所有策略的选股/回测 | 腾讯 fqkline；\`src/data/history_fetcher.py\` | 无严格配额；并发 20，UA 池；缓存 \`cache/history_deep\`；缓存过期/落后自动重取；\`--force-history\` 全量重拉 |
| 1分钟数据 | 每分钟 OHLCV | offensive_intraday | 新浪 \`download_minute_data.py\` / 东财 | 约 50s/只，极严限流；**不纳入日更**，单独触发 |
| 涨停/跌停池 | 代码/名称/连板数/封单/行业 | 大盘视图、弱转强候选参考 | 东财 \`stock_zt_pool_em\` / \`stock_zt_pool_dtgc_em\` | 每个交易日 1~2 次调用；SQL 增量（已有日期跳过），每次 sleep 0.5s |
| 板块/概念列表 | 名称 | 板块/概念映射 | 东财 \`stock_board_*_name_em\`，回退同花顺 | 东财 push2 易 502，自动重试+回退 |
| 概念排行（多周期） | 即时/3/5/10/20日排行 | 大盘「热门概念」 | 同花顺 \`stock_fund_flow_concept_ths\` | 每周期一次调用（共 5 次），单次约 10~15s；失败重试 |
| 行业资金流 | 流入/流出/净额 | 板块资金流排行 + 全市场成交额 | 同花顺 \`stock_fund_flow_industry_ths\` | 每次约 30s；优先于东财 |
| 指数日线 | OHLCV + 成交额 | 大盘 K 线 | 东财 \`index_zh_daily_em\` → 新浪 \`index_zh_daily_sina\` | 东财限流时回退新浪（新浪无成交额，用本地 amount_history 补） |
| 全市场快照 | 现价/换手/成交额/市值/量比 | 主表 | 东财 \`stock_zh_a_spot_em\` | push2 IP 限流严重（约 5 分钟起，反复更久）；失败不影响策略主流程 |
| 交易所名录 | 代码/名称/行业/股本 | 股票主表 | 上交所 / 深交所接口 | 深交所 SSL 易 EOF；4 次重试 + 合并旧数据防覆盖 |
| 9:25 实时行情 | 今开/昨收/现价/成交量 | 弱转强实时（高开判定） | 腾讯 \`qt.gtimg.cn/q=<symbols>\` 批量（每批 ≤60） | 无严格配额；9:25 竞价结束即返回竞价结果价/量；带 8s 硬超时 + 并发 |
| 竞价成交量 | 当日 09:30 那根（=集合竞价量）+ 前 4 日 | 弱转强量比 | 腾讯 \`web.ifzq.gtimg.cn/appstock/app/day/query\` | 只返回近 5 个交易日；量比 = 今日竞价量 / 前 N 日竞价均量（本仓用 09:30 根量） |

> 全局约定：所有网络请求清除代理环境变量（\`NO_PROXY=*\`，并 pop 掉 HTTP(S)_PROXY）；akshare 请求失败带重试与回退。

## 调用策略

- **日更**（16:00）：先主表/快照（失败不阻塞）→ 市场数据（增量）→ 日K（\`--force-history\` 全量/或按缓存）→ 站点构建。
- **增量优先**：涨停池按日期增量；概念排行按天存文件；历史选股按数据日累积不删除。
- **强制重算**：\`run_recompute.py --force\` 覆盖指定历史日期；\`--force-history\` 覆盖日K缓存。
- **限流保护**：东财与同花顺调用之间都带 sleep；指数/概念失败自动重试或回退。

## 数据文件

\`\`\`
cache/history_deep/<symbol>.json     日K缓存（code/sh|sz|bj 前缀）
cache/market/limit_pool_history.json 涨跌停池（按日增量）
cache/market/boards.json             行业/概念板块列表
cache/market/concept_rank_<date>.json 概念排行快照（含 5 周期）
cache/market/fund_flow_<date>.json   行业资金流
cache/market/amount_history.json     全市场成交额（按日期累积）
cache/market/stock_concept_map.json  个股→概念映射（若可用）
cache/a_share_list.json              股票代码/名称缓存（主表保存时合并，不缩小）
\`\`\`
