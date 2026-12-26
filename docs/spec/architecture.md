# 架构与数据流

[文档导航](../README.md) · [运行手册](scripts.md) · [本轮代码审查](../reviews/2026-12-21/README.md) · [缺陷与验收清单](../../ai-work/审查待办_2026-12-21.md)

本机 Python 进程负责采集、计算与静态导出。浏览器按需加载静态文件，在本地切换样本、过滤、分组和绘图。Cloudflare Workers 提供相邻仓 `LMStocker_front` 的资源。两个仓库各自提交，生产发布由 Wrangler 完成。部署成功、采集成功、选股日期正确是三项独立检查。

## 先辨认入口

[scripts/](../../scripts/README.md) 按用途收纳命令，共用 `scripts.ROOT` 定位仓库。日更用同一 Python 解释器以 `-m` 启动各个子进程。两项 LaunchAgent 都在分析仓根目录用 `-m` 调用 `scripts.daily` 下的模块。根目录仅保留旧应用入口 `main.py`。

| 场景 | 发起与计算 | 结果 |
|---|---|---|
| 09:25 竞价 | [scripts/daily/run_weak_auction.py](../../scripts/daily/run_weak_auction.py) 读本机前序日线、当日腾讯报价和历史首笔量 | 竞价 v3 有效快照写入后发信，09:30 以后取首笔代理。需核对日线实际截止日 |
| 16:00 收盘 | [scripts/daily/run_daily_update.py](../../scripts/daily/run_daily_update.py) → [front.build_site](../../front/build_site.py) → [desk.select](../../front/desk.py) | 11 个主策略键，7 项日线和 4 项分时。板块和分钟默认采集。可选部署、发送日报 |
| 更新已有行情路径 | [scripts.daily.refresh_tracking](../../scripts/daily/refresh_tracking.py) → `desk.update_outcome` | 默认最近一个自然月，更新已有记录和共享日线，不筛新票 |
| 策略研究 | 下文的独立研究入口 → 冻结报告 → 静态分片 | 历史逐笔、评分切点、参数、对照组和结果。切换版本需另行刷新回放 |
| 兼容入口 | `main.py`、`scripts/backtest/run_strategy_backtest.py`、`scripts/report/send_momentum_report.py`、旧版 recall | MA60、单策略通用扫描或固定期实验。与正式站的窗口、时钟和排序存在差异 |

```mermaid
flowchart TD
  A[日线、主表与市场缓存] --> C[主板池与交易日历]
  B[近期分钟、股本、板块和竞价库] --> D[收盘选股与回放]
  C --> D
  C --> Q[竞价预筛与当日报价]
  Q --> F[当日快照与历史版本]
  D --> F
  F --> H[跟踪、变化矩阵和看盘汇总]
  A --> R[独立研究批次]
  B --> R
  L[历史原价分钟与股本库] --> R
  R --> V[逐笔、汇总及冻结参数]
  V --> W[静态站点]
  H --> W
  F --> W
  F --> E[收盘日报]
  W --> P[Wrangler 发布]
```

## 策略和版本

[主策略清单](../../front/strategies/__init__.py)的 `DAILY_NAMES` 决定日更范围。通用 [注册表](../../src/analysis/strategies/registry.py)有 33 项，含 11 个主策略、19 个移植策略和 3 个旧动量类研究。正式站有 35 个策略键，11 个主策略、19 个移植和 5 个仅挂接研究的 Astra。两个 Tiger 键共用一个分布页。策略文档另收录 5 项旧实现，见[总表](../strategies/README.md)。只改注册表不会自动加入日更。

1. [config/research.json](../../config/research.json) 的 `versions` 选择日更，`pulse_companion` 指定第二榜。`run` 提供默认研究批次，`overrides` 按策略覆盖，`study_versions` 单独选研究默认版本。Tiger 使用 `tiger_run`。参考、近期及历史抽样各有独立映射。
2. [research_signals.py](../../src/analysis/research_signals.py) 解析主策略版本并分派信号。收盘前预备主板截面 RPS、按日期对齐沪深 300。Tiger 调用共用形态函数。进攻分时在 `desk.select` 单独调用 `dual_signals` 并按两组分数排名。盘前流程独立于收盘检测。
3. 弱转强同一页可能同时涉及盘前 `竞价 v3`、日线扫描 `R2a` 和研究 `auction`。后者以首笔量代理做事后对照。`site.json` 的 `version` 是当前名单，`scan_version` 是日线或分时扫描版本，`research.tag` 是研究页默认版本。核对历史要同时保留策略键、批次、版本、来源和信号日。
4. [参数档案](../strategies/parameters.json) 由 [front.catalog](../../front/catalog.py) 追加。版本对照同时依赖已发布的报告与参数。Tiger 专项的参数在批次根摘要，普通参数分策略导出。现有批次的参数不应原地改写，规则变更另开版本和批次。

## 哪份数据可以回答什么问题

