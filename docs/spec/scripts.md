# 运行与复核

在分析仓根目录执行。脚本使用项目当前 Python 环境，静态站默认写入同级 LMStocker_front。未指定部署和邮件选项时无需 Cloudflare 或 SMTP 账号。

## 放量急拉回放

在已有日线、沪深 300 和近期分钟缓存上执行。首次构建该策略补 20 日，以后日更跟随主策略。下面的补充下载只用于 [2026 年 11 月和 12 月快照](data_sources.md)，依赖 PyArrow。历史批次已冻结，复跑需改用未占用的批次名。按顺序导出研究、追加参数、再构建站点。

```bash
PYTHONPATH=cache/study_lib python -m scripts.data.import_rally_minutes --fetch
python -m scripts.study.run_strategy_grid rally_gain --run "$NEW_RUN"
python -m front.study "$NEW_RUN"
python -m front.catalog
python -m front.build_site --offline --strategies volume_rally --replay-days 20
```

## 定时运行与异常排查

本机 LaunchAgents 在工作日 09:25 执行 `python -m script.daily.run_weak_auction --deploy --email`，16:00 执行 `python -m script.daily.run_daily_update --deploy --email`。旧路径 `script` 为指向 `scripts` 的相对符号链接。两个任务均将分析仓根目录设为 `WorkingDirectory`。`ProgramArguments` 按解释器绝对路径、`-m`、模块名及各选项逐项存放，`RunAtLoad` 为 false。源码见 [scripts/daily/](../../scripts/daily/)。工作日排程没有交易所休市日校验。下面的命令只检查状态。

竞价写入通过校验的快照后，--email 直接使用本次结果发给任务环境 TO_EMAIL 指定的两位收件人，随后发布页面。空选日会发送筛选各步数量，量来源列明盘前和 09:30 代理。过期、覆盖不达标、--dry-run 均不发结果。SMTP 部分拒收时任务标记失败，仍尝试部署。检查日志时分别核实竞价邮件提交和 Worker 版本，前者不能证明对端已进收件箱。

```bash
launchctl print "gui/$(id -u)/com.lmstocker.daily"
launchctl print "gui/$(id -u)/com.lmstocker.weakauction"
ps -axo pid,ppid,lstart,etime,command | grep -E 'run_daily_update|sync_market_data|run_weak_auction'
tail -n 25 logs/daily.log
tail -n 25 logs/auction.log
```

1. 先查本次启动时间、父子进程和日志最后动作。正在运行时显示的 `last exit code` 可能属于上一次。12 月 21 日审查发现 17 日收盘任务仍在等待市场同步，迁移时已结束该实例并重新加载两项任务。恢复时先保存现场，核对旧任务的进程组和调用参数。旧主进程带部署与邮件开关，只结束子进程可能让它继续发布。不要在旧任务仍运行时重复启动整条链路。
2. 确认旧作业已妥善处理，排程无残留进程，再检查主板和指数真实最后交易日、行情覆盖以及最近一次构建。独立核实开市日历。12 月 18 日个股与指数缓存曾同时停在 16 日。仅互相对齐不能证明新鲜。禁止使用收盘后代理数据重造 09:25 原件。
3. 对照 `data/site.json`、对应 `selection.json`、Worker 成功版本和线上名单日。12 月 18 日竞价本机写入成功，但日志中自动部署失败。12 月 21 日迁移前，竞价任务自然触发，09:25:34 记录部署成功。重新加载会重置运行次数。迁移后的首次自然触发要分别验证。详见[运行异常与验收](../../ai-work/审查待办_2026-12-21.md)。

### 区分运行时间、系统休眠和发布失败

先用 `launchctl print` 确认任务是否还在运行。正在运行的任务可能显示上次退出码。合盖时两项任务都可能延后启动，也可能只在短暂的后台唤醒期间取得进展。用以下只读命令核对本机记录。

```bash
pmset -g log | awk -v day="$(date +%F)" '$1==day && ($4=="Sleep" || $4=="DarkWake" || ($4=="Wake" && $5=="Wake"))'
pmset -g assertions
```

