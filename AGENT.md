# AGENT.md —— 本代码仓开发必读

> 长期记忆（需求原文、每轮记录）在 `ai-work/`；设计细节在 `docs/spec/`。
> 每次开发前先读本文件与当前需求文档（最近一轮见 `ai-work/开发需求_astra_2026-12-26.md`）。

## 核心约束

- 禁止「用 read 工具读图片」，本助手不做多模态。
- 不要向已删除的 fork（`JYSstock_analyzer`）推送；只推当前 `origin`。
- 当前所有策略仅用沪深主板股票（六位 60xxxx / 00xxxx）。选股、截面排名、调参、回测、跟踪均遵守。数据采集、指数基准及单独标注的市场概览可以覆盖全市场。
- 竞价弱转强按 2026-12-21 修订，以信号当日开盘为观察基准，首笔量代理须标明事后模拟。其他策略信号日 D 禁止买入，D+1 交易日才可买入。统一买入次日才可卖出。回测默认次日开盘，行情缺失不改用信号价。旧报告保留原口径，变更后另开批次。
- 按功能分批提交。策略调整记录版本、样本期、比较基线、未达标结果与数据局限。需要账号或权限的补充数据源写入 docs/spec/data_sources.md。
- GitHub 网络不稳定：推送要循环重试；失败不阻塞后续工作。
- 不是量化交易：只做策略选股/回测/展示，不引入分仓、实盘下单模块。
- 现有实现的「妥协点」与数据源限制要写进文档，不要假装完美。

## 目录导航（细节在这里）

| 主题 | 文档 |
|---|---|
| 架构与数据流 | `docs/spec/architecture.md` |
| 数据来源与调用限制 | `docs/spec/data_sources.md` |
| 前端展示规范 | `docs/spec/frontend.md` |
| 主板回测、失效样本、选版理由 | `docs/spec/factor_study.md` |
| 策略说明与版本语义 | `docs/spec/strategies.md` |
| 脚本与定时任务 | `docs/spec/scripts.md` |
| 参考项目 | `docs/ref_proj/README.md` |
| 后续开发任务/能力进化 | `docs/todo/README.md` |
| 脚本归档和逐项审查 | `docs/脚本索引.md` |
| 历史 AGENT 笔记（旧内容） | `docs/spec/legacy_agent_notes.md` |

## 当前研究基线

- 先看 [文档导航](docs/README.md) 与 `config/research.json`。十一个主策略键，七项日线与四项分时，Tiger 两键合并展示，移植参考 19 项，Astra 研究 5 项。研究选版和日更版本分开。
- 数据获取可保留全市场名录，新增策略入口统一调用 `get_strategy_stocks`。主板截面排名必须先过滤股票池。独立脚本、参考策略、强制重算和邮件输出同样适用。
- 主策略版本由 `src/analysis/research_signals.py` 解析。双榜、竞价、Tiger 和固定期回测的执行路径不同，按[入口对照](docs/spec/architecture.md)复核。新规则需登记新版本并保留原参数和研究批次，不按未来走势回写旧信号。2026 年走势已经看过，后续不能当作从未使用的盲测期。
- 当日信号、回放和早盘竞价要区分来源。空结果不补旧票。不用当日收盘信息反推开盘决策，题材映射不能早于其采集日生效。观察期起点、可用日期、样本覆盖和成交假设需在页面及报告说明。
- 复盘侧重排名与后续路径。研究参照开盘、跟踪参照收盘，竞价两者都按信号日开盘。亏损样本、负超额和短历史必须如实展示。

- Tiger 统一由 `src/analysis/tiger.py` 产出两支信号。底部双涨停 J3 沿用 `tiger_capture`，底部震荡向上 E2 沿用 `tiger_strategy`。用 `scripts/study/run_tiger_study.py` 跑全量三年与买入后 60 日最高价六档分布，按信号年统计，同日同股合计优先 J3。不得套用旧固定期报告或前十截断。

