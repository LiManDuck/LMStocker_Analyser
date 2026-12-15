# 架构与数据流

分析仓保存源码、配置和可核验的研究结果。相邻的 `LMStocker_front` 保存可直接通过 HTTP 提供的静态站。两者独立提交。研究批次与每日选股有各自的生命周期。

## 边界

- 采集侧可用 `config.stock_universe.get_universe_stocks` 取全市场。研究、选股、回测入口用 `get_strategy_stocks` 或 `is_main_board_code`，策略池取 60、00 开头的沪深主板股票。指数只作基准与市场状态。
- `src/data/history_fetcher.py` 负责日线缓存，`benchmark_series` 统一基准日期与收盘价。停牌缺测不能通过数组尾部对齐。补充数据由 `src/data/observations.py` 以 SQLite 存储，详见 [来源](data_sources.md)。
- `src/analysis/strategies/registry.py` 注册策略。`research_signals.py` 组合检测函数、版本配置、去重、过滤与排序，日更和研究都调用 `events`。主策略切换看 `config/research.json`。直接调用某个原始检测函数会绕过版本排序。
- `front/strategies/__init__.py` 决定页面清单与排序。19 个移植参考策略按需使用通用生成器。另有 5 项 Astra 截面研究只挂接冻结结果，8 个主策略的选股和跟踪由 `front/desk.py` 生成。行情宽度、板块和涨停晋级由 `front/market.py` 生成。

## 一次研究

1. `run_factor_study.py` 读取本地日线和个股补充数据，在主板截面计算 RPS。SQLite 文件 `cache/studies/<run>.sqlite3` 包含 meta、prices 和 signals。信号主键为策略、版本、信号日、股票。日线按股票 zlib 压缩，meta 保存日线指纹、展开参数、时间及名称。原始分钟和竞价记录仍在独立缓存，研究快照保留其生成的信号和特征。
2. `factor_report.py` 读取冻结价格和信号，按版本、年份生成逐笔与汇总。`factor_audit.py` 输出参数、指标表、月度、排序、分块区间、失败样本与三态行为。快照可重算报告，重新检测信号还需要当时的行情缓存与代码。
3. `front.study` 导出到 `data/studies/<run>/`。研究行情按代码末两位分成约百个 gzip 文件，明细按策略、版本和年份单独压缩。日更只引用已导出的批次。新批次先核验再改配置，同名快照禁止覆盖。

## 日常运行

1. `run_daily_update.py` 调用主表和市场同步，可显式加入补充数据同步。构建失败时不进入部署或邮件流程。
2. `front.build_site` 以最新完整日线为数据日。非调试构建覆盖低于 80% 或选股日没有基准时停止。日线过期的个股不借用旧信号。个别缺口和全体停留在同一旧日仍可能存在，应在页面查看数据日期和覆盖数。
3. `selection.json` 是当前页面数据。`history/YYYY-MM-DD.json` 保存全部命中，通常剥离日 K。`archive/` 归档来源或版本变化前的快照，普通补算不覆盖已记录日期。强制重算可以覆盖同版本历史。`auction_live` 保留独立快照，收盘同日弱转强研究写入 `daily/`，不替换竞价记录。
4. `changes.json` 是近 N 日矩阵，`tracking.json` 保存已有快照后续观察。历史回退占位、日期错配、非主板股票不纳入。已到期数值在原始行情滚出窗口后保留，超过共享日线区间的旧信号可能无法再打开图。共享日线按股票写入 `data/quotes/`。单文件通过临时文件替换，整个站点不具备跨文件事务。
5. 重新生成 `market.json` 和 `site.json`，复制模板及本地 ECharts。详见 [页面契约](frontend.md) 与 [运行手册](scripts.md)。