日更分步、总计和共用发布入口比较单调时钟与实际起止间隔。差值达到 5 秒时同时打印二者。单调时钟包含本机清醒期间的联网等待，并非 CPU 耗时。差值也可能来自校时，需核对系统电源日志。已超出某步的表面时长不能单独证明发生超时。对于迟到的早盘采集，以实际行情时间解释，避免把开盘后采集的结果当作 09:25 真实快照。

收盘同步概念轮动加 `--require-today`，按实际取得目标日收盘价的数量验收。目标日覆盖低于本次请求数量的 80% 时记录告警，不阻塞主策略和发布。仅有旧收盘值记为 `stale`。页面轮动日期仍由有效相邻收盘收益覆盖确定，每日热门榜单独核对自己的数据日。

### 竞价的昨收检查

正常工作日按昨天验收，周一按上周五验收。若个股最新日线早于最近工作日，另读腾讯沪深 300 的 `day/query`，取今天之前最新一日并要求有 15:00 记录，以区分长假和漏同步。不能独立确认时直接报错。基准日线必须同日，主板当日覆盖至少 80%。失败时不写名单、不部署。现有早盘原件不重算。新记录的 `expected_previous_day`、`actual_previous_day` 用于排查。

这项检查不能替代交易所日历或逐股除权核对。如果供应商也滞后，仍有误判可能。工作日休市时仍需要当日报价才能写入。

跨日补跑先恢复目标日的日线、基准和分时，排除其后的行情，保留原采集时间和缺失项。先离线构建收盘结果，按数据日生成日报，再合并下一交易日早盘记录。补发旧日报时须核对主题日期，默认发信入口的主题日期取本机当天。发布后核对线上数据再补发，先查邮件日志避免重复。

弱转强缺少盘前快照时，可将开盘价和腾讯 09:30 首笔量的事后模拟单独写到站点的 `data/weak_to_strong/auction_replay/YYYY-MM-DD.json`。使用该策略的 selection 格式，`source` 为 `replay`，说明实际可用的首笔均量日期。只在策略和日期匹配、同日有正式收盘记录且没有竞价原件时随历史选股列出，原收盘排名不变。缺失 09:25 的原始成交量无法通过历史日线还原。

### 收盘日线检查和补拉

[日更](../../scripts/daily/run_daily_update.py)在市场概览、轮动之后先运行[收盘日线同步](../../scripts/data/sync_close_history.py)，再同步分时和板块。沪深 300 须覆盖上海当天，主板日线实际落盘覆盖须达 80%。首轮分批强刷。若接口拒绝、整批没有当天行情或覆盖不足，先执行分时和板块，距失败至少 5 分钟后运行一次 `--only-missing`，已到当天的基准和股票不再请求。两轮各限时 900 秒。补拉仍不达标就退出，保留旧页面，不发日报。正常日更在日线检查通过后采集两周概念，再以 `--offline --require-today` 构建主策略。构建仍校验行情日、覆盖和基准。重试范围仅限日线，不重复选股、发布或发信。排查时在 `logs/daily.log` 搜索“沪深300”“累计响应”“落盘覆盖”和“补拉缺失收盘日线”。

若市场、分时与板块都已完成，确认没有其他收盘进程再手工恢复。以下命令只更新缓存和本地站点。核对 `data/site.json`、`data/market.json`、各主策略 `selection.json` 以及早盘原件之后按需发布。当天停牌或历史太短的股票可能一直缺失。

```bash
python -m scripts.data.sync_close_history --only-missing &&
python -m front.build_site --offline --require-today --strategies daily --top 40 --backtest-top 60 --out ../LMStocker_front
```

## 日常入口

运行 `python -m scripts daily` 查看入口，其他组见[脚本索引](../脚本索引.md)。新版日更限制主表同步为 600 秒、大盘同步为 900 秒、概念轮动为 210 秒、各观测采集子任务为 3600 秒、站点构建为 1800 秒。主表或大盘超时记失败，后续步骤仍会尝试执行。构建失败停止发布与发信。这些限制只对新启动的进程生效。

`python -m scripts.daily.refresh_tracking` 只刷新近一个月已有选股的后续走势，`--offline` 用本地行情，`--all` 重刷历史。具体见[看盘和更新](panorama.md)。

