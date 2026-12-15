# 数据来源与配置

所有选股、排序、调参和跟踪都取指定股票池与沪深主板的交集。采集侧保留其他市场数据。研究基准为沪深 300。以下数量取自截至 2026-12-15 的本地快照，后续请求可能返回不同日期和复权值。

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
- [历史竞价导入](../../import_open_auction.py) 只接受已核实的 CSV，表头为 `ts_code,trade_date,vol`，例如 `600001.SH,20250102,10000`。数量为股用 `--unit shares`，手用 `--unit hands`，统一转手。拒绝冲突记录。SQLite 的 `auction_open` 按代码、日期、来源分开记录 verified 和 snapshot，原 `auction` 表只存 09:30 代理。三者不混填，历史真量不覆盖已发早盘信号。

### 准备与复核

用 Python 3.11 及以上。保留原冻结快照后再更新，网络变化或分类文件更新可能改变实验结果。行情文件、本机账号和原始批次不随文档分发。

```sh
python -m pip install -r scripts/requirements-research.txt
python scripts/prepare_history.py history
python scripts/prepare_history.py industry
# 另有可信工作簿时，以此代替上一行
python scripts/prepare_history.py industry --sw-file /path/to/StockClassifyUse_stock.xls
# 取得真实竞价文件后，按源单位导入
python import_open_auction.py /path/to/open.csv --unit shares
```

行业、指数与可买性对照见 [Astra 复核](../research/astra-20261216/README.md)。数据采集保持原范围，主板过滤在生成研究面板和选股时执行。
