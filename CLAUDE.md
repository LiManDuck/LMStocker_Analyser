# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 项目概述

沪深300股票量化分析系统。基于MA60趋势择时，在牛市使用进攻模式（高动量+高成长）选股，熊市切换超防守模式（低波动+低PB+高ROE）选股。每日盘后自动分析并通过邮件推送结果。

## 项目开发手册

你将开发实现当前代码仓的所有内容 
你的所有思考 , 长期记忆， 可以放在 ai-work文件夹下 或  docs 文件夹下 或当前文件中


### 代码提交
- [https://github.com/stevenwxz/JYSstock_analyzer ](https://github.com/LiManDuck/JYSstock_analyzer)
- https://github.com/LiManDuck/LMStocker_Analyser 
这两个代码仓分别是我fork下来 的代码仓（ 当前代码仓的原始版本） 和我新建的全新代码仓
你的每次提交需要向这两个代码仓都进行提交，注意 有时候因为网络问题 会发生提交失败，你暂停提交即可 继续任务 无需受网络影响


## 常用命令

```bash
# 安装依赖
pip install -r requirements.txt

# 手动执行分析
python main.py --mode analysis

# 守护进程模式（定时16:00分析，16:30发邮件）
python main.py --mode daemon

# 发送邮件报告
python main.py --mode email

# 运行回测
python run_backtest_optimized.py

# 更新沪深300成分股列表（写入 data/csi300_stocks.json）
python update_csi300_stocks.py
```

## 架构

- `src/data/data_fetcher.py` — 同步数据获取器（腾讯财经API + akshare），含重试/退避/UA池
- `src/data/async_data_fetcher.py` — 异步批量获取器（**默认使用**，并发20），计算动量/波动率/最大回撤
- `src/data/financial_report_fetcher.py` — 通过akshare `stock_yjbb_em` 获取真实财报（ROE年报、利润增长季报）
- `src/analysis/stock_filter.py` — 核心评分筛选，含三种模式：
  - `select_top_stocks()` — 基础模式（技术面30+估值25+盈利30+安全10+股息5）
  - `select_top_stocks_offensive()` — 进攻模式（基础分+动量加分+成长加分）
  - `select_top_stocks_ultra_defensive()` — 超防守模式（低波动30+低PB25+高ROE25+小回撤20+动量5）
- `src/analysis/market_analyzer.py` — 市场分析协调器，含MA60趋势检测和模式切换
- `src/analysis/backtest.py` — 回测引擎
- `src/notification/email_sender.py` — QQ邮箱SMTP发送HTML报告
- `src/scheduler/task_scheduler.py` — 基于schedule库的定时任务（含交易日/节假日判断）
- `config/config.py` — 筛选参数（PE<30, 换手率>1%, 最大持仓6只, 止损-5%）
- `config/backtest_config.py` — 回测参数（区间、持仓天数、交易成本）
- `config/dividend_override.py` — 股息率手动修正
- `data/csi300_stocks.json` — 沪深300成分股本地缓存（被多处依赖，见下）

## 核心策略逻辑

```
1. 趋势判断: 沪深300收盘价 vs MA60
   - 站上MA60 → 牛市 → 进攻模式
   - 跌破MA60 → 熊市 → 超防守模式

2. 进攻模式: 基础评分 + 高动量加分(最高12) + 高成长加分(5)
3. 超防守模式: 低波动(30) + 低PB(25) + 高ROE(25) + 小回撤(20) + 温和动量(5)
4. 止损: 单只股票 -5% 止损
5. 持仓: 最多6只，7个交易日调仓
```

## 数据流

```
data/csi300_stocks.json (成分股列表)
    ↓
async_data_fetcher(腾讯qt.gtimg.cn实时 + 基本面 + 20日动量/波动率/回撤)
    ↓
financial_report_fetcher(akshare真实财报覆盖ROE/利润增长，仅沪深300)
    ↓
market_analyzer.detect_market_trend() → 判断牛/熊
    ↓
牛市: stock_filter.select_top_stocks_offensive()
熊市: stock_filter.select_top_stocks_ultra_defensive()
    ↓
email_sender / reports/
```

## 财报数据策略

- ROE：取最近年报（akshare `stock_yjbb_em`），代表稳定盈利能力
- 利润增长率：取最新季报，代表当前趋势
- 缓存在 `cache/financial_reports/`，每天一份，只保留沪深300数据
- `_load_csi300_codes()` 读取 `data/csi300_stocks.json` 作为财报过滤白名单——**扩展股票池时此处必须同步放开**

## 代码深入理解（开发关键细节）

> 以下为阅读源码后总结的非显而易见实现细节，是改造时必须注意的"坑"。

### 1. 股票池被"锁死"在沪深300（两处硬编码）

- `market_analyzer._load_csi300_stocks()`：从 `data/csi300_stocks.json` 加载成分股，作为分析输入。
- `financial_report_fetcher._load_csi300_codes()`：同样读这个JSON，作为财报数据的过滤白名单。
- 两处都直接写死了 `./data/csi300_stocks.json`。**扩展到全A股/科创50/ETF 时，必须同时改这两处**，否则新股票能取行情但取不到ROE/利润增长。

### 2. 市场前缀(sh/sz)判断逻辑不完整 —— ETF/北交所会出错

`data_fetcher` 与 `async_data_fetcher` 中统一用：
```python
if stock_code.startswith('6'): market = 'sh'
else: market = 'sz'
symbol = f"{market}{stock_code}"
```
- 对 `6xxxxx`(沪主板)、`688xxx`(科创板，仍属上交所) 正确。
- **对 ETF 错误**：沪市ETF `510xxx/511xxx/512xxx/513xxx/515xxx/516xxx/588xxx` 应为 `sh`，但 `588` 开头被当作 `sz`；深市ETF `159xxx` 开头是 `1`，被当作 `sz` 是对的。
- **不支持北交所**：`8xxxxx/4xxxxx/43xxxx` 需要 `bj` 前缀，腾讯 `qt.gtimg.cn` 对北交所支持有限。
- 改造股票池时必须新增统一的代码→市场前缀映射函数（含ETF分支），并让两个 fetcher 共用。

### 3. 历史数据深度只有 ~30 个交易日 —— 无法直接算12月动量

- `async_data_fetcher.get_stock_historical_data()` 取 `days*2` 根K线，调用方固定传 `days=30`，即每只股票只缓存约30个交易日收盘价。
- 现有动量是 **20日动量**（`calculate_momentum` 取 `tail(20)`）。
- 开发任务2 要求"过去12个月刨除最近1个月"的经典动量（12-1 momentum），需要 **约250个交易日**的历史。必须新增一条"深历史"获取路径，并考虑全市场5000+只股票的请求量与限流（当前异步并发20、腾讯无Key易被限流）。

### 4. 策略与选股流程强耦合

- 三种策略是 `StockFilter` 的方法，由 `MarketAnalyzer.run_daily_analysis()` 内 `if market_mode == 'offensive'` 二选一硬编码调用。
- 评分字段直接写进 stock dict：`strength_score`、`strength_score_detail`、`strength_grade`、`rank`、`selection_reason`。
- 开发任务2 要求"策略无关的模块、可选多个策略"：需抽象出**策略注册表/接口**，让每个策略独立产出带 `score` 和策略专属字段的结果，再由外层合并/排序。现有三策略可改造为注册表中的三个实现。

### 5. 单只股票数据字典(dict)的标准字段

各 fetcher 产出的 stock dict 字段（策略模块与邮件渲染都依赖）：
`code, name, price, prev_close, change_pct, pe_ratio, pb_ratio, market_cap, total_shares, volume, turnover, turnover_rate, roe, profit_growth, dividend_yield, peg, financial_health_score, momentum_20d, volatility_20d, max_drawdown_20d, industry`。
新策略产出应复用/扩展此结构，邮件脚本据此渲染。

### 6. 邮件发送链路

- `EmailSender` 用 QQ SMTP `smtp.qq.com:587` + STARTTLS，密码取 `.env` 的 `EMAIL_PASSWORD`（**SMTP授权码，非登录密码**）。
- `_send_email(subject, html, attachments)` 是底层出口；现有 `send_analysis_email` / `send_analysis_email_with_attachment` 都基于单一 `analysis_result` 结构。
- 开发任务3 要"一键发送多策略前100只股票"：需新增一个独立脚本/模式，构造多策略合并结果并调用邮件出口。

### 7. 其它工程约定

- `main.py` 顶部**主动清除代理环境变量**（访问国内akshare/腾讯不需要代理）——新脚本若独立运行也需同样处理，否则akshare可能走代理失败。
- 缓存目录：`cache/`（行情/市场概况）、`cache/financial_reports/`（财报，7天过期）、`logs/analysis/`（分析JSON）、`reports/`（Markdown报告）。
- `data_fetcher.get_a_share_list()` 已可用 `ak.stock_info_a_code_name()` 取全A股列表——扩展股票池可复用此接口。
- 科创50指数代码 `000688`（上交所），成分股可用 `ak.index_stock_cons(symbol="000688")` 获取。

## 股票池与动量策略模块（开发任务1 已实现）

### 股票池（Task 1-1）
- `config/stock_universe.py` — 股票范围配置：
  - `symbol_for_code(code)` — 统一 6 位代码→`sh/sz/bj` 带前缀符号映射（修复旧逻辑对 588/510 等 ETF 的误判；支持科创板/北交所）
  - `ETF_CURATED` — 精选 ~30 只主流宽基/行业 ETF 清单
  - `get_universe_stocks(ranges)` — 按 `a_share/csi300/star50/etf` 拉取并合并股票池
  - `DEFAULT_UNIVERSE = ['a_share','etf']`（上证+深圳+科创 + 精选ETF，不含北交所）
- `src/data/data_fetcher.py`、`src/data/async_data_fetcher.py` — 已改用 `symbol_for_code`（向后兼容，csi300 行为不变）
- `src/data/financial_report_fetcher.py` — `get_financial_data_map(target_codes=None)`；None=沪深300（兼容），传集合=按该池过滤
- `src/analysis/market_analyzer.py` — `run_daily_analysis(universe=None)`；None=沪深300（兼容）
- `main.py` — `--universe` 参数（analysis/momentum 模式生效）

### 动量/突破策略模块（Task 1-2，与策略无关、可多选；含回测接口）
- `src/analysis/strategies/base.py` — `Strategy` 抽象基类 + `StrategyResult` + `StrategySignal` + `slice_mean`/`pct_change`。每个策略同时暴露：
  - `compute(code, history, benchmark_closes)` — 实时打分（用"截至最新"历史），供选股/邮件
  - `generate_signals(code, history, benchmark_closes)` — 回测入口：枚举整段历史上所有"信号触发日"。默认实现逐日截断 history（**基准也同步按末尾 end 根对齐**）并按 `signal_threshold` 判定；放量突破策略覆盖为直接定位 B 日，更高效
  - 参数从 `config/strategy_config.STRATEGY_PARAMS` 注入到 `self.params`
- `src/analysis/strategies/momentum_12_1.py` — 12-1 **月**动量（端点20日均价平滑，沪深300基线调整）
- `src/analysis/strategies/momentum_12_1_weekly.py` — 12-1 **周**动量（同上，周尺度）
- `src/analysis/strategies/fifty_two_week_high.py` — 52 周新高距离（George-Hwang 经典变体）
- `src/analysis/strategies/taiger_strategy.py` — **策略3 二次放量大涨突破(taiger)**：近1个月内，首次放量大涨日A（量≥1.2×前5日均量且涨幅>6%，**且A须在近60日收盘价下0.6分位=底部前提，过滤顶部冲高**）→ 回撤不破A低点 **且A→B间最低价≤A收盘×0.97=真实洗盘≥3%，过滤"A后直接拉升"假洗盘** → 二次放量大涨日B（量≥1.2×前5日均量、量≥1.0×A量、收盘>A最高）；`compute` 要求B在最近`RECENT_DAYS`(3)日内，`generate_signals`枚举所有历史B；score=量比(B/A)；常量(LOOKBACK_DAYS=20/VOLUME_AVG_DAYS=5/VOLUME_MULT=1.2/PRICE_CHANGE_PCT=6.0/RETEST_VOLUME_MULT=1.0/RECENT_DAYS=3/BOTTOM_ENABLED=True/BOTTOM_LOOKBACK=60/BOTTOM_QUANTILE=0.6/WASHOUT_ENABLED=True/WASHOUT_MIN_DRAWDOWN_PCT=-3.0)定义在文件顶部；开发任务2阶段1(2026-07-07)经 `tune_taiger.py` 标定：**放宽参数+底部前提+真实洗盘(-3%)+B+1开盘买入** f2均收+5.26%/胜率72.7%/f3+5.67%/35信号每11.4天（**达用户+5%/60%目标**，中位+2.77%；B+1开盘优于B+1收盘，修正第2轮未测b1_open的盲区；买入时机/entry_confirm是执行端逻辑不进策略常量，详见 `strategy_recall/tiger_strategy/`）；保守口径B+1收盘+entry_confirm f2+4.50%/胜率61.1%；严格参数(pc8+/vm2+)在csi300全军覆没
- `src/analysis/strategies/registry.py` — `STRATEGY_REGISTRY`、`list_strategies()`、`run_momentum_scan()`（取深历史→各策略算分→合并→排名→TopN）、`run_backtest()`
- `src/analysis/strategies/backtest.py` — **策略无关回测 pipeline**：`StrategyBacktester.run()` 对每个策略 `generate_signals()` 枚举信号 → 信号日收盘买入 → 持有 `forward_days`(默认5) 个交易日卖出 → 统计(信号数/胜率/均收/中位/夏普)。参数取 `config/strategy_config.BACKTEST_PARAMS`
- `src/data/history_fetcher.py` — 深历史异步批量获取（腾讯 fqkline，~320 根/码 OHLCV，`StockHistory(closes/volumes/highs/lows/opens/dates)`，磁盘缓存 `cache/history_deep/` 7天，含基准指数收盘价）

### 可配置常量（Task 1-2 要求"常量可配置 包括回测"）
- `config/strategy_config.py`：
  - `STRATEGY_PARAMS` — 各策略阈值（动量 signal_threshold、放量突破的 volume_mult/retest_volume_mult/price_change_pct/recent_days 等）
  - `BACKTEST_PARAMS` — `forward_days=5`、`history_count=320`、`benchmark='csi300'`、`max_concurrent=20`、`cost_bps=5`
  - `DEFAULT_TO_EMAIL = '1771366102@qq.com'`（Task 1-3 默认收件人）

### 一键邮件脚本（Task 1-3）
```bash
# 多策略选股 → 生成报告 → QQ 邮箱发送前 100 只
python send_momentum_report.py
python send_momentum_report.py --universe a_share,etf --top 100
python send_momentum_report.py --limit 50 --no-send        # 小样本验证
python main.py --mode momentum                              # 等价入口
```
- 报告含：复合排名 / 名称 / 代码 / 类型 / 现价 / 各策略(超额动量·原始动量·得分·排名)；策略3展示"二次放量倍数"
- 邮件复用 `.env` 的 QQ SMTP 配置；`.env` 未配 TO_EMAIL 时回退到 `DEFAULT_TO_EMAIL`(1771366102@qq.com)

### 回测执行（Task 1 - 回测执行）
```bash
python run_strategy_backtest.py                                   # 全策略回测 csi300, 输出到 test/
python run_strategy_backtest.py --universe csi300 --strategies volume_breakout
python run_strategy_backtest.py --limit 50                        # 小样本快速验证
python run_strategy_backtest.py --forward-days 10                 # 覆盖回测参数
python run_strategy_backtest.py --output-dir test                 # 显式指定输出目录
python main.py --mode backtest                                    # 等价入口
```
- **真实结果落盘 `test/`**（核心）：每个策略一份逐笔交易 CSV + 统计 JSON + 全局 summary：
  - `test/backtest_<策略>_trades.csv` — 每个信号→买入→卖出→收益(策略,代码,名称,类型,信号日,买入价,卖出价,forward_return_pct,持有天数,score,values_json)
  - `test/backtest_<策略>_stats.json` — 该策略统计(信号数/胜率/均收/中位/最大盈亏/夏普)
  - `test/backtest_summary.json` — 全策略汇总+参数+股票池
- 默认 `--universe csi300`（走 `data/csi300_stocks.json` 本地缓存，**无需 akshare**），`as_dataframe=False` 免 pandas
- 同时写 Markdown 报告到 `reports/策略回测_*.md`
- 已用真实沪深300数据跑通（280只×320日×4策略）：momentum_12_1 4035信号/44.3%胜率、momentum_12_1_weekly 15769/49.2%、fifty_two_week_high 19251/42.4%、volume_breakout 12/25.0%

### 回测相关修复（实跑发现）
- `history_fetcher.py` 腾讯 fqkline URL param 必须为 **6 段** `{symbol},day,,,{count},qfq`（旧代码 5 段触发 "param error"）；`fetch_benchmark` 同步修复
- `src/data/__init__.py` 改为容错导入（akshare 缺失时不拖累 history_fetcher 等子模块）
- `backtest.py` 的 `_backtest_one`/`run` 现在会取一次基准指数收盘价并传入 `generate_signals`（动量策略做市场基线调整，否则 market_momentum 恒为 0）
- `requirements.txt` 补 `aiohttp>=3.9.0`（history_fetcher 依赖，原 requirements 漏写）

### 已知限制
- ETF 无 PE/PB/ROE，仅参与价格驱动的动量策略（不参与基本面评分）。
- `--mode analysis` 扩展股票池时，非沪深300股票的 ROE/利润增长仍用腾讯估算值（真实财报覆盖默认仅沪深300）。
- 全 A 股深历史首次获取较慢（~5000 码），磁盘缓存 7 天后秒级；用 `--limit` 快速验证。

## 回测结果（2024-01-02 ~ 2026-05-13）

- 策略收益: +92.80%
- 最大回撤: 16.5%
- 胜率: 51.9%
- 超额收益: +45.20%（vs 沪深300 +47.60%）

## 注意事项

- 代码中主动禁用HTTP代理（访问国内akshare数据源不需要代理）
- 环境变量通过 `.env` 文件配置（EMAIL_ADDRESS, EMAIL_PASSWORD, TO_EMAIL）
- 数据缓存在 `cache/` 目录，7天过期自动失效
- MA60趋势检测通过腾讯K线API获取沪深300指数数据