```bash
# 主表、市场、重拉日线和站点。含分钟和概念，--skip-minute 可跳过分钟
python -m scripts.daily.run_daily_update

# 收盘后另行积累板块、首笔量及分钟线，可重复运行
python -m scripts.data.sync_observations boards --workers 3
# 只取当天流通股本快照，bars 命令也会尝试采集
python -m scripts.data.sync_observations float
python -m scripts.data.sync_observations auction --workers 3
python -m scripts.data.sync_observations bars --workers 3

# 同一流程中采集并刷新分时，耗时取决于接口
python -m scripts.daily.run_daily_update --observations boards auction bars --include-minute

# 离线构建，发布使用正式域名，需提前准备股票名录和缓存
python -m front.build_site --offline --strategies daily --replay-days 35 --history-display 35 --out ../LMStocker_front
cd ../LMStocker_front && npx --prefer-offline wrangler@4.173.1 deploy
```

补充采集默认按名录中 00、60 开头的股票，`--all-shares` 可请求其他市场，具体支持依来源而定，策略仍限主板。连续失败时暂停并保留缓存，等来源恢复再执行。前端 `--offline` 使用本地日线和基准，若名录也缺失需先同步。小样本 `--limit` 使用独立输出目录，避免覆盖正式站点。生成分时页面本身只读本地数据。日更在线时采集 bars 和 boards。

## 复现与新增研究

下列为日线和专项研究的示例，使用不同的新编号。`auction`、`minutes`、`archive` 的 `--base` 指向同一日线快照。行情指纹不同不能强行共用价格。新增研究不自动修改日更版本。

```bash
python -m scripts.study.run_strategy_grid daily --run daily-check-01
python -m scripts.study.run_strategy_grid auction --run opening-check-01 --base daily-check-01
python -m scripts.study.run_strategy_grid minutes --run minutes-check-01 --base daily-check-01
python -m scripts.study.run_strategy_grid archive --run history-check-01 --base daily-check-01
python -m front.study daily-check-01
python -m front.study opening-check-01 --price-run daily-check-01
```

`scripts/study/run_factor_study.py` 是旧版固定期研究工具。`--report-only` 会重新写报告，复查时用 `--output` 隔离输出目录。早期弱转强批次未必含当日入场标记，重算可能改变原口径。弱转强当前口径用上面的 `auction`，Tiger 与进攻型分时分别走下面的专项研究。

```bash
# 基于原 SQLite 重建报告，保留已有快照
python -m scripts.study.run_factor_study --run main-r2-20261215 --report-only --output "$(mktemp -d)"

# 在本地行情上重跑固定期版本，给出全新编号
python -m scripts.study.run_factor_study --run my-study-01
python -m front.study my-study-01 --out ../LMStocker_front

# 仅在数据源可用时尝试补充早期日线并复核日更版本
python -m scripts.data.sync_study_history --workers 2
python -m scripts.study.run_factor_study --run my-early-01 --extended --compare-active \
  --strategies bottom_volume_board conditional_strength market_regime_strategy railroad_strategy
```

本地原始快照未进 Git。仅有两个 Git 仓时可以查阅已提交的 [指标表](../research/main-r2-20261215/versions.csv)、参数、案例和完整网站，无法保证重新请求的历史与当时逐分相同。完整研究需有 `cache/history_deep/sh000300.json`、个股日线、股票名录及补充数据。扩展研究先核对 extended 股票数，覆盖不齐时不宜加入截面 RPS。

报告输出到 `cache/studies/<run>/`。检查各 summary.json 的 selected、reason、样本天数、复查表现和实际参数。采用新批次时先完成 `front.study` 导出，再将 `config/research.json` 的 run 和全部 versions 一起改到对应版本，重新构建网站。单策略批次可在 overrides 按策略名指定。更新主批次时同时检查旧的覆盖项及共用行情的依赖。

早期虎捕固定期追加实验使用以下命令导出。跨批次复用价格先校验日线指纹与分片是否存在，保留提供行情的主批次。

```bash
python -m front.study tiger-r3-20261215 --price-run main-r2-20261215 --out ../LMStocker_front
```