- 异动观察新增[放量急拉 V2](docs/strategies/core/volume_rally/README.md)。分钟成交均价按成交额、股数累积，从首根上涨分钟收盘起核验，收盘才确认。急拉涨幅严格大于 4.5%，默认去除收盘涨停股，旧版回测保留。批次 rally-gain-20261226 回放 20 日，分数绝对区间只作描述。工作日竞价任务带 --email，结果为空照发，数据不足中止。
- 进攻型分时 W1 当天与 W3 近三日分别排名。按三分钟整段放量、上涨分钟占量、波内与段末回撤及随后五分钟回吐逐波确认，拒绝的候选只做复核。徐家汇 2026-12-14 只保留 10:59 一波，近 5 / 10 日封板只数信号日前交易日。真实选股和回放按版本存入 `cache/selections.sqlite3`，变更策略重刷回放，历史原件不改。日更与 `python -m scripts.daily.refresh_tracking` 默认只续最近一个月，老记录按各自更新日解释。
- [本轮研究](docs/research/strategy-grid-20261221/README.md)与[看盘说明](docs/spec/panorama.md)记录估算口径。概念回溯只供观察，禁止进入历史排名。
- 在 [概念表](config/concepts.json) 人工归类，运行 `python -m config.concepts` 查新标签。上位概念同股同日去重，未审核项和行情榜单不计入。修改后重建看盘和选股，保留原始成员。
- 三态日更 V1 过滤窄箱、低活跃和过度波动，R2a 仍为研究对照。变更需冻结同池对比并重算当前回放。

## 图表和回放

- 新增策略在 `front/templates/patterns.js` 配置有效窗口、信号点和指标。按信号日期对齐，日线和分钟数据均须来自对应样本。冻结研究按样本期末裁切，真实快照禁止覆写成回放。
- 日更只续算已存参考信号的价格。研究回放另存 `replay.bin`，竞价和同日收盘分开，汇总默认每天一份。口径及补录命令见 [复盘路线](docs/spec/frontend.md) 和 [运行手册](docs/spec/scripts.md)。

## 策略文档流程

- 每次新增批次用 `python -m front.catalog` 追加 [版本键值档案](docs/strategies/parameters.json)。全仓按 [策略参数、版本与实验](docs/spec/strategy_versions.md) 执行。每版冻结公用因子键值对，关闭用 null。信号必带强度分及原排名，报告分档与前排胜率、净收益和超额。单因子扫参独立复跑，前端并列版本差异、结果和实验曲线。

- [策略总表](docs/strategies/README.md)只留简述、来源、状态和详情链接。每个策略独立维护说明，按时间追加版本、修改依据、规则差异和采用结论。
- 调优优先榜首和前三扣费胜率、收益中位数及左尾，按训练期固定分档，逐档交叉报告原榜首、原前三的日数、笔数和区间，缺训练数据不划档。平均收益仅辅助，禁止把评分当概率。
- 调参前固定假设、对照和时间窗。实跑后在策略目录下为每版归档批次、参数、样本、成本、分期表现与局限，从变更历史逐版链接。保留失败结果，缺失记录标明，禁止借用其他版本数字。
- 日更只跑主策略。参考策略按来源折叠，达标后同步更新注册表、日更、研究映射和文档。先改模板，再构建并核验正式域名。选股标注实际版本，回测展示各版条件与差异。进攻型分时仅小流通盘，主看 D+1 至 D+3 触板与封板，单列可卖表现。旧五日实验按同段成熟样本配对。

## 常用命令

新增脚本按用途放到 [scripts/](scripts/README.md) 各组，使用 `from scripts import ROOT` 和 `python -m scripts.<分类>.<模块>`，同步更新[脚本索引](docs/脚本索引.md)。根目录只保留 `main.py`。两项 LaunchAgent 通过兼容链接 `script -> scripts` 执行 `-m script.daily.…`，调整入口须同步核对配置、工作目录和日志。

```bash
# 查询脚本，可省略 daily 查看所有组
python -m scripts daily

# 日更默认不部署、不发送。发布与邮件按需使用 --deploy / --email
python -m scripts.daily.run_daily_update

# 主策略离线重建。显式指定 daily，缺省 all 会运行移植策略
python -m front.build_site --offline --strategies daily --out ../LMStocker_front

# 在独立目录复核旧版固定期报告，保留原件
python -m scripts.study.run_factor_study --run main-r2-20261215 --report-only --output "$(mktemp -d)"

# 9:25 弱转强竞价
python -m scripts.daily.run_weak_auction --dry-run

# 单策略重建（旧写法仍有效）
python -m front.build_site --strategies tiger_capture --universe main_board \
  --out /Users/a1-6/code/LMStocker_front
```

