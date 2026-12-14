# A股主板量化选股系统

基于 MA60 趋势择时的量化选股系统，已扩展为多策略可插拔的分析框架：
牛市进攻、熊市防守，叠加动量/突破/涨停/火车轨/大盘阶段/弱转强/进攻型分时等多种独立策略。

> **股票池默认为主板**（沪市 60xxxx + 深市 00xxxx，10% 涨跌停），
> 排除创业板(30x)/科创板(68x)/北交所——这些 20% 涨跌停板块大部分市场参与者无权限购买。
> 沪深300 仅作为大盘趋势基准指数使用，并非股票池。

## 策略总览

| 策略 | 名称 | 说明 |
|------|------|------|
| MA60 趋势择时 | 进攻/超防守 | 沪深300 收盘价 vs MA60，牛市高动量+高成长，熊市低波动+低PB+高ROE |
| momentum_12_1 | 12-1 月动量 | 过去12个月(刨除最近1个月)经典动量，沪深300 基线调整（仅后端，前端已隐藏） |
| momentum_12_1_weekly | 12-1 周动量 | 同上，周尺度（仅后端，前端已隐藏） |
| fifty_two_week_high | 52周新高距离 | George-Hwang 经典变体（仅后端，前端已隐藏） |
| tiger_capture | 底部两次涨停 | 底部两次涨停(间隔10~90日)+防二波+二次放量+横盘，盘中跌-8%卖出 |
| railroad_strategy | 量化火车轨 | 陶博士 SXHCG 公式：RPS120+RPS250 + 均线多头 + 小回撤 + 右侧趋势 |
| market_regime_strategy | 大盘阶段分析 | 按5/10/15/30日划分大盘(下跌/震荡/上升)，选出抗跌/进攻/共振的强势票 |
| weak_to_strong | 弱转强(竞价) | 近期涨停票昨日收绿线，今日竞价高开≥1点且放量 → 超短线(1日) |
| offensive_intraday | 进攻型分时 | 1分钟脉冲(3分钟急拉≥1.5%且放量)+5维强弱分，3日窗口，统计1/2日收益+涨停率 |
| bottom_volume_board | 底部爆量首板 | 底部爆量涨停首板+量能不萎缩+不破首板开盘+震荡未加速，埋伏后续连板(不做常规回测) |

> 参考仓策略：已将 Sequoia-X 的 6 个技术策略 + KHunter 的 13 个策略按本仓接口实现并注册（只做选股，不含交易/分仓），
> 另含 Sequoia-X 定增公告脚本。清单见 [docs/spec/strategies.md](docs/spec/strategies.md) 与 [docs/ref_proj/README.md](docs/ref_proj/README.md)。

## 核心策略逻辑（MA60 趋势择时）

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

### tiger_capture 策略（底部两次涨停 v2）

底部存在两次涨停：
- A、B 各为一次涨停（主板约10%、创业板/科创板约20%）
- 两次涨停间隔 10~90 个交易日
- A 到 B 洗盘期任一日最低价不低于 A 开盘价 x (1-5%)，允许最多 5 个点破位
- 防二波：A 到 B 中间最高点不高于 A 最高价超过 9.9 个点
- 量要求：B 成交量 >= A 成交量 x 1.5
- 横盘前提：A 前 20 日波动不超过 12%
- 回测卖出：B+1 开盘买入（T+1），当天盘中跌破昨收 -8% 即卖出

## 股票池与数据

股票池默认 `main_board`（主板），也支持 `a_share/csi300/csi500/csi1000/star50/etf`，见 `config/stock_universe.py`。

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
- 数据用 JSON 存储，不引入数据库（非实时、仅量化选股）。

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

### 专项回测复盘

~~~
# 刷新全A股深历史缓存（首次或缓存过期后）
python refresh_history.py

# tiger_capture 底部两次涨停（单日跌超8点卖出 + 逐股K线图）
python run_tiger_capture_recall.py --universe csi300
python run_tiger_capture_recall.py --universe a_share --history-count 800

# 量化火车轨回测复盘
python run_railroad_recall.py --preset default --universe csi300

# 大盘阶段分析(市场时机相对强度)回测复盘
python run_market_regime_recall.py --universe csi300 --threshold 25 --exit-mode fixed_hold --max-hold-days 20 --version v2

# 弱转强(竞价爆量高开)回测复盘
python run_weak_to_strong_recall.py --universe a_share --history-count 800

# 进攻型分时实验(阈值×前N 扫描 1/2日收益+涨停率)：先下分钟数据
python download_minute_data.py --universe main_board --limit 300 --sleep 1.2
python run_offensive_experiment.py --universe main_board --price-max 50
~~~

## 参数优化验证（MA60 策略）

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
# 全部策略 → 生成到前端仓
python -m front.build_site --strategies all --universe a_share --out /Users/a1-6/code/LMStocker_front

# 只刷新单个策略（其余策略数据保留）
python -m front.build_site --strategies tiger_capture --universe a_share
```

- 左侧栏=「大盘」+ 策略列表（前端展示 6 个主策略）；每个策略 4 个 tab：当日选股 / 历史选股 / 选股变化 / 历史回测
- **K 线内联**：每只股票可直接展开 K 线，顶部「一键展开全部」；K 线附带策略标注：
  虎捕 A/B 涨停板及量能、火车轨 MA10/20/250 轨线、大盘阶段的沪深300叠加、弱转强昨收/信号、底部首板+止损线
- **回测 K 线**：按交易日期窗口截取，标注买/卖/信号与收益；行标题显示买入/卖出/收益
- **回测多版本**：下拉切换版本，并显示版本语义；可展开全部版本语义
- **历史选股**：近10个交易日下拉；历史文件按数据日期保存，**不自动删除**
- **选股变化**：ECharts 热力图（日期 × 股票命中方块）+ 命中天数条形图
- **大盘视图**：沪深300 日K+成交额；多日涨跌停家数/比例、连板比、赚钱效应指数；多日热门板块；同花顺多周期概念排行；资金流
- 图表均为前端 **ECharts 交互式**（日K/分时），不再用静态图片
- 生成器说明见 [front/README.md](front/README.md)；前端仓自带部署说明

## 技术栈

- 数据源: 腾讯财经K线API + akshare 财报数据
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
├── docs/                      # 开发文档（spec/ref_proj/todo）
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

