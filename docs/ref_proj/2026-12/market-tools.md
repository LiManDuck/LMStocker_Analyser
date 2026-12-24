# 沪深主板数据源与回测框架选型

2026-12-24 · [本地样本与复查代码](market-checks.md) · [当前数据源](../../spec/data_sources.md) · [研究和日更入口](../../spec/architecture.md)

**建议先试 RQData 的盘前撮合快照、历史分钟和逐日股票状态。** 第一轮只读对比，保留现有日更和自研选股。天勤作为分钟和实时行情的候选对照，先按相同样本比较。回测优先借用 vn.py 的接口设计，独立验证少量已冻结信号。WonderTrader 等到有可重复的回放性能瓶颈再评测。常规期货 CTP 不列入沪深主板行情备选。

调研核对了官方文档、公开源码和本地数据。下文给出查阅时的版本与建议验收条件。没有购买服务、登录第三方账户、运行外部项目或测得供应商的响应速度、覆盖率和收益改善。代码许可与行情使用范围分别核实。没有把任何新依赖、交易模块或外部数据加入生产环境。

## 先解决哪个问题

| 项目 | 对本仓最有用的能力 | 成本和主要限制 | 建议 |
|---|---|---|---|
| RQData | 核对弱转强真实撮合量、短线分钟窗口、历史股票池、停牌和涨跌停价 | 要确认具体数据权限、实时延迟、流量和展示许可 | 第一顺位试样 |
| 天勤 TqSdk | A 股行情订阅、股票分钟及 Tick 下载 | 股票完整权限和下载工具在专业版。需验证竞价字段、时间标签和批量限制 | 有试用权限时同样本对照 |
| vn.py / VeighNa | 分离数据接口，按固定信号核验回测 | 安装框架不附带米筐权限，默认撮合规则与本仓有差异 | 先借鉴接口，再做小规模离线复核 |
| WonderTrader / wtpy | 选股调度、外接历史行情、事件回放 | 原生库与本机 Apple Silicon macOS 有适配风险，另有格式转换成本 | 暂缓迁移 |
| CTP | 常见接入支持期货和期权 | 没有证据支持直接免费获得全沪深主板现货行情 | 当前排除 |

**本地证据影响优先级。** 12 月 24 日有日线的 3,178 只中，2,679 只通过当日分钟窗口检查，2,583 只通过连续三日检查。同一批里，499 只没有合格当日分钟记录，具体原因还需逐只核对。盘前快照只有 5 天，494 条中 237 条可和同源首笔量配对，数值全部相等。需要独立数据验证覆盖、量纲和能否及时取得，不能预设新源会改变选股效果。详见[复查条件及限制](market-checks.md)。

**收盘慢的原因单独处理。** [当天运行记录](../../../ai-work/开发记录_2026-12-24.md)显示，4,401 秒中约 2,770 秒处于睡眠。清醒期间约 1,631 秒，其中分钟 565 秒、个股板块 438 秒、热门概念及成分约 240 秒，合计约 76%。[收盘流程](../../../scripts/daily/run_daily_update.py)串行执行这些网络任务。若只替换分钟源，按当天其他步骤不变、分钟耗时降为零的理想情况，也仅省约 9 分 25 秒。先解决主机清醒与联网，分别统计采集、计算和发布耗时。更换回测引擎无法解决合盖休眠。

## RQData 的具体用法