## 数据/前端要点（速记）

- 日K缓存：`cache/history_deep/`（腾讯 fqkline，800 根/只）；缓存校验「最后一根K线落后>2天」→ 自动重取；收盘日更用 `scripts.data.sync_close_history` 先强刷，失败后补拉一次，再离线构建并校验当日覆盖。
- 历史选股：`data/<策略>/history/<数据日>.json`（不删除）；`changes.json` 近 N 日命中矩阵。
- 前端 SPA 位于 `front/templates/{index.html,app.js,desk.js,patterns.js,review.js,evidence.js,tiger.js,panorama.js,style.css}`，ECharts 在 vendor。前端修改先改模板再构建相邻仓，勿只改生成文件。
- `cache/observations.sqlite3` 保存分钟、板块、首笔量。研究快照在 `cache/studies/`，静态分片在前端 `data/studies/`。日更不会自动重跑研究。
- 策略插件：`src/analysis/strategies/registry.py`；前端生成器：`front/strategies/__init__.py`。
- 前端仓：`/Users/a1-6/code/LMStocker_front`，部署 `npx --prefer-offline wrangler@4.173.1 deploy`（worker `tocker-front`，URL `https://tocker-front.limanduck.workers.dev`）。
- 本机定时：LaunchAgents（`~/Library/LaunchAgents/com.lmstocker.weakauction.plist` 9:25；`com.lmstocker.daily.plist` 16:00）。crontab 在本机写入会挂起，勿用。

## 数据源坑（速记）

- 东财 push2 会临时限流（5 分钟~更久）：先重试/回退，别在失败时密集重试。
- 同花顺 `stock_fund_flow_concept_ths` 支持 即时/3日排行/5日排行/10日排行/20日排行。
- 深交所名录 SSL 易断：重试 4 次 + 合并旧数据（绝不能覆盖成残缺列表）。
- 日更默认采集分钟和板块，分时源故障时可用 --skip-minute。近期 bars 用 sh000300，历史分钟在 cache/minute_history.sqlite3，按来源、代码、日期隔离。用 scripts.data.sample_minutes 增量入库，历史样本与真实指数截面分开。按需运行 `python -m scripts.data.sync_observations bars`、`boards`、`auction`。bars 同步当日股本估值，也可单跑 float，严禁跨日回填。详见运行手册。
- `.env` 未配置 QQ SMTP 时日报会跳过发送，需设置 `EMAIL_ADDRESS` / `EMAIL_PASSWORD` / `TO_EMAIL`（模板见 `.env.example`）。
- 弱转强竞价已改走腾讯 `qt.gtimg.cn`（实时行情）+ `day/query`（09:30 首笔量代理，不等于已验证的 09:25 竞价量），不再依赖东财盘前快照（易限流）。

## 开发流程

1. 读 `ai-work/` 最新需求；拆子需求并记录 todo。
2. 先改数据层（数据源/缓存/增量），再改生成器/前端，最后脚本与文档。
3. 每次改完跑：`python -c "import ast..."` + 小样本 `python -m front.build_site --offline --limit 28 --out 临时目录` + 分别对 app.js 与 desk.js 执行 `node --check`。不要覆盖完整数据。
4. 更新 `docs/spec/*`（实现妥协、限制、用法），写 `ai-work/开发记录_<date>.md`。
5. commit + 重试 push 到 `origin`。

## Review 记录

- [2026-12-21 汇总](docs/reviews/2026-12-21/README.md)及[待修清单](ai-work/审查待办_2026-12-21.md)。先检查长时间运行的收盘进程、独立的上一交易日和竞价发布结果。12 月 18 日盘前快照已确认错日，保留作故障样例。局部 `--end-date` 补算可能截断后续活动回放，先看运行手册。

- 2026-12-15 的项目 review 与已修复项见 docs/spec/review.md。
