# A股主板量化选股系统

[正式站](https://tocker-front.limanduck.workers.dev/) · [系统架构](docs/spec/architecture.md) · [2026-12-21 代码审查](docs/reviews/2026-12-21/README.md) · [待修项与验收](ai-work/审查待办_2026-12-21.md)

> 2026-12-21 已结束自 12 月 17 日起挂起的旧收盘任务，迁移两项定时入口并补上部署模块缺失的导入。12 月 18 日盘前预筛错用 16 日日线，保留该日原件作异常样例。排程和发布状态见[运行手册](docs/spec/scripts.md)。

本仓研究沪深主板股票在出现量价信号后的走势。所有策略的选股、排名、历史回测和后续跟踪仅覆盖沪市 60xxxx、深市 00xxxx 的主板股票。行情采集可覆盖其他市场，沪深 300 作为默认基准。

[策略总表](docs/strategies/README.md) 收录各策略说明和逐版报告。十一个主策略按日更新，两个 Tiger 变体归在同一分类，19 项移植和 5 项 Astra 在正式站按来源折叠。日更跳过参考。先看 [文档导航](docs/README.md)、[前排与分档复核](docs/research/rank-p5-20261216/README.md)、[研究报告与失效案例](docs/spec/factor_study.md)、[数据来源与可选权限](docs/spec/data_sources.md)、[运行手册](docs/spec/scripts.md) 和 [前端复盘方法](docs/spec/frontend.md)。本轮已经查看过 2026 年走势，复查结果仅代表历史观察。

竞价弱转强以信号当天开盘为模拟买点，其余策略以信号日后首个交易日开盘为模拟买点，买入次日才能卖出。旧批次保留原计算方法。见[分时研究和次日重算](docs/research/minute-20261216/README.md)。历史分钟库为 `cache/minute_history.sqlite3`，近期为 `cache/observations.sqlite3`。来源、取数与复用示例见[分钟数据](docs/spec/data_sources.md#历史分钟档案)。

[Tiger 总回测](https://tocker-front.limanduck.workers.dev/#/tiger) 记录 2023-12-19 至 2026-12-18 的主板全量信号。可按版本、年份、形态与原名次筛选。J3/E2 完整观察 262 笔，2 笔区间最高达到次日开盘价的 3 倍，8 笔达到 2 倍。[参数与实验规范](docs/spec/strategy_versions.md)适用于全仓。详见[总报告](docs/research/tiger-v3-20261221/README.md)和[逐笔记录](docs/research/tiger-v3-20261221/signals.csv)。

[短线看盘](https://tocker-front.limanduck.workers.dev/#/sentiment) 按[仓库概念表](config/concepts.json)汇总每日涨停、月度曲线和历史妖股，可切换细分概念与行业。[主升浪总览](https://tocker-front.limanduck.workers.dev/#/trend) 按量化火车轨汇总年内信号。见[计算方法](docs/spec/panorama.md)与[新回测](docs/research/strategy-grid-20261221/README.md)。运行 `python -m scripts.daily.refresh_tracking` 只刷新最近一个月的选股走势，`--offline` 使用本地行情。

[大盘轮动](https://tocker-front.limanduck.workers.dev/#/market) 可查近 20 个交易日、近 12 个月的行业和概念排名。[超买超卖](https://tocker-front.limanduck.workers.dev/#/rsi) 独立展示行业和概念指数 RSI。[各策略回测](https://tocker-front.limanduck.workers.dev/#/lab) 支持按月、日、年核对原始排名与逐笔结果。普通历史选股从信号收盘观察，回测从次日开盘计算。弱转强以信号当日开盘为起点。点击股票，查看该策略的关键价位、信号和后续走势。详见[页面说明](docs/spec/frontend.md)。

## 策略总览

| 策略 | 名称 | 说明 |
|------|------|------|
| MA60 趋势择时 | 进攻/超防守 | 沪深300 收盘价 vs MA60，牛市高动量+高成长，熊市低波动+低PB+高ROE |
| momentum_12_1 | 12-1 月动量 | 过去12个月(刨除最近1个月)经典动量，沪深300 基线调整（仅后端，前端已隐藏） |
| momentum_12_1_weekly | 12-1 周动量 | 同上，周尺度（仅后端，前端已隐藏） |
| fifty_two_week_high | 52周新高距离 | George-Hwang 经典变体（仅后端，前端已隐藏） |
| conditional_strength | 三态条件强度 | [V1](docs/strategies/core/conditional_strength/README.md) 在三态达标后按箱宽、振幅、强涨次数与波动率过滤，保留 R2a 收益对照 |
| tiger_capture / tiger_strategy | [Tiger 策略](docs/research/tiger-v3-20261221/README.md) | 底部双涨停 J3 与底部震荡向上 E2，按首板放量筛选，合并去重统计 60 日最高倍数分布 |
| railroad_strategy | 量化火车轨 | 陶博士 SXHCG 公式：RPS120+RPS250 + 均线多头 + 小回撤 + 右侧趋势 |
| market_regime_strategy | 大盘阶段分析 | 按5/10/15/30日划分大盘(下跌/震荡/上升)，选出抗跌/进攻/共振的强势票 |
| weak_to_strong | 弱转强(竞价) | 昨日阴线、近期涨停和今日高开，日线研究与早盘竞价快照单列 |
| offensive_intraday | 进攻型分时 | [三分钟量价波](docs/strategies/core/offensive_intraday/README.md)逐波核对量能和回吐。W1 当天、W3 三日分榜，附 5 / 10 日封板筛选 |
| index_rebound | 止跌后进攻 | 指数加速下跌时横住，确认企稳后量价加速，过滤金融与石油权重 |
| volume_rally | [放量急拉](docs/strategies/core/volume_rally/README.md) | 急拉放量后持续站上黄线，按强度排位 |
| bottom_surge | 底部放量异动 | 天量突破与一分钟陡升，按概念跟踪 |
| bottom_volume_board | 底部爆量首板 | 底部爆量涨停首板+量能不萎缩+不破首板开盘+震荡未加速，观察量能维持与低点抬升 |

> 参考仓策略：已将 Sequoia-X 的 6 个技术策略 + KHunter 的 13 个策略按本仓接口实现并注册（只做选股，不含交易/分仓），
> 另含 Sequoia-X 定增公告脚本。清单见 [docs/spec/strategies.md](docs/spec/strategies.md) 与 [docs/ref_proj/README.md](docs/ref_proj/README.md)。

## 早期 MA60 趋势实验（历史记录，口径与当前主板研究不同）

> 2026-12-21 复核发现旧回测存在清仓净值重置问题。以下原数字与后面的历史参数表仅用于追溯，不能据此评价收益或选择参数。

~~~
沪深300 > MA60 => 牛市 => 进攻模式（高动量 + 高成长）
沪深300 < MA60 => 熊市 => 超防守模式（低波动 + 低PB + 高ROE + 小回撤）
~~~

- 止损: 单只 -5%
- 持仓: 最多6只，7个交易日调仓
- 回测(2024-01-02 ~ 2026-05-13): +92.80%收益，16.5%最大回撤，51.9%胜率，超额+45.20%

## 当前计算入口

在分析仓根目录运行 `python -m scripts` 列出全部正式命令，`python -m scripts daily` 只看日常任务。启动方式和分类见[脚本快速入门](scripts/README.md)。

| 要做的事 | 入口 |
|---|---|
| 选股、刷新、查看当日数据 | `scripts/daily/run_daily_update.py` 调用 `front.build_site --strategies daily`，竞价另走 `scripts/daily/run_weak_auction.py` |
| 变更日更版本与研究批次 | [research.json](config/research.json) 与 [版本规范](docs/spec/strategy_versions.md)。登记、实跑、冻结、导出、重刷历史各自独立 |
| 复核普通日线、弱转强与两项分钟策略 | `scripts/study/run_strategy_grid.py` 的 daily、auction、minutes 和 archive |
| 复核 Tiger 与进攻分时 | `scripts/study/run_tiger_study.py` 的 60 日分布和 `scripts/study/run_pulse_study.py` 的三日触板与可卖收益 |
| 原始插件及兼容实验 | `src/analysis/strategies/registry.py` 提供通用扫描。`main.py` 的 MA60、固定持有期及原始插件不覆盖正式站全部口径 |

策略信号从 [research_signals.py](src/analysis/research_signals.py) 分派，进攻分时在收盘选股使用双榜，竞价独立取报价。参考策略和 Astra 的加入条件、版本和路径见[架构](docs/spec/architecture.md)。

## 股票池与数据

`main_board` 为默认范围。传入其他范围时，策略入口只使用其中的沪深主板股票。数据采集范围由 `config/stock_universe.py` 和各采集脚本单独控制。

日度选股需历史行情（近三年 OHLCV，`cache/history_deep/`）+ 股票主数据与快照：

```bash
# 一键日更：同步数据 + 重建前端（--deploy 自动部署 Cloudflare）
python -m scripts.daily.run_daily_update

# 同步股票主表(板块/行业/股本) + 当日快照(换手率/成交额/市值)
python -m scripts.data.sync_stock_data

# 大盘/板块/概念：涨跌停池 + 行业/概念板块 + 板块资金流
python -m scripts.data.sync_market_data --days 6

# 已有日线与历史分片时，可在对应策略上重建回放。会写正式目录与本机选股库
python -m front.build_site --offline --strategies railroad_strategy --replay-days 250 --out ../LMStocker_front

# 9:25 弱转强竞价扫描（写入、发信并部署）
python -m scripts.daily.run_weak_auction --deploy --email

# 一键日更 + QQ邮箱日报（依赖 .env 的 EMAIL_ADDRESS / EMAIL_PASSWORD）
python -m scripts.daily.run_daily_update --deploy --email
```

本机 **LaunchAgents** 通过相对符号链接 `script -> scripts` 运行下列命令。保留该链接以兼容原排程。

- 工作日 09:25 执行 `python -m script.daily.run_weak_auction --deploy --email`
- 工作日 16:00 执行 `python -m script.daily.run_daily_update --deploy --email`

plist 位于 `~/Library/LaunchAgents/com.lmstocker.weakauction.plist` / `com.lmstocker.daily.plist`，
日志写 `logs/auction.log` / `logs/daily.log`。数据源调用限制与重试策略见 [docs/spec/data_sources.md](docs/spec/data_sources.md)。

- 主表：`cache/stock_master.json`（code/名称/板块/行业/股本/上市日期）
- 快照：`cache/snapshot/<YYYY-MM-DD>.json`（现价/涨跌幅/换手率/成交额/总市值/流通市值）
- 日线使用文件缓存，板块、分钟、首笔量与研究快照使用 SQLite，前端按需读取压缩数据。

## 从已有工作区开始

需要 Python 3.10 或更高版本。先核对本地缓存、相邻静态仓和两个排程，再按[运行手册](docs/spec/scripts.md)操作。首次安装基础依赖用 `python -m pip install -r requirements.txt`，复现历史抽样另见 `scripts/requirements-research.txt`。本机行情数据库和已冻结原始研究不随 Git 同步。

```bash
# 对已有日线做一次小样本离线检查
target=$(mktemp -d)
python -m front.build_site --offline --strategies daily --limit 28 --out "$target"
python -m unittest discover -s test -p 'test_*.py'
node --test test/test_*.js
```

[邮件说明](EMAIL_SETUP.md)区分正式日报和早期 MA60 邮件。不要用历史 `--end-date` 在正式目录补一小段回放，可能影响之后的活动记录。详见[待办](ai-work/审查待办_2026-12-21.md)。

## 兼容命令与旧实验

| 模式 | 命令 | 说明 |
|------|------|------|
| 手动分析 | python main.py --mode analysis | 立即执行一次 MA60 分析 |
| 守护进程 | python main.py --mode daemon | 定时自动分析+发邮件 |
| 发送邮件 | python main.py --mode email | 发送最近一次分析报告 |
| 多策略选股 | python main.py --mode momentum | 多策略扫描 + 一键邮件前100只 |
| 策略回测 | python main.py --mode backtest | 各策略信号买入持有N日统计 |

### 多策略选股（一键邮件）

~~~
python -m scripts.report.send_momentum_report                        # 默认主板，前100只，发邮件
python -m scripts.report.send_momentum_report --strategies tiger_capture,market_regime_strategy
python -m scripts.report.send_momentum_report --limit 50 --no-send   # 小样本验证，不发邮件
~~~

### 通用固定期回测

此命令对弱转强仍按下一交易日买入，且不生成进攻分时三日和 Tiger 六档统计。正式口径请查看上表所列专项研究。

~~~
python -m scripts.backtest.run_strategy_backtest                                   # 通用固定期，默认主板，输出到 test/
python -m scripts.backtest.run_strategy_backtest --strategies tiger_capture --limit 50
python -m scripts.backtest.run_strategy_backtest --forward-days 10
~~~

### 主板走势研究

```bash
# 需先准备本地行情。指定未使用过的研究编号
python -m scripts.study.run_strategy_grid daily --run my-study-01
python -m front.study my-study-01 --out ../LMStocker_front
```

### 旧版专项回测复盘

~~~
# 刷新全A股深历史缓存（首次或缓存过期后）
python -m scripts.data.refresh_history

# tiger_capture 底部两次涨停（单日跌超8点卖出 + 逐股K线图）
python -m scripts.recall.run_tiger_capture_recall --universe csi300
python -m scripts.recall.run_tiger_capture_recall --universe main_board --history-count 800

# 量化火车轨回测复盘
python -m scripts.recall.run_railroad_recall --preset default --universe csi300

# 大盘阶段分析(市场时机相对强度)回测复盘
python -m scripts.recall.run_market_regime_recall --universe csi300 --threshold 25 --exit-mode fixed_hold --max-hold-days 20 --version v2

# 弱转强独立日线实验
python -m scripts.recall.run_weak_to_strong_recall --universe main_board --history-count 800

# 进攻型分时实验(阈值×前N 扫描 1/2日收益+涨停率)：先下分钟数据
python -m scripts.data.download_minute_data --universe main_board --limit 300 --sleep 1.2
python -m scripts.backtest.run_offensive_experiment --universe main_board --price-max 50
~~~

## 早期参数优化记录（MA60，未在本轮重新验证）

通过逐日模拟对比不同参数组合（2024-2026，576个交易日）：

### 持仓数量

| 数量 | 收益 | 最大回撤 | 结论 |
|------|------|----------|------|
| 5只 | +109.40% | 17.4% | 集中度过高 |
| 6只 | +131.99% | 11.8% | 最优 |

### 持仓周期

| 周期 | 收益 | 最大回撤 | 结论 |
|------|------|----------|------|
| 5天 | +86.13% | 25.4% | 交易成本过高 |
| 7天 | +131.99% | 11.8% | 最优 |
| 10天 | +69.13% | 16.0% | 反应迟钝 |

### 止损率

| 止损 | 收益 | 最大回撤 | 结论 |
|------|------|----------|------|
| -5% | +131.99% | 11.8% | 最优 |
| -7% | +101.96% | 22.5% | 亏损过深 |
| -10% | +99.78% | 23.1% | 回撤翻倍 |

## 前端静态站点（策略选股网页）

把各策略的**选股结果**与**历史回测**生成纯静态站，部署在 Cloudflare Workers（静态资源模式）：
<https://tocker-front.limanduck.workers.dev>

```bash
# 主策略生成到前端仓，含移植参考的人工全量刷新需显式选 all
python -m front.build_site --strategies daily --universe main_board --out /Users/a1-6/code/LMStocker_front

# 只刷新单个策略（其余策略数据保留）
python -m front.build_site --strategies tiger_capture --universe main_board
```

站点元数据包括 11 个主策略键、19 个移植策略和 5 个 Astra 研究。Astra 仅展示研究与导入的历史结果。主策略可对照参数版本、观察期、强度分层、月度表现和逐笔 K 线。普通跟踪采用信号收盘价，研究采用参考开盘价。详见 [生成器说明](front/README.md)。

## 技术栈

- 行情和存储包括腾讯日线、东财板块、新浪分钟、AKShare、SQLite 和压缩静态分片
- 分析: pandas, numpy
- 异步: aiohttp（并发获取股票数据）
- 通知: SMTP 邮件（QQ邮箱）
- 定时入口由 macOS LaunchAgents 调度，旧 MA60 守护进程另用 schedule

## 项目结构

| 路径 | 内容 |
|---|---|
| `config/`、`src/data/` | 主板筛选、策略开关、行情、分钟与归档存储 |
| `src/analysis/` | 信号、排序、截面、研究统计、专项策略及旧实验 |
| `src/notification/`、`src/scheduler/`、`src/visualization/` | 日报、旧进程调度与离线绘图 |
| `front/`、`../LMStocker_front/` | 模板和生成器、独立发布的静态产物 |
| [scripts/](scripts/README.md) | [脚本索引](docs/脚本索引.md)、收盘与竞价入口、手工研究 |
| `cache/`、`test/` | 运行缓存及研究快照、单元测试和部分历史导出 |
| `docs/`、`ai-work/` | 规范、研究、复核报告，原始需求、开发记录及后续修复项 |

## 文档

- 必读入口 / 约束 / 常用命令：[AGENT.md](AGENT.md)
- 设计文档：[docs/spec/architecture.md](docs/spec/architecture.md)、[data_sources.md](docs/spec/data_sources.md)、
  [frontend.md](docs/spec/frontend.md)、[strategies.md](docs/spec/strategies.md)、[scripts.md](docs/spec/scripts.md)、
  [review.md](docs/spec/review.md)
- 参考项目与已实现策略：[docs/ref_proj/README.md](docs/ref_proj/README.md)
- 后续任务与能力进化：[docs/todo/README.md](docs/todo/README.md)
- 旧版开发指导（保留历史）：docs/代码仓开发指导.md
- [各策略说明、版本历史与逐版结果](docs/strategies/README.md)

## 许可证

仅供学习交流，不构成投资建议。