[通用行情 API](https://www.ricequant.com/doc/rqdata/python/generic-api) 和 [股票 API](https://www.ricequant.com/doc/rqdata/python/stock-mod) 分别描述了以下接口。试样优先直连 `rqdatac`，便于控制时间、复权和缺失值。

| 任务 | 可用接口 | 需要验证的细节 |
|---|---|---|
| 历史集合竞价 | [get_open_auction_info](https://www.ricequant.com/doc/rqdata/python/generic-api#rqdata-API-get_open_auction_info) | 取撮合后的 Level-1 快照，保留 `datetime/open/volume`。官方示例时间为 09:25:03，不能硬筛 09:25:00。名称相近的 `get_auction_info` 对应盘后固定价格交易 |
| 开盘前及时性 | [current_snapshot](https://www.ricequant.com/doc/rqdata/python/generic-api#rqdata-API-current_snapshot) 与上述撮合快照分开测 | 核查是撮合后结果还是盘前虚拟量，记录报价时刻、真实接收时刻、是否超过策略截止时间。历史可查无法证明盘前可用 |
| 历史分时和涨跌停 | [get_price](https://www.ricequant.com/doc/rqdata/python/generic-api#rqdata-API-get_price-genericapi) | 分钟显式选 `frequency='1m', adjust_type='none', skip_suspended=True`。日线另取未复权昨收和涨跌停价。默认前复权、停牌补前值会改变比较结果。日线因子继续独立用前复权序列 |
| 当时的股票池 | [all_instruments](https://www.ricequant.com/doc/rqdata/python/generic-api#rqdata-API-all_instruments) 按日期取 `CS`，配合 `get_trading_dates`、[is_suspended](https://www.ricequant.com/doc/rqdata/python/stock-mod#rqdata-API-is_suspended)、[is_st_stock](https://www.ricequant.com/doc/rqdata/python/stock-mod#rqdata-API-is_st_stock) | 逐日重建可见的沪深主板股票，按当时的名称、上市和交易状态筛选。抽查当时存在、现在已退市的股票，不能先与今天的存续名单取交集。基准沪深 300 独立处理 |
| 概念沿革 | [get_concept](https://www.ricequant.com/doc/rqdata/python/stock-mod#rqdata-API-get-concept) 和 [get_stock_concept](https://www.ricequant.com/doc/rqdata/python/stock-mod#rqdata-API-get_stock_concept) | 日期筛的是纳入事件。本次未确认退出记录、首次公开时间、历史修订和同花顺成员口径。仅可独立核对，未核实前不得用于历史选股 |

**接入条件。** [安装和配额](https://www.ricequant.com/doc/rqdata/python/manual#rqdata-quota)注明试用账户每日 1G，实际查 `rqdatac.user.get_quota()`。先比较单股长区间和按日增量的传输量，`time_slice` 可能先取完整区间再切分。按[数据商城](https://www.ricequant.com/welcome/store/)核准所需市场、历史起点、实时权限、并发和报价。本次没有确认覆盖全部所需字段的统一价格。[PyPI 3.8.5](https://pypi.org/project/rqdatac/3.8.5/#files) 有 CPython 3.13 的 macOS 12+ ARM64 安装包，和本机架构相符，尚未安装验证。

## 天勤能否做第二来源

[专业版说明](https://doc.shinnytech.com/tqsdk/latest/profession.html)区分免费可见的指数与专业版 A 股实时和历史行情。[产品页](https://www.shinnytech.com/products/tqsdk)标示股票 Tick 和 K 线从 2018 年起，查阅时专业版标价 14,888 元/年，具体以[购买页](https://www.shinnytech.com/store/tqsdk)与账户授权为准。未核实所有个股的实际起点。若只需要历史竞价，先确认能否取得撮合后的成交量和时刻，再决定是否值得付费。

- [行情请求](https://github.com/shinnytech/tqsdk-python/blob/4ca1760a9d5908d4ff4e55606ed98ad27be829a1/tqsdk/api.py#L492-L545)可用 `get_quote_list` 观察预筛股，示例代码 `SSE.600000` 和 `SZSE.000001`。先测订阅到首条有效报价的时间和断线重连。源码同步回测分支的一次 100 个合约限制，不能当成实时权限上限。
- [DataDownloader](https://github.com/shinnytech/tqsdk-python/blob/4ca1760a9d5908d4ff4e55606ed98ad27be829a1/tqsdk/tools/downloader.py#L34-L74) 的 `dur_sec=60` 取分钟，`0` 取 Tick，股票用 `adj_type=None` 保留原价。多合约按首个合约对齐，首轮逐只拉取，避免停牌、缺行被掩盖。[Kline 对象](https://github.com/shinnytech/tqsdk-python/blob/4ca1760a9d5908d4ff4e55606ed98ad27be829a1/tqsdk/objs.py#L226-L255)标记区间起点。保留原始纳秒时间，明确时区和收齐时间后再统一到窗口终点。
- [回测规则](https://doc.shinnytech.com/tqsdk/latest/reference/tqsdk.backtest.html)描述了从 K 线生成报价时的模拟盘口和零报价量。不能拿这种报价复原真实竞价、封单或同分钟内的先后顺序。即便拿到 Tick 也需验证粒度和字段含义，不能默认每条都是逐笔成交。

## 回测框架如何利用

### vn.py 先拆数据接口，再做独立回放

1. [BaseDatafeed](https://github.com/vnpy/vnpy/blob/799f1db7b46e9d71e1362927a0af9eab00c62ae4/vnpy/trader/datafeed.py#L14-L42)将历史 K 线和 Tick 查询分开。可在本仓给现有采集函数增加按交易日查询、标明截止时间和来源的统一返回格式。把开盘撮合、分钟、日线、证券状态分别处理，单独报告空结果、停牌、权限不足和过期响应。现有 [策略注册表](../../../src/analysis/strategies/registry.py) 和 [主策略版本选择](../../../src/analysis/research_signals.py) 不需要搬迁。
2. [vnpy_rqdata 的取数实现](https://github.com/vnpy/vnpy_rqdata/blob/8cad1ef97efe1a48559abcff6fd741b2cdf2a132/vnpy_rqdata/rqdata_datafeed.py#L235-L279)对沪深股票选 `pre_volume`，空值填零，并把分钟终点向前移动一分钟作为起点。用它与直连米筐比较只能验证转换，两条路径同源。用于本仓原价分钟库前，需排除默认复权、补值和重复移时的影响。
3. [Alpha 回测引擎](https://github.com/vnpy/vnpy/blob/799f1db7b46e9d71e1362927a0af9eab00c62ae4/vnpy/alpha/strategy/backtesting.py#L627-L726)先撮合已挂订单再调用当根 `on_bars`。标的缺当根数据时可能用上次收盘构造内部行情参与撮合，涨跌停由前收乘 1.1 和 0.9 估算，满足条件后按整单成交。这是所查 Alpha 版本的行为，不能推广到所有模块。特别检查缺行情、停牌、特殊限价、除权和同日卖出。两套引擎若都用 10% 估算，即使一致也无法验证真实涨跌停价。
4. [该版项目配置](https://github.com/vnpy/vnpy/blob/799f1db7b46e9d71e1362927a0af9eab00c62ae4/pyproject.toml#L19-L48)要求 Python 3.13 及以上。Alpha 另依赖 Polars、PyTorch 等库。单独建研究环境，固定依赖和引擎提交。导出冻结信号，核对逐笔时点、可成交性和费用，不接券商、账户、仓位管理或委托服务。

同属米筐的 **RQAlpha** 也可作方法对照。[BarMatcher](https://github.com/ricequant/rqalpha/blob/4384c20ad791a2b72491eff3b8abfeefefb13b1f/rqalpha/mod/rqalpha_mod_sys_simulation/matcher/bar_matcher.py#L20-L105)区分当前收盘、下一根开盘、竞价量和成交量限制。买入 RQData 数据不会自动完成引擎接入。其[许可文本](https://github.com/ricequant/rqalpha/blob/4384c20ad791a2b72491eff3b8abfeefefb13b1f/LICENSE)区分使用主体和用途，采用前需确认适用范围，本轮只阅读。

### WonderTrader 的试验前提

[WtBtEngine](https://github.com/wondertrader/wtpy/blob/9fd4cd98feaa6fa2ea084741b3bb2adbe2b6bd78/wtpy/WtBtEngine.py#L264-L276)提供外部历史加载器和[选股调度入口](https://github.com/wondertrader/wtpy/blob/9fd4cd98feaa6fa2ea084741b3bb2adbe2b6bd78/wtpy/WtBtEngine.py#L393-L417)。[C++ 回放器](https://github.com/wondertrader/wondertrader/blob/08b230dd05facf6d650d949bfe51054115a2ecb1/src/WtBtCore/HisDataReplayer.cpp#L3387-L3415)可加载历史 Tick。可先用冻结的 160 只历史股票样本，按原始交易时段做一次三分钟攻击波回放。仅有分钟数据时，同分钟内触板和止损的先后仍须标记未知。

[原生库查找逻辑](https://github.com/wondertrader/wtpy/blob/9fd4cd98feaa6fa2ea084741b3bb2adbe2b6bd78/wtpy/wrapper/PlatformHelper.py#L18-L35)在 Windows 找 DLL，其他系统走 Linux 的 `.so` 路径。仅看到 [PyPI 有 Python 包](https://pypi.org/project/wtpy/0.9.9.3/) 无法保证本机能加载底层引擎。若实测长期历史回放受 CPU 或内存限制，再在匹配原生库的 Linux 隔离环境比较同一批数据的冷启动、格式转换、回放总耗时、峰值内存和信号差异。相同输入下不能解释的结果差异必须先解决。

## CTP 是否能免费取沪深股票

未找到把普通期货 CTP 账户直接用作沪深主板股票实时行情源的依据。[上期技术产品介绍](https://www.shfe.com.cn/sfit/memberbusiness/ctpsoftwareproduct/ctpsoftwaresecondary/)、[VeighNa 接口表](https://www.vnpy.com/docs/cn/community/info/gateway.html)和 [vnpy_ctp 交易所映射](https://github.com/vnpy/vnpy_ctp/blob/bdb50ded4b124820207f89d8318cdbc516eedbed/vnpy_ctp/gateway/ctp_gateway.py#L108-L123)指向期货及相关期权。ETF 期权、股票现货、提供 CTP 兼容协议的转接服务要分开核对。接口表把中泰 XTP、华鑫奇点股票等 A 股渠道另列，具体行情、费用和权限要向提供方确认。

[上证所 Level-1 说明](https://www.sseinfo.com/services/assortment/level1/)区分集合竞价虚拟匹配量和连续竞价累计成交量。[上证所信息许可说明](https://bsp.sseinfo.com/business/?id=1671080829401092098)涉及传播范围。即使某账户可读取行情，也需分别确认沪深两市、自动采集、本地存储、公开站点和邮件展示的允许范围。试验数据留在本机，未获准的内容不进入前端或日报。

## 不购买服务也能先做的两项改进

1. 在[分钟同步](../../../scripts/data/sync_observations.py)后用同一策略池统计目标日和连续三天的可用窗口。把缺失证券与原因分开，先查交易状态和原始时间标签，仅对可恢复的缺口重试。保留至少 230 根和末根 15:00 的原有要求。复查时先核对 [2,679 和 2,583 两个基数](market-checks.md)，不能把有行情响应的股票数当作有效窗口数。
2. [早盘任务](../../../scripts/daily/run_weak_auction.py)已有按报价时钟拆分量源的逻辑。可在独立的收盘后研究任务中对当天盘前留档股票补采同日 09:30 代理量，按代码与交易日配对。只追加对照记录，不修改盘前信号。每周报可配对数、量差分布、样本覆盖日和无法配对原因，逐步扩大两日样本。

## 分阶段验收与停止条件

以下是建议的试验设计，尚未执行外部取数。每轮保存代码版本、数据版本、时间窗口、股票池、原始字段及空缺原因。先冻结比较规则，避免按结果改门槛。

| 顺序 | 固定样本和动作 | 交付与决策 |
|---|---|---|
| 1 · 竞价 | 对照已存 494 条盘前快照。另选沪深各 10 只，连续 20 个交易日取原始竞价、前序量和报价时间。计时用真实接收日志，历史样本不参与延迟统计 | 列出缺行、同单位差异、开盘价差、到达时间中位数和 P95、09:30 前可用比例、量比与入榜变化。发生错日、单位不明或截止后到达时该记录不得用于盘前。无实时权限只做历史复核 |
| 2 · 分钟 | 先抽 20 只缺失股和 20 只有效股，沪深均衡，另测沪深 300。通过后核对全部 499 只，另在原 160 只历史股票的共同区间复查 | 分别统计当日和连续三日窗口新增数、失去覆盖数、冲突数。对齐区间、股与手、原价、午休和收盘集合竞价。对正常完整交易日检查首尾、日成交量与收盘价，差异逐项归因。缺失不补零，无可解释增量不引入 |
| 3 · 概念 | 固定两周实际交易日，对照同花顺资金流表每日前八、概念成员快照及按当时可见信息取得的第三方成员 | 先核排名口径和时间，再报同名重合、同位命中和成员交集除以并集。标明缺名单、采集日和退出未知。继续用[原榜复核逻辑](../../../front/concept_ranks.py)，没有退出历史时不反推每天成分 |
| 4 · 独立回测 | 从已冻结批次挑普通收盘信号、开盘竞价、停牌、除权、一字板、同一分钟同时触及涨停和止损、行情缺失。固定代码、日期、版本、成本和退出窗口，先同源双引擎，再同引擎换数据 | 按笔检查进入日、开盘价、最早可卖日、退出原因、原价及净收益，最后比较榜首和前三。逐笔差异须有归因，不能只比收益均值。2026 年样本已使用，仅作复查 |

### 与现有项目的衔接

- 使用 `600000.XSHG / 000001.XSHE` 或 `SSE.600000 / SZSE.000001` 时保留市场和品种，再转成本仓六位代码。指数 `sh000300` 和深市股票分开。策略仍限沪深主板。分钟数据按来源隔离，沿用[历史库](../../../src/data/minute_archive.py)的来源、证券、交易日键。[近期库](../../../src/data/observations.py)的 `bars` 只有代码和日期，不宜直接多源混写。竞价先按[独立样本处理](market-checks.md)，保留原始时间。
- 普通信号 D 日收盘确认，最早下一交易日开盘进入。弱转强以信号日开盘为观察基准，撮合后才获知的信息不能证明能在该次撮合成交。各策略均须等到买入后的下一交易日才可卖出。缺行情不得按信号价成交。对照[首触规则](../../../src/analysis/price_exit.py)时分开记录保守估算与有时间证据的顺序。
- 候选数据单独存放，先在离线研究批次比较。记录每日流量、耗时、超时、配额、缺口和人工复核工时。没有合适权限，或新增覆盖和节省的时间不足以抵消维护成本时，保留原链路。未来启用也需保留原始快照、旧版本和切回原来源的配置。不能通过降低[日线发布日期校验](../../../scripts/data/sync_close_history.py)来提高发布成功率。

### 资料范围

源码链接指向核对时的固定提交，商品页面、服务权限及价格可能变化。客户端许可见 [TqSdk](https://github.com/shinnytech/tqsdk-python/blob/4ca1760a9d5908d4ff4e55606ed98ad27be829a1/LICENSE)、[vn.py](https://github.com/vnpy/vnpy/blob/799f1db7b46e9d71e1362927a0af9eab00c62ae4/LICENSE)、[WonderTrader](https://github.com/wondertrader/wondertrader/blob/08b230dd05facf6d650d949bfe51054115a2ecb1/LICENSE) 和 [wtpy](https://github.com/wondertrader/wtpy/blob/9fd4cd98feaa6fa2ea084741b3bb2adbe2b6bd78/LICENSE)。行情权限、历史覆盖和实际延迟以试样及服务约定为准。