| 位置 | 内容与时点边界 |
|---|---|
| `cache/history_deep/`、`stock_master.json`、`snapshot/`、`market/` | 腾讯前复权日线、名录、日快照、市场缓存。日线滚动且复权可能变化，不能作为永久的原价成交凭证 |
| `cache/observations.sqlite3` | 近期个股及指数分钟、板块、首笔量与盘前报价量等。`auction_open` 只覆盖实抓的候选。板块成员随采集日变化 |
| `cache/minute_history.sqlite3` | 独立原价分钟档案、历史日线与流通数据。160 只长样本和近期主板覆盖不同，部分指数比较使用 510300 代理 |
| `cache/selections.sqlite3` | [selection_store.py](../../src/data/selection_store.py) 用 `frames` 保存按策略、日期、类型和内容摘要区分的版本，用 `hits` 索引股票、分数与分榜名次。每个策略、日期、类型至多一份活动帧。旧帧留存，前端只发布部分来源 |
| `cache/studies/<run>.sqlite3` 与同名目录 | 通用研究保存 `meta/prices/signals` 与逐年明细。Tiger 另有专项结果和实验文件。重新算信号还依赖当时的原始缓存、配置和代码 |
| `LMStocker_front/data/` | 读者使用的静态副本，包括 `site.json`、`market.json`、`panorama.bin`、策略目录、`quotes/`、`minute_paths/`、`studies/` 和 `parameters/`。两仓 Git 历史无法完整恢复本机数据库 |

## 日更与回放的写入顺序

- 全量收盘先定数据日，覆盖不足 80% 或基准不包含数据日会停止选股。在线日更传 `--require-today`，分钟覆盖不足时有旧版可保留上次完整名单。`--limit` 调试绕过部分保护，必须使用单独目录。盘前当前只验证本地最大日早于今天及其覆盖率，尚不能保证紧邻上一交易日。
- [front/replay.py](../../front/replay.py) 合并当前版本的历史回放，调用 `store(refresh=True)` 切换活动帧，导出 `replay.bin`。构建发现扫描版本变化时，把请求回放长度提高到至少 250 个交易日。实际覆盖受原始数据限制。局部补算的结束日可能截断后续活动回放，见[待办](../../ai-work/审查待办_2026-12-21.md)。
- `selection.json` 提供当前选股。`history/YYYY-MM-DD.json` 为日快照，已有竞价快照时收盘名单另存 `daily/`。部分被替换的快照存入 `archive/`。`replay.frames` 从发布目录枚举每日主记录和对照，`desk.follow` 生成 `changes.json` 与 `tracking.json`。留档、当前活动和网页可见是三个不同状态。
- `panorama.bin` 汇总短线情绪、概念、历史标签与主升浪。今日成员回溯仅用于复盘。普通后续走势从信号收盘计，弱转强从当日开盘计，均不扣费。正式回测另有入场、成本、成熟度与退出规则。
- 研究与跟踪价格分开。`data/quotes/<代码>.bin` 是共享滚动日线。普通研究通过 `price_run` 复用按代码单独压缩的日线，分钟切片按代码末两位分桶。单文件临时替换和数据库局部事务无法保证整个目录与 SQLite 同步提交。

## 专项研究与发布

| 入口 | 负责的口径 |
|---|---|
| [scripts/study/run_strategy_grid.py](../../scripts/study/run_strategy_grid.py) | `daily` 对照三态、底部爆量、阶段与火车轨。`conditional` 和 `balanced` 分别冻结三态 C、V 两组。`auction` 当日开盘，`minutes` 近期主板，`archive` 历史分钟。这三组复用指定日线批次。rally 与 rally_gain 分别独立重跑 20 日放量倍数和急拉涨幅对照 |
| [scripts/study/run_pulse_study.py](../../scripts/study/run_pulse_study.py) | 信号后 3 个交易日触板、封板、可卖与退出。W1 和 W3 分开排名，逐波条件用各版本自身参数 |
| [scripts/study/run_tiger_study.py](../../scripts/study/run_tiger_study.py) | 两分支按日、股去重，次日开盘起 60 个交易日的最高倍数分布。与旧固定期实验分开 |
| [scripts/study/run_factor_study.py](../../scripts/study/run_factor_study.py) | 通用固定期及延长历史比较。`--compare-active` 遇当前 Tiger 或短线分时会拒绝。旧弱转强入场依批次元数据核对 |
| `scripts/study/run_reference_study.py`、`scripts/study/run_astra_study.py`、`scripts/study/run_rank_study.py` | 移植、组合与早期排名研究，按需运行。日更只续算已有跟踪 |

普通研究通过 [front.study](../../front/study.py) 导出，复用行情前核验指纹与代码文件。Tiger 经 [front.tiger](../../front/tiger.py) 验证并发布。按[版本规范](strategy_versions.md)归档，再刷新受影响的选股和走势。生产站点只读取已导出的结果。定时运行状态以本机日志、进程和发布结果交叉验证，见[运行手册](scripts.md)。
