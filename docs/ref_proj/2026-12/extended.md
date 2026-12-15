# 主题外补检

主题外 120 条去重结果，保留噪声便于复核。下面是阅读分流，重点结论见[精读](readings.md)。按 README 关键词自动提取线索，词频不代表实现能力。

## 取舍与可复核的问题

以下按项目说明抽取待验证思路，仅对[重点项目](readings.md)做实现级判断。外部结果不并入本仓样本。先用现有研究回答可回答的部分，把缺数据的部分列为独立实验。

| 方向 | 来源与可用线索 | 在本仓怎么检验 |
|---|---|---|
| 首板候选与触发 | [limit-up-sniper](https://github.com/guoyaohua/limit-up-sniper) 分开候选股性和实时确认，[QuantLimit](https://github.com/123quant/QMT-QuantLimit) 还讨论情绪资料，[daban](https://github.com/freevolunteer/daban) 需自行定义候选 | [题材 A1–A4](../../strategies/astra/astra_theme/README.md)只回答日终共振。以后按当时已知的封板次数、首封时间比较同日榜首，缺失时保留原信号，不能把收盘封住当作盘中可买 |
| 短线叙事与复盘 | [gator-method](https://github.com/201901060324/gator-method) 从复盘材料整理经验，[market-daily-review](https://github.com/quantskills/skill-market-daily-review) 分列宽度与热点 | 复盘文字需保存首次发表时间。先冻结昨板名单，次日按开盘溢价、收盘溢价分解。若只有当日复盘文字，最早从下一日观察，避免倒推题材 |
| 右侧形态 | [碗口反弹](https://github.com/Dzy-HW-XD/a-share-quant-selector)、[CZSC](https://github.com/zengbin93/czsc) 的多周期形态 | 与[火车轨 P2](../../strategies/core/railroad_strategy/README.md)比较低点抬升。拐点用三根线确认时，把第三根收盘日记为识别日，对照不加确认的同日原始排名 |
| 因子与分数 | [yueshu0317](https://github.com/yueshu0317/a-share-quant-research) 分解趋势、动量、风险与流动性，[zer0factor](https://github.com/zer0quant/zer0factor) 分离预处理与评价，[alphasift](https://github.com/ZhuLinsen/alphasift) 逐期追踪 | [P1–P5](../../research/rank-p5-20261216/README.md)已测试波动限制、混合打分和下行风险。后续冻结 P2，按原榜首及前三分别留存各档样本，保留未到期和缺报价数 |
| 指标校验 | [MyTT](https://github.com/mpquant/MyTT)、[QuantsPlaybook](https://github.com/hugo2046/QuantsPlaybook)、[Dao Quant](https://github.com/laozdao/dao-quant-research) | 优先核对均量是否含当日、回归窗口有无未来信息、停牌处理和标准化预热。[指数对照](../../research/astra-20261216/index_common.json)已统一预热。复现时先比逐日信号再比收益 |
| 行情一致性 | [hqdata](https://github.com/HonestQuantTech/hqdata)、[adata](https://github.com/1nchaos/adata)、[AKShare](https://github.com/akfamily/akshare)、[zer0share](https://github.com/zer0quant/zer0share) | 复权和成交量只在逐日交集校对。优先从双虎状态差异名单抽取原价和因子。接口切换不改旧缓存，记录原始来源与单位 |
| 事件与高频 | [a-stock-data](https://github.com/simonlin1212/a-stock-data)、[stock-scanner](https://github.com/DR-lin-eng/stock-scanner)、[a_stock_level2_data](https://github.com/zzhahn/a_stock_level2_data) | 补公告时间与盘口资料前先确认历史可见性、授权、成本和限频。逐笔成交、竞价成交、首分钟成交量分开。不能按标题相似合并。见[可选数据](../../spec/data_sources.md) |
| 回测工具边界 | [CTBZStock](https://github.com/thisiszhou/CTBZStock)、[RQAlpha](https://github.com/ricequant/rqalpha)、[QuantStats](https://github.com/ranaroussi/quantstats) | 取离线数据版本、交易日历和回撤检查思路。本站统计重叠的单股信号，直接当作组合净值使用会重复计算同日收益，不接入执行模块 |

## 行情、事件与源校验

| 仓库 | 阅读线索 |
|---|---|
| [1nchaos/adata](https://github.com/1nchaos/adata) | 板块、行业、数据源、ETF、交易日、行情 |
| [CTradeExchange/free-quote](https://github.com/CTradeExchange/free-quote) | 回测、分钟、数据源、行情 |
| [Hithink-Tech-Org/Financial-API](https://github.com/Hithink-Tech-Org/Financial-API) | 竞价、板块、回撤、复权、公告、分钟、研报、交易日、行情 |
| [HonestQuantTech/hqdata](https://github.com/HonestQuantTech/hqdata) | 板块、因子、复权、数据源、交易日、行情 |
| [Kevinhuang287/a-share-auction-collector](https://github.com/Kevinhuang287/a-share-auction-collector) | 竞价、行业、分钟、交易日 |
| [Niceck/hhxg-top-hhxg-python](https://github.com/Niceck/hhxg-top-hhxg-python) | 涨停、行业、交易日、行情 |
| [StellarDust-AI/miniqmt-tushare-xtquant-Ashare](https://github.com/StellarDust-AI/miniqmt-tushare-xtquant-Ashare) | 行业、量价、因子、回测、复权、分钟、研报、交互、行情 |
| [VeKiner/akshare-stock-data-fetcher](https://github.com/VeKiner/akshare-stock-data-fetcher) | 分钟、数据源、交易日、行情 |
| [Yanyan-0523/QuantDataHub](https://github.com/Yanyan-0523/QuantDataHub) | 行业、因子、复权、公告、数据源、ETF、交易日、行情 |
| [adambbhe/TDX-finance-mcp-plugin-v3](https://github.com/adambbhe/TDX-finance-mcp-plugin-v3) | 涨停、板块、行业、量价、复权、分钟、行情、LLM |
| [akfamily/akshare](https://github.com/akfamily/akshare) | 回测、复权、数据源、行情 |
| [bzcsk2/daily_stock_data](https://github.com/bzcsk2/daily_stock_data) | 板块、复权、分钟、数据源、行情 |
| [chengzuopeng/stock-sdk](https://github.com/chengzuopeng/stock-sdk) | 涨停、板块、行业、回测、复权、公告、分钟、数据源、ETF、交易日、行情 |
| [dustinliang666-blip/lava-mcp](https://github.com/dustinliang666-blip/lava-mcp) | LLM |
| [electkismet/AxData](https://github.com/electkismet/AxData) | 因子、数据源、行情 |
| [electkismet/eltdx](https://github.com/electkismet/eltdx) | 竞价、涨停、板块、行业、复权、公告、分钟、数据源、研报、ETF、交易日、 |
| [hello245m/free-stockdb](https://github.com/hello245m/free-stockdb) | 板块、行业、量价、因子、回测、复权、分钟、数据源、风控、ETF、行情 |
| [hzy1522/tickflow-stock-panel](https://github.com/hzy1522/tickflow-stock-panel) | 涨停、板块、行业、动量、回撤、因子、回测、复权、分钟、数据源、交互、行情 |
| [kevinke1203/a-share-mcp](https://github.com/kevinke1203/a-share-mcp) | 涨停、板块、行业、分钟、交易日、行情 |
| [mpquant/Ashare](https://github.com/mpquant/Ashare) | 分钟、行情 |
| [noblechang/a-share-data](https://github.com/noblechang/a-share-data) | 行业、因子、复权、数据源、ETF、交易日、行情 |
| [openbot-coder/pytdxdata](https://github.com/openbot-coder/pytdxdata) | 板块、行业、复权、分钟、交易日、行情 |
| [simonlin1212/a-stock-data](https://github.com/simonlin1212/a-stock-data) | 竞价、涨停、板块、行业、量价、因子、回测、复权、公告、分钟、数据源、研报 |
| [simonlin1212/investment-news](https://github.com/simonlin1212/investment-news) | 板块、行业、行情、LLM |
| [tiantianlaolao/astock-data-toolkit](https://github.com/tiantianlaolao/astock-data-toolkit) | 竞价、回测、复权、公告、分钟、数据源、交易日、行情 |
| [xbfighting/tdx2db](https://github.com/xbfighting/tdx2db) | 板块、行业、因子、回测、复权、分钟、ETF、行情、LLM |
| [zer0quant/zer0share](https://github.com/zer0quant/zer0share) | 行业、因子、回测、复权、分钟、数据源、ETF、交易日、行情 |
| [zzhahn/a_stock_level2_data](https://github.com/zzhahn/a_stock_level2_data) | 竞价、涨停、板块、因子、回测、公告、分钟、数据源、研报、交易日、行情 |

## 选股、榜首、涨停与板块

| 仓库 | 阅读线索 |
|---|---|
| [123quant/QMT-QuantLimit](https://github.com/123quant/QMT-QuantLimit) | 涨停 |
| [201901060324/gator-method](https://github.com/201901060324/gator-method) | 回测、行情 |
| [DR-EUPHORIA/quant](https://github.com/DR-EUPHORIA/quant) | 行业、回撤、因子、回测、复权、数据源、风控、行情 |
| [DR-lin-eng/stock-scanner](https://github.com/DR-lin-eng/stock-scanner) | 行业、量价、公告、研报 |
| [Dzy-HW-XD/a-share-quant-selector](https://github.com/Dzy-HW-XD/a-share-quant-selector) | 回撤、分钟 |
| [LilianaMajamay/AlphaGPT_Tushare](https://github.com/LilianaMajamay/AlphaGPT_Tushare) | 回撤、因子、回测、数据源 |
| [MobiusQuant/Gendangzou-skill](https://github.com/MobiusQuant/Gendangzou-skill) | 板块、公告、分钟、ETF、交易日 |
| [Shadowell/Alpha](https://github.com/Shadowell/Alpha) | 竞价、涨停、板块、回撤、因子、回测、复权、公告、分钟、数据源、打分、风控 |
| [XiyiRao/a-share-quant-research](https://github.com/XiyiRao/a-share-quant-research) | 涨停、行业、动量、量价、回撤、因子、回测、复权、数据源、打分、风控、ET |
| [Yuri-Mizuki/YuriQuant](https://github.com/Yuri-Mizuki/YuriQuant) | 行业、回撤、因子、回测、公告、分钟、数据源、风控、ETF、行情、LLM |
| [ZhuLinsen/alphasift](https://github.com/ZhuLinsen/alphasift) | 涨停、板块、行业、动量、回撤、因子、回测、公告、分钟、数据源、打分、研报 |
| [balabala-sean/stock-analysis](https://github.com/balabala-sean/stock-analysis) | 因子、分钟、数据源 |
| [chanlunym666/chanlun-engine](https://github.com/chanlunym666/chanlun-engine) | 回测、分钟 |
| [freevolunteer/daban](https://github.com/freevolunteer/daban) | 行情 |
| [guoyaohua/limit-up-sniper](https://github.com/guoyaohua/limit-up-sniper) | 竞价、涨停、板块、行业、回撤、因子、回测、分钟、风控、交易日、行情、LL |
| [hezhenke/AshareQuant](https://github.com/hezhenke/AshareQuant) | 补充索引，未提炼策略 |
| [hugo2046/QuantsPlaybook](https://github.com/hugo2046/QuantsPlaybook) | 行业、动量、量价、回撤、因子、回测、数据源、研报、ETF、交互、行情 |
| [laozdao/dao-quant-research](https://github.com/laozdao/dao-quant-research) | 涨停、板块、行业、动量、量价、回撤、因子、回测、公告、分钟、数据源、风控 |
| [ling-0729/KHunter](https://github.com/ling-0729/KHunter) | 涨停、板块、行业、动量、回撤、回测、公告、数据源、风控、交易日、行情 |
| [mpquant/MyTT](https://github.com/mpquant/MyTT) | 涨停、动量、行情 |
| [noahnan-max/chanlun-trading-system](https://github.com/noahnan-max/chanlun-trading-system) | 板块、回测、风控、ETF、交互、行情 |
| [online0001/short-term-stock-picker](https://github.com/online0001/short-term-stock-picker) | 涨停、板块、行业、量价、回测、数据源、交易日、行情 |
| [quantjuzi/reversal](https://github.com/quantjuzi/reversal) | 竞价、涨停、板块、量价、回撤、因子、回测、复权、分钟、数据源、行情 |
| [quantskills/skill-market-daily-review](https://github.com/quantskills/skill-market-daily-review) | 行业、交易日 |
| [quantskills/skill-rotation-radar](https://github.com/quantskills/skill-rotation-radar) | 板块、行业、因子、ETF、交易日、行情 |
| [sngyai/Sequoia-X](https://github.com/sngyai/Sequoia-X) | 涨停、因子、复权、公告、数据源、交易日、行情 |
| [thisiszhou/CTBZStock](https://github.com/thisiszhou/CTBZStock) | 回撤、回测、交易日、行情 |
| [wbh604/UZI-Skill](https://github.com/wbh604/UZI-Skill) | 涨停、板块、行业、动量、因子、回测、公告、分钟、数据源、打分、研报、ET |
| [yueshu0317/a-share-quant-research](https://github.com/yueshu0317/a-share-quant-research) | 涨停、板块、行业、动量、回撤、因子、回测、数据源、打分、风控、行情、LL |
| [zengbin93/czsc](https://github.com/zengbin93/czsc) | 回撤、回测、分钟、数据源、交互、行情 |
| [zer0quant/zer0factor](https://github.com/zer0quant/zer0factor) | 涨停、行业、因子、研报、交易日、行情 |

## 评价、研究与回放

| 仓库 | 阅读线索 |
|---|---|
| [AllenPan-Git/SimpleQuant](https://github.com/AllenPan-Git/SimpleQuant) | 涨停、行业、动量、回撤、因子、回测、复权、公告、分钟、数据源、打分、ET |
| [Bruce848647703/Atlas-MultiAsset-Advisor](https://github.com/Bruce848647703/Atlas-MultiAsset-Advisor) | ETF、LLM |
| [DRiaton/china-multi-asset-quant](https://github.com/DRiaton/china-multi-asset-quant) | 行业、动量、量价、回撤、因子、回测、复权、分钟、研报、风控、ETF、交易 |
| [FeiCoder/BreadFree-Simu](https://github.com/FeiCoder/BreadFree-Simu) | ETF、LLM |
| [HiRenyi/EasyQuant](https://github.com/HiRenyi/EasyQuant) | 回撤、因子、回测、分钟、ETF、LLM |
| [Leaderxin/quant-desktop](https://github.com/Leaderxin/quant-desktop) | 涨停、板块、行业、分钟、数据源、ETF、行情 |
| [QUANTAXIS/QUANTAXIS](https://github.com/QUANTAXIS/QUANTAXIS) | 因子、回测、分钟、风控、交易日、行情 |
| [baiziyu2002git/ZiyuQuant](https://github.com/baiziyu2002git/ZiyuQuant) | 涨停、板块、行业、回撤、因子、回测、复权、研报、交易日、交互、行情 |
| [bloom8262/backquant](https://github.com/bloom8262/backquant) | 回测、ETF、行情 |
| [eryk/squant](https://github.com/eryk/squant) | 板块、行业、回测、分钟 |
| [khscience/OSkhQuant](https://github.com/khscience/OSkhQuant) | 回撤、回测、复权、公告、分钟、数据源、ETF、行情 |
| [kitaki-Ciallo/nt_project](https://github.com/kitaki-Ciallo/nt_project) | 板块、交互、行情 |
| [microsoft/qlib](https://github.com/microsoft/qlib) | LLM |
| [quantopian/alphalens](https://github.com/quantopian/alphalens) | 补充索引，未提炼策略 |
| [ranaroussi/quantstats](https://github.com/ranaroussi/quantstats) | 补充索引，未提炼策略 |
| [ricequant/rqalpha](https://github.com/ricequant/rqalpha) | 竞价、板块、行业、因子、回测、分钟、风控、交易日、行情 |
| [sqyangx/quantlab](https://github.com/sqyangx/quantlab) | LLM |
| [vnpy/vnpy](https://github.com/vnpy/vnpy) | 板块、因子、回测、风控、ETF、行情 |
| [yupoet/aurumq-rl](https://github.com/yupoet/aurumq-rl) | 竞价、涨停、行业、量价、因子、回测、复权、数据源、打分、风控、ETF、交 |
| [zhanghan1990/zipline-chinese](https://github.com/zhanghan1990/zipline-chinese) | 回测、数据源、交易日 |

## 看板、工具及其他

| 仓库 | 阅读线索 |
|---|---|
| [AIPMAndy/ai-invest-agent](https://github.com/AIPMAndy/ai-invest-agent) | LLM |
| [CcKash/WenJing](https://github.com/CcKash/WenJing) | 回测、交互、行情 |
| [Serennity007/awesome-stock-quant-skills](https://github.com/Serennity007/awesome-stock-quant-skills) | 补充索引，未提炼策略 |
| [TNT-Likely/PanWatch](https://github.com/TNT-Likely/PanWatch) | ETF、LLM |
| [Yuis1/LLM4Stock](https://github.com/Yuis1/LLM4Stock) | 因子、回测、公告、数据源、行情、LLM |
| [cirosantilli/china-dictatorship](https://github.com/cirosantilli/china-dictatorship) | 未取到 README，非相关命中 |
| [cirosantilli/china-dictatroship-7](https://github.com/cirosantilli/china-dictatroship-7) | 未取到 README，非相关命中 |
| [cyecho-io/A-Daily-TradingAgents](https://github.com/cyecho-io/A-Daily-TradingAgents) | 数据源、交互、行情 |
| [fqgate/FQGate-agent](https://github.com/fqgate/FQGate-agent) | 公告、行情 |
| [freenowill/stock-fish](https://github.com/freenowill/stock-fish) | 板块、行业、动量、量价、回撤、因子、回测、分钟、数据源、风控、交互、行情 |
| [freevolunteer/bondTrader](https://github.com/freevolunteer/bondTrader) | 行情 |
| [gege-circle/.github](https://github.com/gege-circle/.github) | 补充索引，未提炼策略 |
| [hancao97/hanai-investment-dsh](https://github.com/hancao97/hanai-investment-dsh) | 板块、行业、动量、量价、回撤、回测、复权、公告、数据源、研报、交易日、交 |
| [hyqibot/A-share-Ai](https://github.com/hyqibot/A-share-Ai) | 交易日、行情 |
| [imdodd/AIStock4A](https://github.com/imdodd/AIStock4A) | 涨停、板块、行业、公告、分钟、交易日、行情、LLM |
| [jadepeng/pytrader](https://github.com/jadepeng/pytrader) | 回测、分钟、风控、行情 |
| [jangviktor-web/finance_chart](https://github.com/jangviktor-web/finance_chart) | 竞价、涨停、板块、回撤、回测、公告、分钟、数据源、研报、ETF、行情 |
| [jeokeo011222/quantbot](https://github.com/jeokeo011222/quantbot) | 涨停、动量、量价、回撤、因子、回测、复权、数据源、风控、交易日、行情、L |
| [jundizhou/easy-stock](https://github.com/jundizhou/easy-stock) | 涨停、板块、行业、量价、公告、数据源、研报、交易日、行情 |
| [lululu811/zettaranc-knowledge](https://github.com/lululu811/zettaranc-knowledge) | 量价、研报、风控、LLM |
| [lululu811/zettaranc-skill](https://github.com/lululu811/zettaranc-skill) | 回撤、回测、数据源、交易日、行情、LLM |
| [lzwme/finance-quant-skills](https://github.com/lzwme/finance-quant-skills) | 板块、因子、回测、研报、风控、行情 |
| [mRFWq7LwNPZjaVv5v6eo/cihna-dictattorshrip-8](https://github.com/mRFWq7LwNPZjaVv5v6eo/cihna-dictattorshrip-8) | 未取到 README，非相关命中 |
| [mooyang-code/moox](https://github.com/mooyang-code/moox) | 行业、回撤、因子、回测、复权、公告、分钟、打分、交易日、交互、行情 |
| [oficcejo/aiagents-stock](https://github.com/oficcejo/aiagents-stock) | 板块、行业、分钟、数据源、打分、交易日、交互、行情、LLM |
| [openctp/openctp](https://github.com/openctp/openctp) | 行业、回测、交易日、行情 |
| [panbinibn/OpenPacketFix_](https://github.com/panbinibn/OpenPacketFix_) | 未取到 README，非相关命中 |
| [pseudo-longinus/quant-buddy-skills](https://github.com/pseudo-longinus/quant-buddy-skills) | 板块、行业、动量、因子、回测、复权、分钟、数据源、打分、研报、风控、ET |
| [pxvr-official/1](https://github.com/pxvr-official/1) | 补充索引，未提炼策略 |
| [qusong0627/QuantMind](https://github.com/qusong0627/QuantMind) | 板块、行业、动量、回撤、因子、回测、复权、打分、研报、风控、交互、行情、 |
| [shouldnotappearcalm/a-share-skill](https://github.com/shouldnotappearcalm/a-share-skill) | 行业 |
| [siderdata/tss_ai_stock](https://github.com/siderdata/tss_ai_stock) | 板块、行业、量价、回撤、分钟、ETF、交易日、行情 |
| [simonlin1212/TradingAgents-astock](https://github.com/simonlin1212/TradingAgents-astock) | 板块、行业、量价、回测、公告、分钟、数据源、研报、风控、交易日、交互、行 |
| [stlin256/AShare-AI-Stock-Picker](https://github.com/stlin256/AShare-AI-Stock-Picker) | 涨停 |
| [theBigGavin/marketingdashboard](https://github.com/theBigGavin/marketingdashboard) | LLM |
| [wei1104/bigApush](https://github.com/wei1104/bigApush) | 涨停、板块、行业、交易日、行情 |
| [wonglaitung/fortune](https://github.com/wonglaitung/fortune) | 板块、行业、因子、回测、复权、公告、数据源、打分、风控、交易日、行情、L |
| [xxjwxc/shares](https://github.com/xxjwxc/shares) | 研报 |
| [yuanwang589-dev/deepseek-harness-quant](https://github.com/yuanwang589-dev/deepseek-harness-quant) | 竞价、行业、动量、因子、回测、分钟、数据源、风控、ETF、行情 |
| [zhentaoo/futu-quant](https://github.com/zhentaoo/futu-quant) | ETF、交易日、行情 |
| [zpc1314521/PCL2](https://github.com/zpc1314521/PCL2) | 未取到 README，非相关命中 |
