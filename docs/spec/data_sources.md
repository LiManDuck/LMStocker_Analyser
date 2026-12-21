# 数据来源与配置

所有选股、排序、调参和跟踪都取指定股票池与沪深主板的交集。采集侧保留其他市场数据。研究基准为沪深 300。以下数量取自截至 2026-12-15 的本地快照，后续请求可能返回不同日期和复权值。

## 2026-12-21 补充核对

- 盘前先独立核对市场上一交易日，再核个股与指数各自截止日。12 月 18 日盘前两份缓存都停在 16 日。仅凭缓存一致和覆盖率仍会选错，详见[异常记录](../../ai-work/审查待办_2026-12-21.md)。
- 长期分钟库大部分交易日 241 根，近期库常见 238 根，缺少 09:30、14:58 和 14:59。不同数据源不能用补零或延用上一分钟伪造连续路径。原价成交、前复权日线和当时股本分别标识。12 月 18 日有日线及分钟的 2,828 只中，11 只按股与手换算后的总量偏差超过 2%。
- 市场接口缓存含自然日，空响应可能被记为零，个别交易日与日线不一致。涨跌停池、主板收盘价近板估算、按原价昨收计算的封板分别解释。不能以同一个总数互相替代。

## 现有来源

| 用途 | 来源与存储 | 使用条件与取舍 |
|---|---|---|
| 股票名录 | 交易所、AKShare，本地 `cache/a_share_list.json` | 名录失败保留旧记录，合并并检查规模。现存名单不具备历史退市股覆盖 |
| 前复权日线 | 腾讯 fqkline，`cache/history_deep/<symbol>.json` | 请求至少 800 根，短请求只截断返回值。缺失、乱序或过短响应不当作新行情。收盘前剔除盘中日线，失败可回退旧缓存，构建时再按日过滤 |
| 扩展日线 | 腾讯分段请求，`cache/earlier/*.z` | 仅研究使用。与当前段至少三个收盘价重合且价差不超过千分之一才拼接。接口返回 501 时暂停并保留已完成部分 |
| 个股行业及板块 | 东财 CoreConception 的 ssbk，SQLite 表 boards | 3,193 只。按首项近似行业，后续标签含概念、地域、指数、风格，可能错分。存采集日，仅供展示，不能拿现有归属解释历史信号 |
| 分时 | 新浪 CN_MarketDataService.getKLineData，SQLite 表 bars | 每次尝试取近 1,970 根，按股票和日期压缩。3,070 只，23,148 个股票日。每日至少 230 根且最后时间为 15:00，信号端再校验顺序、窗口与每日边界。兼容旧 `cache/minute_1min`，不保证每分钟无缺失 |
| 首笔量代理 | 腾讯 day/query 的 09:30 记录，SQLite 表 auction | 3,193 只，15,887 个股票日。每次仅返回最近几个开市日，各股日期可能不同。不能由它证明 09:25 的实际成交量或成交能力 |
| 早盘实时 | 腾讯 qt.gtimg.cn 行情，结合 day/query | 先用前一完整日线预筛。只接受当日 09:25 后报价，按报价时钟选量源，09:30 前仅用快照量，之后仅用首笔代理，禁止跨时回填。逐笔记来源和报价时间。历史量至少覆盖最近两个交易日 |
| 大盘 | 本地指数行情、东财涨跌停池、同花顺行业资金流和多周期概念排行 | `cache/market` 按日期增量。外部排行和涨跌停池范围随来源，市场宽度、昨日涨停股晋级、当前行业与板块等权表现仅用主板池 |
| 主表行情 | 东财快照、交易所名录 | 接口有 SSL 中断、限流和字段变动的可能。缺失的市值、实际换手率、封板时间不作为已知历史量 |

`cache/observations.sqlite3` 使用 WAL。主键为股票代码和交易日，每批提交，重跑跳过当日已存在的行。分钟记录仅以根数不少于旧值的同日记录替换。旧分钟目录被读取但不批量迁移。完整成交额、精确涨停价和历史 ST 状态仍有缺口。

## 可选补充数据源

按本轮研究的影响排序。下列接口已核对公开说明，尚未接入或付费，也没有读取任何账号。若后续选用 Tushare Pro，可在本机单独设置环境变量 `TUSHARE_TOKEN`，只需告知已开通的权限、可用历史范围与频率，不要把令牌贴进消息、Git 或前端。仅设置变量不会自动启用这些接口。

