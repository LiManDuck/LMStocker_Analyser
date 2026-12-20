# A股主板量化选股系统

本仓研究沪深主板股票在出现量价信号后的走势。所有策略的选股、排名、历史回测和后续跟踪仅覆盖沪市 60xxxx、深市 00xxxx 的主板股票。行情采集可覆盖其他市场，沪深 300 作为默认基准。

[策略总表](docs/strategies/README.md) 收录各策略说明和逐版报告。十个主策略按日更新，两个 Tiger 变体归在同一分类，19 项移植和 5 项 Astra 在正式站按来源折叠。日更跳过参考。先看 [文档导航](docs/README.md)、[前排与分档复核](docs/research/rank-p5-20261216/README.md)、[研究报告与失效案例](docs/spec/factor_study.md)、[数据来源与可选权限](docs/spec/data_sources.md)、[运行手册](docs/spec/scripts.md) 和 [前端复盘方法](docs/spec/frontend.md)。本轮已经查看过 2026 年走势，复查结果仅代表历史观察。

竞价弱转强以信号当天开盘为模拟买点，其余策略以信号日后首个交易日开盘为模拟买点，买入次日才能卖出。旧批次保留原计算方法。见[分时研究和次日重算](docs/research/minute-20261216/README.md)。历史分钟库为 `cache/minute_history.sqlite3`，近期为 `cache/observations.sqlite3`。来源、取数与复用示例见[分钟数据](docs/spec/data_sources.md#历史分钟档案)。

[Tiger 总回测](https://tocker-front.limanduck.workers.dev/#/tiger) 记录 2023-12-19 至 2026-12-18 的主板全量信号。可按版本、年份、形态与原名次筛选。J3/E2 完整观察 262 笔，2 笔区间最高达到次日开盘价的 3 倍，8 笔达到 2 倍。[参数与实验规范](docs/spec/strategy_versions.md)适用于全仓。详见[总报告](docs/research/tiger-v3-20261221/README.md)和[逐笔记录](docs/research/tiger-v3-20261221/signals.csv)。

[短线看盘](https://tocker-front.limanduck.workers.dev/#/sentiment) 复盘每日涨停、年度月度概念曲线和历史妖股。[主升浪总览](https://tocker-front.limanduck.workers.dev/#/trend) 按量化火车轨汇总年内信号。见[计算方法](docs/spec/panorama.md)与[新回测](docs/research/strategy-grid-20261221/README.md)。运行 `python -m scripts.refresh_tracking` 只刷新最近一个月的选股走势，`--offline` 使用本地行情。

[大盘轮动](https://tocker-front.limanduck.workers.dev/#/market) 可查近 20 个交易日、近 12 个月的行业和概念排名。[各策略回测](https://tocker-front.limanduck.workers.dev/#/lab) 支持按月、日、年核对原始排名与逐笔结果。历史选股可看到信号收盘至最新收盘的变化，回测从次日开盘计算。点击股票，查看该策略的关键价位、信号和后续走势。详见[页面说明](docs/spec/frontend.md)。

## 策略总览

| 策略 | 名称 | 说明 |
|------|------|------|
| MA60 趋势择时 | 进攻/超防守 | 沪深300 收盘价 vs MA60，牛市高动量+高成长，熊市低波动+低PB+高ROE |
| momentum_12_1 | 12-1 月动量 | 过去12个月(刨除最近1个月)经典动量，沪深300 基线调整（仅后端，前端已隐藏） |
| momentum_12_1_weekly | 12-1 周动量 | 同上，周尺度（仅后端，前端已隐藏） |
| fifty_two_week_high | 52周新高距离 | George-Hwang 经典变体（仅后端，前端已隐藏） |
| conditional_strength | 三态条件强度 | 用三种市场状态下的条件成功率筛选，按过热程度重新排序，汇总行业与概念 |
| tiger_capture / tiger_strategy | [Tiger 策略](docs/research/tiger-v3-20261221/README.md) | 底部双涨停 J3 与底部震荡向上 E2，按首板放量筛选，合并去重统计 60 日最高倍数分布 |
| railroad_strategy | 量化火车轨 | 陶博士 SXHCG 公式：RPS120+RPS250 + 均线多头 + 小回撤 + 右侧趋势 |
| market_regime_strategy | 大盘阶段分析 | 按5/10/15/30日划分大盘(下跌/震荡/上升)，选出抗跌/进攻/共振的强势票 |
| weak_to_strong | 弱转强(竞价) | 昨日阴线、近期涨停和今日高开，日线研究与早盘竞价快照单列 |
| offensive_intraday | 进攻型分时 | [三分钟量价波](docs/strategies/core/offensive_intraday/README.md)逐波核对量能和回吐。W1 当天、W3 三日分榜，附 5 / 10 日封板筛选 |
| index_rebound | 止跌后进攻 | 指数加速下跌时横住，确认企稳后量价加速，过滤金融与石油权重 |
| bottom_surge | 底部放量异动 | 天量突破与一分钟陡升，按概念跟踪 |
| bottom_volume_board | 底部爆量首板 | 底部爆量涨停首板+量能不萎缩+不破首板开盘+震荡未加速，观察量能维持与低点抬升 |

> 参考仓策略：已将 Sequoia-X 的 6 个技术策略 + KHunter 的 13 个策略按本仓接口实现并注册（只做选股，不含交易/分仓），
> 另含 Sequoia-X 定增公告脚本。清单见 [docs/spec/strategies.md](docs/spec/strategies.md) 与 [docs/ref_proj/README.md](docs/ref_proj/README.md)。

## 早期 MA60 趋势实验（历史记录，口径与当前主板研究不同）

~~~
沪深300 > MA60 => 牛市 => 进攻模式（高动量 + 高成长）
沪深300 < MA60 => 熊市 => 超防守模式（低波动 + 低PB + 高ROE + 小回撤）
~~~

- 止损: 单只 -5%
- 持仓: 最多6只，7个交易日调仓
- 回测(2024-01-02 ~ 2026-05-13): +92.80%收益，16.5%最大回撤，51.9%胜率，超额+45.20%

## 策略插件架构

所有策略实现统一的 Strategy 接口（src/analysis/strategies/base.py），每个策略同时提供：
- compute(code, history, benchmark_closes) — 实时打分（用于选股/邮件）
- generate_signals(code, history, benchmark_closes) — 历史信号枚举（用于回测）

策略通过 src/analysis/strategies/registry.py 注册，参数在 config/strategy_config.py 可配置，
支持可选多个策略与策略无关的回测 pipeline。

### 大盘阶段分析策略（market_regime_strategy）

直接基于股票点数与大盘点数的波动，在 5/10/15/30 个交易日观察窗口上把大盘划分为三个阶段，
找出三种能力兼备的强势票：
- 大盘下跌时抗跌（股票跌幅小于大盘）
- 大盘震荡时进攻（股票自身仍上涨）
- 大盘上升时主动共振（股票涨幅不低于大盘）

### 主板版本研究

日更和回测通过 `src/analysis/research_signals.py` 共用版本，`config/research.json` 指定当前使用的信号与报告批次。虎捕 v4 与新增 R3 的差别、三态条件概率公式和全策略版本变化见 [策略说明](docs/spec/strategies.md)。

## 股票池与数据

`main_board` 为默认范围。传入其他范围时，策略入口只使用其中的沪深主板股票。数据采集范围由 `config/stock_universe.py` 和各采集脚本单独控制。

日度选股需历史行情（近三年 OHLCV，`cache/history_deep/`）+ 股票主数据与快照：

```bash
# 一键日更：同步数据 + 重建前端（--deploy 自动部署 Cloudflare）
python run_daily_update.py

# 同步股票主表(板块/行业/股本) + 当日快照(换手率/成交额/市值)
python sync_stock_data.py

# 大盘/板块/概念：涨跌停池 + 行业/概念板块 + 板块资金流
python sync_market_data.py --days 6

# 按策略/多个起始日期重算历史选股（默认增量，--force 覆盖）
python run_recompute.py --strategies tiger_capture,railroad_strategy --start-dates 2026-12-01,2026-12-05

# 9:25 弱转强竞价扫描（写入前端并部署）
python run_weak_auction.py --deploy

# 一键日更 + QQ邮箱日报（依赖 .env 的 EMAIL_ADDRESS / EMAIL_PASSWORD）
python run_daily_update.py --deploy --email
```

本机定时使用 **LaunchAgents**（macOS crontab 写入受限）：

- 工作日 09:25：`run_weak_auction.py --deploy`
- 工作日 16:00：`run_daily_update.py --deploy --email`

plist 位于 `~/Library/LaunchAgents/com.lmstocker.weakauction.plist` / `com.lmstocker.daily.plist`，
日志写 `logs/auction.log` / `logs/daily.log`。数据源调用限制与重试策略见 [docs/spec/data_sources.md](docs/spec/data_sources.md)。

- 主表：`cache/stock_master.json`（code/名称/板块/行业/股本/上市日期）
- 快照：`cache/snapshot/<YYYY-MM-DD>.json`（现价/涨跌幅/换手率/成交额/总市值/流通市值）
- 日线使用文件缓存，板块、分钟、首笔量与研究快照使用 SQLite，前端按需读取压缩数据。

## 快速开始

~~~
pip install -r requirements.txt

# 配置邮箱（可选）
cp .env.example .env
# 编辑 .env 填入 EMAIL_ADDRESS, EMAIL_PASSWORD, TO_EMAIL

# 执行分析
python main.py --mode analysis
~~~

## 运行模式

| 模式 | 命令 | 说明 |
|------|------|------|
| 手动分析 | python main.py --mode analysis | 立即执行一次 MA60 分析 |
| 守护进程 | python main.py --mode daemon | 定时自动分析+发邮件 |
| 发送邮件 | python main.py --mode email | 发送最近一次分析报告 |
| 多策略选股 | python main.py --mode momentum | 多策略扫描 + 一键邮件前100只 |
| 策略回测 | python main.py --mode backtest | 各策略信号买入持有N日统计 |

### 多策略选股（一键邮件）

~~~
python send_momentum_report.py                        # 默认 a_share,etf，前100只，发邮件
python send_momentum_report.py --strategies tiger_capture,market_regime_strategy
python send_momentum_report.py --limit 50 --no-send   # 小样本验证，不发邮件
~~~

### 策略回测

~~~
python run_strategy_backtest.py                                   # 全策略回测 csi300 输出到 test/
python run_strategy_backtest.py --strategies tiger_capture --limit 50
python run_strategy_backtest.py --forward-days 10
~~~

### 主板走势研究

```bash
# 需先准备本地行情。指定未使用过的研究编号
python run_factor_study.py --run my-study-01
python -m front.study my-study-01 --out ../LMStocker_front
```

### 旧版专项回测复盘

~~~
# 刷新全A股深历史缓存（首次或缓存过期后）
python refresh_history.py

# tiger_capture 底部两次涨停（单日跌超8点卖出 + 逐股K线图）
python run_tiger_capture_recall.py --universe csi300
python run_tiger_capture_recall.py --universe main_board --history-count 800

# 量化火车轨回测复盘
python run_railroad_recall.py --preset default --universe csi300

# 大盘阶段分析(市场时机相对强度)回测复盘
python run_market_regime_recall.py --universe csi300 --threshold 25 --exit-mode fixed_hold --max-hold-days 20 --version v2

# 弱转强独立日线实验
python run_weak_to_strong_recall.py --universe main_board --history-count 800

# 进攻型分时实验(阈值×前N 扫描 1/2日收益+涨停率)：先下分钟数据
python download_minute_data.py --universe main_board --limit 300 --sleep 1.2
python run_offensive_experiment.py --universe main_board --price-max 50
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

侧栏提供大盘、策略对照和 27 项策略。每项可查当日选股、历史选股、选股变化、后续走势和回测。主策略可对照参数版本、观察期、强度分层、月度表现和逐笔 K 线。普通跟踪采用信号收盘价，研究采用参考开盘价。详见 [生成器说明](front/README.md)。

## 技术栈

- 行情和存储包括腾讯日线、东财板块、新浪分钟、AKShare、SQLite 和压缩静态分片
- 分析: pandas, numpy
- 异步: aiohttp（并发获取股票数据）
- 通知: SMTP 邮件（QQ邮箱）
- 调度: schedule 定时任务

## 项目结构

~~~
├── main.py                     # 主入口
├── send_momentum_report.py     # 多策略选股一键邮件
├── run_strategy_backtest.py    # 策略回测（信号买入持有N日）
├── run_tiger_capture_recall.py # tiger_capture 专项回测复盘
├── run_railroad_recall.py      # 火车轨专项回测复盘
├── run_market_regime_recall.py  # 大盘阶段分析策略专项回测复盘
├── run_weak_to_strong_recall.py # 弱转强策略专项回测复盘
├── run_backtest_optimized.py   # MA60 策略回测脚本
├── run_recompute.py           # 按策略/起始日期重算历史选股
├── run_weak_auction.py        # 9:25 弱转强竞价扫描
├── run_daily_update.py        # 一键日更（数据+策略+前端+部署+邮箱）
├── refresh_history.py         # 刷新全A股深历史缓存
├── config/
│   ├── config.py               # 筛选参数（PE、止损、持仓数）
│   ├── backtest_config.py      # 回测参数
│   ├── strategy_config.py      # 各策略参数覆盖层
│   └── stock_universe.py       # 股票池 + 代码市场前缀映射
├── src/
│   ├── data/
│   │   ├── async_data_fetcher.py      # 异步数据获取（动量+波动率+回撤）
│   │   ├── history_fetcher.py         # 深历史OHLCV批量获取（磁盘缓存）
│   │   └── financial_report_fetcher.py # 财报数据（ROE、利润增长）
│   ├── analysis/
│   │   ├── stock_filter.py    # 三种评分模式（基础/进攻/超防守）
│   │   ├── market_analyzer.py # MA60趋势检测 + 模式切换
│   │   └── strategies/        # 可插拔策略包
│   │       ├── base.py        # Strategy 抽象基类
│   │       ├── registry.py    # 策略注册表 + 扫描/回测编排
│   │       ├── backtest.py    # 策略无关回测 pipeline
│   │       ├── momentum_12_1.py / momentum_12_1_weekly.py
│   │       ├── fifty_two_week_high.py
│   │       ├── tiger_capture/     # 底部两次涨停
│   │       ├── railroad_strategy/ # 量化火车轨
│   │       ├── market_regime_strategy/  # 大盘阶段分析
│   │       ├── ref_sequoia/       # 参考仓 Sequoia-X 策略实现
│   │       └── ref_khunter/       # 参考仓 KHunter 策略实现
│   ├── notification/          # 邮件发送 + daily_digest 日报
│   ├── visualization/         # K线图绘制（公共接口）
│   └── scheduler/             # 定时任务
├── front/                     # 静态站点生成器（数据 + app.js/style.css 模板）
├── cache/                     # JSON 缓存（history_deep / market / snapshot）
├── reports/                   # 生成的分析报告
├── docs/                      # 开发文档（strategies/research/spec/ref_proj/todo）
└── plot_daily_curve.py        # 回测净值曲线可视化
~~~

## 文档

- 必读入口 / 约束 / 常用命令：[AGENT.md](AGENT.md)
- 设计文档：[docs/spec/architecture.md](docs/spec/architecture.md)、[data_sources.md](docs/spec/data_sources.md)、
  [frontend.md](docs/spec/frontend.md)、[strategies.md](docs/spec/strategies.md)、[scripts.md](docs/spec/scripts.md)、
  [review.md](docs/spec/review.md)
- 参考项目与已实现策略：[docs/ref_proj/README.md](docs/ref_proj/README.md)
- 后续任务与能力进化：[docs/todo/README.md](docs/todo/README.md)
- 旧版开发指导（保留历史）：docs/代码仓开发指导.md
- 各策略说明 + 版本历史 + 结果：src/analysis/strategies/<策略>/docs/策略说明.md

## 许可证

仅供学习交流，不构成投资建议。

