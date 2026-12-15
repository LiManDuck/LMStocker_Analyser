# 从外部做法到本仓可检验的规则

以下八个项目已浅克隆到忽略目录 reference_repo。链接锁定阅读时的提交。上轮的 [QFO、Alphalens、Qlib 与游资案例](../2026-12-15.md) 保留，新增的网页线索与实现判断如下。

## 行业与短线

1. [rotation-radar 的判断链](https://github.com/quantskills/skill-rotation-radar/blob/a14e7fb69c/SKILL.md) 把短中期相对表现和参与度分开。它是研究步骤，没有提供当天可用的历史成分。本仓取其他同行的 20 日、5 日等权涨幅减基准，再看站上 MA20 的比例。不能让涨停的候选自己推高同行强度。[leading-stock-strategy](https://github.com/jessezhenyu-1973/leading-stock-strategy) 把市场、行业和右侧排列串起来，提示需要分清选股收益和指数上涨。A1 对 A2 单独问广度能否改善追强，A3 改选调整股，A4 控制个股波动。
2. [a-stock-recon 的板块与梯队函数](https://github.com/chaochaoji/a-stock-recon/blob/403e9a79fa/SKILL.md) 查的是当时供应商的板块集合。热点排名一旦用今天的成分回看，会把热点定义本身也带回历史。因此板块看板与回测分开，Astra 只把细分行业近板作为题材代理。另将昨日强股固定到今日算溢价，未延续也计入。有家数效应时以同行总数归一化。A4 仍未通过，不能据此否定真实事件题材。
3. [reversal 的信号与成交对齐](https://github.com/quantjuzi/reversal/blob/21f6539e8a/回测/高开均线回测.py#L138-L211) 先检查竞价方向、实体、M14 与可选的 M7/M14 比，再按交易日序号连接次日开盘和再下一日均价。关键是 T 日实体在收盘才成立。本仓收盘形态统一延迟，开盘弱转强独立计时。未来可直接比较均线过滤前后同一批断板样本，需统一出场口径。
4. [auction-collector 的批量质量校验](https://github.com/Kevinhuang287/a-share-auction-collector/blob/4c9ecfbd8a/src/auction_collector/core.py#L186-L235) 对 20 个参照样本逐只核对成交额，批量记录只在指定时段有效。核对的是额，本仓量比用手，不能直接混合。先分别保存报价时间、来源、成交量，再要求至少两个连续的历史交易日。收盘补录的真实竞价量允许做核验，不回写当时发布的结果。

## 可复现性与资料质量

- [XiyiRao 的截面因子](https://github.com/XiyiRao/a-share-quant-research/blob/6da783d737/factor_analysis.py#L14-L36) 按日期标准化后算秩相关，[滚动验证](https://github.com/XiyiRao/a-share-quant-research/blob/6da783d737/stats_rigor.py#L40-L69) 在训练和预测之间留隔离段。IC 对大量同分和稀疏信号的帮助有限。本站前排按榜首、前三分别统计，分档边界只用训练期信号，跨段收益截掉，20 日分块估计前三胜率区间。
- [tick-stock-panel 的分钟档案](https://github.com/shy3130/tick-stock-panel/blob/4fef00a8db/packages/tivelo-data/src/tivelo_data/repository_minute.py#L39-L101) 单独检查重复分钟冲突、非法成交量、OHLC 与价格基准。启发是分时事件先验时间覆盖再算脉冲，短期不以涨幅大替代数据完整。应继续补午休边界和拆分除权测试。
- [CNEquity 的缺口登记](https://github.com/rootSunc/CNEquity/blob/ac076271c1/src/cnequity/orchestrator/source_gaps.py) 按数据集与日期记录缺口。可部分保留通过校验的数据，同时阻止覆盖不足的快照发布。与本仓早期日线分批续传、竞价保留旧记录一致。
- [vibe-astock 的报价状态验证](https://github.com/simonlin1212/vibe-astock/blob/d934d8a207/orchestrator/src/validator.ts#L205-L255) 区分开市前、陈旧、未核实和缺失，并检查上游主动声明的数据降级。前端因此把研究截点、参考快照和今日信号分开。缺数据不能用零收益替代。

## 网页补充与数据源

- [中金行业轮动研究](https://finance.sina.com.cn/stock/stockzmt/2026-11-12/doc-iniymsin8583824.shtml) 讨论轮动速度与集中度。提出不同的检验方向，先控制行业规模，再看最强板块内追涨或回撤。本站没有复刻报告权重，下一次可以冻结近五日行业排名变动率，按快慢两组重复 A4。
- [申万行业变更文件](https://www.swsresearch.com/swindex/pdf/SwClass2021/StockClassifyUse_stock.xls) 和 [历史快照来源说明](https://github.com/noblechang/a-share-data/blob/main/DATA_SOURCE_DECISION.md) 提供两种不同信息。前者是分类变更，后者可用原始前收盘、交易状态与 ST。拿当前名录回测会漏掉已退市股票，因此另用历史池从 2017 年复核。
- [深交所关于首五日的说明](https://www.szse.cn/www/investor/knowledge/t20230509_600303.html) 提醒新股不能一律套 10% 上限。本批统一剔除可见起始五个交易日和全部 ST，其他主板股票以未复权前收推算上限，未取得逐日官方限价。真量量纲见 [Tushare 开盘竞价](https://tushare.pro/document/2?doc_id=353)。配置入口见[数据源手册](../../spec/data_sources.md)。
- [QuantsPlaybook](https://github.com/hugo2046/QuantsPlaybook)、[研报复现集合](https://github.com/drlgistics/Quantitative-analysis)、[MyTT](https://github.com/mpquant/MyTT) 可作指标复核。RSRS 的窗口和标准化完全在本站固定，不引用外部业绩。[hqdata](https://github.com/HonestQuantTech/hqdata) 和 [astock-data-toolkit](https://github.com/tiantianlaolao/astock-data-toolkit) 可作复权、公告和增量同步交叉来源，尚未替换生产行情。