1. **开盘竞价**优先验证弱转强。[stk_auction_o](https://tushare.pro/document/2?doc_id=353) 需要单独开通“集合竞价成交”。文档列出 2010 年起的历史，单次至多 10,000 行，交易日 20 时更新，量用股。先按交易日回补，按来源分表，统一手与股。它可用于收盘后核验，不能代替早盘即时行情。
2. **历史分钟**用于验证进攻分时。[stk_mins](https://tushare.pro/document/2?doc_id=370) 需要单独开通“A股历史分钟”。说明覆盖 2010 年以来的 1 分钟等周期，每次至多 8,000 行。先取数十只股票做时区、午休、复权、量纲与重复时间检查，再按股票和月份归档。
3. **逐日涨跌停价**用于提高不可买和锁板判断质量。[stk_limit](https://tushare.pro/document/2?doc_id=183) 文档列出 2,000 积分门槛。需要同期未复权 OHLC、昨收和复权系数，不能直接把原始限价与前复权价格比较。
4. **历史行业**用于同板块基准。[index_member_all](https://tushare.pro/document/1?doc_id=335) 文档列出 2,000 积分，需一起查询历史与现行成分，并按纳入、剔除日期还原当日行业。行业成员表无法还原不断变化的题材标签。

日更采集、重试和离线重建见 [运行手册](scripts.md)。

## 已用于第二轮的资料

- [公开历史行情包](https://github.com/noblechang/a-share-data/releases/tag/FREE_DATA_v0) 的 `a-share-raw-v0.tar` 存于 `cache/sources/raw.tar`。SHA256 为 `9e5d9d7386f695f5b255b4d44adb435aec410c5df4276f8db44be111deed0d35`。脚本先校验再按成员流式读取，保留 2016 年以来 3,400 只曾出现的主板代码，截止 2026-09-24。用未复权前收串联价格，按原始状态检查 ST、停牌、首五个有效日及估算开盘涨停。这个独立池用于早期验证和双虎抽查，不能消除主批次的当前名录偏差。
- [申万行业变更](https://www.swsresearch.com/swindex/pdf/SwClass2021/StockClassifyUse_stock.xls) 本批通过 AKShare 获取，共 12,944 行。转换后 `cache/sw_raw.csv` SHA256 为 `75584f138f12eee1ea81c7523ca267182af5052af1454d204eb4e51eb6e9e4f0`。使用计入日期和更新日期较晚者，只取已知的最新有效分类。取前两位为一级、前四位为二级。更新日期不能精确证明披露时刻，细分行业也不能重建历史热点。此次直接请求遇到证书错误，既有文件摘要能确认版本一致，无法独立核实原始传输。脚本仅在摘要相同的情况下回退到本地缓存，也可指定已核实的工作簿。
- [历史竞价导入](../../scripts/data/import_open_auction.py) 只接受已核实的 CSV，表头为 `ts_code,trade_date,vol`，例如 `600001.SH,20250102,10000`。数量为股用 `--unit shares`，手用 `--unit hands`，统一转手。拒绝冲突记录。SQLite 的 `auction_open` 按代码、日期、来源分开记录 verified 和 snapshot，原 `auction` 表只存 09:30 代理。三者不混填，历史真量不覆盖已发早盘信号。

### 准备与复核

用 Python 3.11 及以上。保留原冻结快照后再更新，网络变化或分类文件更新可能改变实验结果。行情文件、本机账号和原始批次不随文档分发。

```sh
python -m pip install -r scripts/requirements-research.txt
python -m scripts.data.prepare_history history
python -m scripts.data.prepare_history industry
# 另有可信工作簿时，以此代替上一行
python -m scripts.data.prepare_history industry --sw-file /path/to/StockClassifyUse_stock.xls
# 取得真实竞价文件后，按源单位导入
python -m scripts.data.import_open_auction /path/to/open.csv --unit shares
```

行业、指数与可买性对照见 [Astra 复核](../research/astra-20261216/README.md)。数据采集保持原范围，主板过滤在生成研究面板和选股时执行。

## 历史分钟档案

本地库 `cache/minute_history.sqlite3` 按数据源、证券代码、交易日存储未复权 OHLCV，使用上海本地交易时钟。与近期 `cache/observations.sqlite3` 的 bars 分开。近期沪深 300 指数的键为 `sh000300`，不能写成深圳股票代码。复用本地库只需要 Python 和 NumPy，无需重新下载。

```python
from src.data.minute_archive import load_minutes, archive, raw_daily

bars = load_minutes("601339", "2026-07-01", "2026-07-31")
for day, b in bars.items():
    print(day, b["times"][-1], b["close"][-1], b["volume"].sum())
with archive() as db:
    daily = raw_daily(db, "601339")
    print(db.execute("SELECT count(*),sum(rows) FROM instruments").fetchone())
```

- [沪深股票源](https://huggingface.co/datasets/neigezhu/china-a-share-1min-ohlcv)固定提交 `ba589a11534825044fe5a6b84838f50ba8d8d188`，取 160 只、25,350,540 行。另用[场内 ETF 源](https://huggingface.co/datasets/neigezhu/china-etf-1min-ohlcv)提交 `4b7e48c1e8265cc7d25baee55879dd5bbb24f74d`，510300 共 171,833 行。合计 25,522,373 行，未向 Git 或站点上传整库。范围是 2023-08-25 至 2026-08-06，截掉 8 月 7 日半日数据。每个文件只下载最后 4,100,000 字节中能完整解码的行组，个股起点不同。
- 以主板日线池代码加前缀 intraday-v1- 后做 SHA256 升序前 160，非全市场。见[样本指纹及覆盖](../research/minute-20261216/sample.json)。`instruments` 记载来源、代码、内容指纹、起止日期、行数。`minutes` 使用 zlib 压缩的小端浮点矩阵，每行 HHMM、开、高、低、收、成交股数。导入相同文件不重复写入，拒绝缩短历史。缺日、停牌或未收盘不可补零。后续若增加来源须独立标记。
- `daily_float` 存储[历史日线快照](https://github.com/noblechang/a-share-data)中 2023-05-01 起主板未复权数据，3,308 个代码、2,636,115 行，截至 2026-09-24。按 [BaoStock 字段](https://github.com/zxygithub/baostock/blob/master/docs/pythonAPI.md)读昨收参考价、成交股数、换手百分比、ST 与交易状态。流通股数估算为成交股数 ×100 / 换手百分比。换手为零或缺失不推断历史市值。近期选股取不晚于信号日且至多 90 日的股本估计，优先最近可用的腾讯股本快照、交易所主表或历史估计。近期日线成交量按手换成股，股本变更会产生偏差。该源到期后需补充最新流通股本，缺失的标的不入选。
- 核验 `PRAGMA quick_check` 通过。个股日 105,202 条，达到最少 230 根且末根 15:00 的 105,179 条。与正常交易的未复权日线匹配 105,051 条，收盘差超过半分的为 0。与前复权日线对齐时有 128 个股日缺失。分钟成交股数与前复权日线成交手数之比中位数 100。104,891 对相邻涨幅中 572 对相差超过 1 个百分点，除权等时点不能混用原价与复权价。小票实验的触板和收益单独按未复权参考价核算，除权样本不计收益。旧五日实验只作对照。

### 近期流通股本更新

执行 `python -m scripts.data.sync_observations bars` 会同时尝试采集当天的流通数量，也可单独执行 `python -m scripts.data.sync_observations float`。按[腾讯报价字段说明](https://developer.cloud.tencent.com/article/2755341)从流通市值（亿元）除以同一报价的价格推算股数，并与成交手数和换手百分比交叉核验。拒绝跨日报价、倒序时间、零成交和单位异常。保存最新有效记录到 `minute_history.sqlite3` 的 `float_snapshot`，不改动之前交易日。交易时段取得的报价只用来估算股数，选股仍按该交易日最新完整日线量价计算。股本来源日期在逐只说明里显示，晚于信号日或距信号超过 90 个自然日的记录不可用。当前历史实验仍采用原始未复权快照。

可选补充为覆盖 2026-08-07 以后的历史 1 分钟股票及沪深 300 原指数、逐日股本和交易所涨跌停价。旧数据仍可直接复用，无需付费配置。操作见[运行手册](scripts.md#冻结分钟实验)。

## 板块轮动

`scripts/data/sync_rotation.py` 调用 AKShare 的 `stock_board_concept_name_ths` 和 `stock_board_concept_index_ths`，将按代码取得的收盘序列存入 `cache/market/concept_index/`。截至 2026-12-16 有 375 份本地序列，当日 312 个指数有可比收盘。目录中存在文件不保证最新日期可用。每日覆盖至少达到窗口内单日最高覆盖的 80% 才可作为轮动截止日。尾端覆盖不够时保留旧截止日。

行业读取 `cache/sw_raw.csv`，仅在分类生效日和更新日均已到达后采用，再以前一交易日的分类计算主板等权收益。历史分类更新可能滞后。概念历史采用目前供应商可列出的指数，存在存续偏差。两个口径均用于展示，不输入历史选股。

## Tiger 历史覆盖

本轮冻结至 2026-12-18，现有沪深主板名录 3,193 只，另补仅历史面板可见的 90 个代码。3,283 个代码中 3,280 有价格，3,279 达到最短历史要求。历史已退市标的覆盖仍取决于本地快照。未复权原价、昨收与交易状态截至 2026-09-24，其余日期在同一前复权口径估算 10% 涨停，除权或特殊限价时可能误判。见[数据覆盖和样本剔除](../research/tiger-20261220/README.md)。