调整日期切分时同时更新审计和前端的年度标记，本轮专项复核固定为 2026 年。

## 历史补算与竞价

优先用 `python -m front.build_site --offline --strategies 策略键 --replay-days 250` 重算至最新数据日。`scripts/daily/run_recompute.py` 的 `--end-date` 早于最新交易日时，后续已存在的活动回放可能从页面消失。`--out` 单独换目录仍共享本机选股库。在修复之前避免对正式数据执行此类局部补算。`--force` 是另一项覆盖开关，省略它也不能防止回放范围收缩。

```bash
# 交易日 09:25 以后联网检查早盘结果，不修改前端
python -m scripts.daily.run_weak_auction --dry-run
```

补算默认 `--days 10`，`all` 不含分钟策略，指定 offensive_intraday、bottom_surge 或 index_rebound 时必须有分钟历史。`--force` 会替换普通历史，同日实时竞价保留。早盘脚本无当日有效报价时停止写入。去掉 `--dry-run` 会更新本地选股和导航，收盘构建补充跟踪。

## 旧入口与本机定时

- `scripts/data/sync_stock_data.py` 可选 `--master-only` 或 `--snapshot-only`。`python -m scripts.data.sync_market_data --days 24` 同步市场。`scripts/data/refresh_history.py` 单独采集日线。
- `scripts/backtest/run_strategy_backtest.py` 使用通用固定观察期。历史 `run_*_recall.py`、`scripts/backtest/run_bottom_volume_sweep.py`、`scripts/backtest/run_offensive_experiment.py` 保留原实验和卖点定义。主站版本对照统一读新研究。
- 定时入口、工作目录、日志及开市日校验见[定时运行与异常排查](#定时运行与异常排查)。迁移到模块调用后，日志仍写入 `logs/auction.log` 和 `logs/daily.log`。
- `--deploy` 使用前端仓的 Wrangler 和本机 Cloudflare 登录。`--email` 依赖 .env 中 EMAIL_ADDRESS、EMAIL_PASSWORD、TO_EMAIL。`--email-dry` 可查看日报。它仍会执行前面的日更步骤，只想预览已有文件时见[邮件手册](../../EMAIL_SETUP.md)。

## 第二轮更新

见[完整脚本清单](../脚本索引.md)。日更调用 `--strategies daily`，默认十一项，`--skip-minute` 跳过四项分时。参考组不选股、不重算、不写入日报。下班后采集使用 `--require-today`，行情不是上海当天日期会停止发布。`--skip-history` 将前端行情构建改为离线，主表与市场采集仍会执行，日期需另行核验。09:25 只读本地前收盘日线，报价迟到时在竞价窗口最多取四次，候选盘前量记入 `auction_open`，来源为 `snapshot`。清空结果和行情缺失分开，后者保留旧版。两条任务共用 scripts/daily/publish_site.py，部署使用原环境，Node 目录加入 PATH，超时 600 秒。站点为[正式 Worker](https://tocker-front.limanduck.workers.dev/)。

### 人工研究命令

先按[数据手册](data_sources.md)准备冻结数据。命令从分析仓根目录执行，新的研究编号不可复用。研究生成与正式主版本配置分开，直接运行 `all` 才会同时刷新移植参考。Astra 页面仅读人工研究。

```sh
# 公开项目筛查，缓存说明，不执行被研究项目
python -m scripts.data.catalog_sources
# 基于已有 main-r2-20261215 快照，单独对次新修正做复核
python -m scripts.study.run_reference_study --listing-only --run trial-listing
python -m scripts.study.run_factor_study --run trial-listing --report-only
# 新策略及跨数据源复核
python -m scripts.study.run_astra_study --run trial-astra
python -m scripts.study.run_astra_study --run trial-astra --early
python -m scripts.check.index_timing cache/studies/trial-astra/index_common.json
python -m scripts.check.run_peer_checks --out cache/studies/trial-checks
# 主策略再优化还需 tiger-r3-20261215，核对两批价格指纹
python -m scripts.study.run_rank_study --run trial-rank
python -m scripts.check.paired_rank cache/studies/trial-rank
python -m scripts.check.rail_validation cache/studies/trial-rank/early-rail.json
# 逐版文档从配置指定的批次生成，旧档案须具备各自原始快照
python -m scripts.report.strategy_results
python -m scripts.report.strategy_results --archives
python -m unittest discover -s test -p 'test_*.py'
```

`scripts/study/run_reference_study.py` 不加 `--listing-only` 时运行全部移植和三个旧动量策略。次新为 S2，其余为 S1。归档前检查 [策略总表](../strategies/README.md) 的逐版链接及文档差异。首次使用已存在编号的历史报告应只用 `--report-only`，不要用新行情改写原始版本。

## 冻结分钟实验

已有 `cache/minute_history.sqlite3` 时可跳过归档。以下是建库与重跑方法，需已有 `main-r2-20261215.sqlite3` 和 [历史日线源](data_sources.md#历史分钟档案)。示例使用新批次名，已有快照不会覆盖。近期研究限定 2026-12-04 至 12-15，修改日期或数据源时请另开批次。

```sh
python -m pip install -r scripts/requirements-research.txt
python -m scripts.data.float_history
python -m scripts.data.sample_minutes --count 160
# 已经有下载文件时只做增量入库
python -m scripts.data.sample_minutes --import-only
python -m scripts.study.run_pulse_study --run pulse-check
# 独立核对近期库单波过滤，只读。不依赖上面的历史抽样。
python -m scripts.check.audit_pulse_waves --start 2026-12-04 --end 2026-12-18
python -m scripts.study.run_minute_study --run minute-check --history
python -m scripts.study.run_minute_study --run minute-latest-check
python -m scripts.backtest.reprice_weak --run weak-next-check
python -m front.study pulse-check --price-run main-r2-20261215
```

原始需求记录见[分时研究](../research/minute-20261216/README.md)。下载中断可重新执行，`--mirror` 使用相同提交号的镜像。分钟研究与小票实验均可先加 `--prepare` 增量预计算，不冻结不完整样本。以配置中的批次重建报告与选股时，在根目录执行以下命令。前端只读取已导出的研究，交易日不完整时不要覆盖生产选股。

```sh
python -m scripts.report.strategy_results --runs pulse-short-20261216 minute-history-20261216 minute-recent-20261216 weak-next-20261216
python -m front.build_site --offline --strategies offensive_intraday,index_rebound --replay-days 8 --out ../LMStocker_front
python -m front.build_site --offline --strategies daily --skip-selection --out ../LMStocker_front
```

## 轮动、历史回放与信号图

收盘完成日线验收和观测采集后，另给 [两周概念采集](../../scripts/data/sync_concept_history.py) 最多 240 秒。`--skip-market` 同时跳过。工作日上海时间 15:05 后才采集。更新当日前八和窗口内缺名单的概念、个股 F10、非主板及缺长日线的成分行情。首次运行应先备好主表、沪深 300、概念榜和轮动日线。补采可重跑已有日期的当日缓存，低频分批更新 F10，限流即暂停。采集不成功仍继续原日更流程。核对日志中的“可查成员”、前端的采集日及部分覆盖提示。可查成员只表示该概念有名单，不能保证全量。

16 点脚本同步概念指数，最多额外等待 210 秒。超时保留有效缓存与实际截止日。`--skip-market` 同时跳过指数同步。两个发布任务共用 `scripts/daily/publish_site.py`，使用本机已验证的 Wrangler 4.173.1 并优先使用 npm 缓存。

```bash
# 手工补采概念收盘
python -m scripts.data.sync_rotation --workers 3
# 近两周热门概念。日更默认每轮补 300 份最旧的 F10，首次可另加 --refresh-bj 更新北交所名录
python -m scripts.data.sync_concept_history --workers 2 --tag-limit 300
# 从已有冻结研究数据库提取分钟信号图，仅重导研究时需要
python -m front.minute_charts --history --runs pulse-wave-20261221 minute-history-20261216
python -m front.minute_charts --runs minute-recent-20261216
# 补主策略历史与冻结参考的原始前十，需要已有研究分片与主板日线
python -m front.build_site --offline --require-today --strategies daily --replay-days 120 --replay-reference-days 120 --history-display 30 --top 40 --out ../LMStocker_front
```

`--replay-days` 按策略版本更新独立回放包，保留真实快照。上述手工命令含四项分时，须先准备收盘分钟数据。回放窗口内每个交易日完整分钟覆盖需达到股票池的 80%，止跌后进攻还要求完整的沪深 300 分钟线。历史研究中的 ETF 代理不混入近期回放。`--replay-reference-days` 仅显式导入既有研究版本的排名，不启用参考策略自动选股。`--history-display` 控制命中变化矩阵的长度。早盘只合并竞价快照，保留上个收盘截止日，收盘后再更新价格和同日收盘记录。

## 策略参数归档

完成新研究并导出到相邻静态仓后，执行 `python -m front.catalog --out ../LMStocker_front`，按策略和批次追加 [版本参数](../strategies/parameters.json)。已有键不改写，调整参数或算法必须新设批次和版本。随后构建站点，按策略生成 `data/parameters/<策略键>.json`。首次接入新的 Tiger 批次时先运行下方流程导出该批次，再归档。无研究分片的小样本不会覆盖已有正式档案。详细要求见[开发规范](strategy_versions.md)。

## Tiger 合并回测

1. 先准备主板 800 日日线和沪深 300 交易日历。为补足早期窗口，同步可校验的历史扩展段、复权面板和历史未复权快照。见[本批覆盖](../research/tiger-v3-20261221/README.md)。
2. `python -m scripts.study.run_tiger_study --run tiger-v3-YYYYMMDD` 写入全新的冻结批次。将 YYYYMMDD 换成实际日期。回测保留全部名次，每只信号股独立保存行情。已有批次不会覆写。
3. `python -m scripts.study.run_tiger_study --run tiger-v3-20261221 --report-only` 从相应冻结数据生成逐版文档、总报告与完整 CSV。新版本换成对应研究批次名。核对分支原始笔数、重叠优先规则、每年完整样本和命中数。
4. `config/research.json` 的 `tiger_run` 选择总回测，`versions` 中两个旧策略键映射 J3、E2。运行 `python -m front.build_site --offline --strategies daily --replay-days 250 --history-display 30 --top 40 --out ../LMStocker_front`。先核验模板、数据和分支版本，再发布。
5. 普通日更重算最新信号和历史价格，沿用冻结研究。更新三年样本时另建批次。旧的 `scripts/study/run_factor_study.py` 固定期研究保留作归档，不能拿其涨幅作为 60 日最高倍数分布。执行 `node --test test/test_pattern_charts.js` 检查图表渲染逻辑。

## 三态活跃度与概念维护

本轮两组分别对应 `state-active-20261221` 和 `state-balanced-20261221`。复跑前指定两个未使用的批次名，示例只在价格指纹和已发布的 daily-grid 一致时复用旧分片。

```bash
python -m config.concepts
python -m scripts.study.run_strategy_grid conditional --run "$NEW_ACTIVE"
python -m scripts.study.run_strategy_grid balanced --run "$NEW_BALANCED"
python -m front.study "$NEW_ACTIVE" --price-run daily-grid-20261221
python -m front.study "$NEW_BALANCED" --price-run daily-grid-20261221
python -m front.catalog
```

若报价已经更新，去掉第一批的 `--price-run`，第二批仅在指纹一致时复用第一批。确认结果后再调整 `config/research.json` 的日更与研究指向。字典维护见[上位概念](panorama.md#维护上位概念)，不会自动修改研究中的选股。复算当期主策略使用以下命令，旧版原件另留。

```bash
python -m front.build_site --offline --strategies daily --replay-days 250 --history-display 30 --top 40 --out ../LMStocker_front
```

### 历史走势回顾

[完整口径与复现](../research/shape-review-20261224/README.md)。使用 `python -m scripts.study.run_shape_review --out cache/shape_check` 在已准备的缓存上复核。首次准备需要研究依赖、本地已核验的原价包，并加 `--prepare --fetch`。保留原样本，缺失与冲突独立计数，后续扩展另建版本。日常构建读取 `docs/research/shape-review-20261224/r2/` 的 `review.json` 和 `paths.json`，校验重叠日线后拼接展示数据，不重新联网或重算策略。
