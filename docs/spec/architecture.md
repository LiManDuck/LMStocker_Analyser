# 架构总览

## 分层

\`\`\`
config/                     股票池 / 策略参数 / 邮件配置
src/data/                   行情与市场数据获取
  history_fetcher.py          日K（腾讯 fqkline，磁盘缓存 cache/history_deep）
  minute_fetcher.py           1分钟数据 / 9:25 竞价
  market_data.py              涨跌停池 / 板块概念 / 资金流 / 指数日线
  stock_master.py             股票主表 / 当日快照 / 全市场成交额
src/analysis/strategies/    策略插件（base.Strategy 子类 + registry 注册）
src/analysis/               回测与筛选公共逻辑
front/                      静态站点生成
  strategies/                 每个策略的页面生成器（选股 / 历史 / 回测）
  build_site.py               CLI：加载数据 → 生成 data/*.json → 复制模板
  market.py                   大盘视图数据
  templates/                  index.html + app.js + style.css（纯静态 SPA，ECharts CDN）
run_daily_update.py         一键日更（数据 + 站点 + 部署 + 邮件）
run_recompute.py            按策略/起始日期重算历史选股
run_weak_auction.py         9:25 弱转强弱竞价实时选股
\`\`\`

## 数据流（每日）

1. \`sync_stock_data.py\`：交易所主表（板块/行业）+ 当日快照（换手/成交额/市值）。
2. \`sync_market_data.py\`：涨停/跌停池（增量，多日）、板块、概念排行（5周期）、资金流、指数日线。
3. \`front/build_site.py\`：
   - 读取日K历史（\`--force-history\` 全量重拉，否则用缓存；缓存有过期校验）；
   - 调用每个策略 \`compute()\` 得到今日选股；
   - 写入 \`data/<策略>/selection.json\` 与 \`history/<数据日>.json\`；
   - 从既有 recall_answer 产物生成多版本 \`backtest.json\`；
   - 生成 \`changes.json\`（近 N 日命中矩阵）、\`market.json\`、\`site.json\`。
4. \`npx wrangler deploy\` 部署；完成后可发 QQ 邮箱日报。

## 策略插件

\`src/analysis/strategies/base.py\` 定义 \`Strategy\`：

- \`compute(code, history, benchmark_closes) -> StrategyResult | None\`：实时选股（用最新数据）。
- \`generate_signals(code, history, benchmark_closes) -> List[StrategySignal]\`：历史信号枚举（回测用）。
- 注册在 \`registry.py\` 的 \`STRATEGY_REGISTRY\`；前端生成器注册在 \`front/strategies/__init__.py\` 的 \`GENERATOR_CLASSES\`（侧边栏顺序）。

\`front/strategies/base.py\` 的 \`BaseGenerator\` 负责把 \`StrategyResult\` 转成前端 JSON，并可被策略生成器覆盖。

## 前端数据契约

- \`selection.json\`：\`{strategy, display, scan_date, count, stocks[], benchmark?, note?}\`；
  \`stocks[i]\` 含 \`code/name/price/score/detail/values/kline/marks/lines/intraday\`。
- \`history/<date>.json\` 与 selection 同结构；\`changes.json\` 是近 N 日命中矩阵。
- \`backtest.json\`：\`versions[{tag,label,note,stats,columns,rows}]}\`；每行可带 \`kline\` 与买/卖日期字段。
- \`kline\`：\`{dates,open,high,low,close,volume,ma?}\`；\`ma\` 为基于完整历史计算后再切片的均线（如轨道）。

## 增量与重算

- 默认：\`run_daily_update.py\` 只刷新当日选股，历史文件按数据日期累积、**不删除**。
- 强制重算：\`run_recompute.py --strategies ... --start-dates ... --force\`（见 \`docs/spec/scripts.md\`）。
- 回测数据仅在 recall_answer 有新产物时更新（\`front/build_site.py\` 每次读取现有产物，不重跑回测）。

## 定时任务（本机）

通过 LaunchAgents 安装（HTTP GUI 会话）：

- \`com.lmstocker.weakauction\`：工作日 09:25 → \`run_weak_auction.py --deploy\`
- \`com.lmstocker.daily\`：工作日 16:00 → \`run_daily_update.py --deploy --email\`

plist 位于 \`~/Library/LaunchAgents/\`；日志在 \`logs/auction.log\`、\`logs/daily.log\`。
