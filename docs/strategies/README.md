# 策略总表

[策略开发规范](../spec/strategy_versions.md) · [各策略版本参数档案](parameters.json) · [Tiger 单因子实验](../research/tiger-v3-20261221/sweeps.md)

按来源和用途查找。每项详情保留算法、为何修改、是否采用和逐版报告。当前限沪深主板六位 60、00 开头。指数仅作状态和对照，采集不限板别。

[正式研究台](https://tocker-front.limanduck.workers.dev/) · [主策略再优化](../research/rank-p5-20261216/README.md) · [实验设计](../research/astra-20261216/design.md) · [专项核验](../research/astra-20261216/README.md) · [资料索引](../ref_proj/2026-12/README.md)

[分时实验与次日入场](../research/minute-20261216/README.md)单独列出近期指数与长历史代理行情。[12 月 21 日实验](../research/strategy-grid-20261221/README.md)中竞价按信号当天开盘、其他策略按下一交易日开盘，次日才可卖。历史批次阅读时以原报告口径为准。

## 如何读分数

训练为 2023-08-25 至 2025-06-30，验证为 2025 下半年，复查为 2026 年至所在批次截止日，复查走势已看过。五日指入场后再过五个交易日。前排按原始分降序，同分按代码升序，先排再去除不可观察样本。收益必须严格为正才算胜。缺失用横线表示。

放量急拉只作预设绝对区间观察。其余策略档 1 至 5 由每版训练分数的 20%、40%、60%、80% 分位确定，原分不同单位不能跨策略直接比较。移植、早期动量和 Astra 每日保留前十，原主策略按完整信号池分档。Wilson 区间仅作逐笔参考，另给前三 20 个交易日分块区间。少于 30 个有效日、档位空缺和跨段反转都需要谨慎。分数不是概率。

逐版报告的「前排按评分分档」分别统计每个分数段内的原榜首和原前三。先看有效日数、分块区间与下十分位，再比较各期胜率和净收益中位数。入档后不重新排名，同分造成的空档保留。

固定持有、复权近板、当前名录和重叠窗口均有局限，见[研究口径](../spec/factor_study.md)。维护时按 [AGENT.md](../../AGENT.md) 追加版本，结果生成器只写对应批次。

## 本项目主策略

| 策略 | 简述 | 当前状态 |
|---|---|---|
| [Tiger 策略](../research/tiger-v3-20261221/README.md) | [底部双涨停](core/tiger_capture/README.md) 与 [底部震荡向上](core/tiger_strategy/README.md)，同日同股去重，统计买入后 60 个交易日最高价倍数六档 | 主策略 J3 / E2 |
| [三态条件强度](core/conditional_strength/README.md) | 三态达标后过滤长期窄箱、低振幅和过度波动 | 主策略 V1，研究对照 R2a |
| [进攻型分时](core/offensive_intraday/README.md) | 三分钟量价和回吐确认，筛近 5 / 10 日收盘涨停 | W1 当天与 W3 三日 |
| [放量急拉](core/volume_rally/README.md) | 急拉同步放量，黄线上移，收盘前持续站上均价 | 分时 V1，[20 日复核](core/volume_rally/report.md) |
| [底部放量异动](core/bottom_surge/README.md) | 低位日量达到前 30 日天量 2.5 倍，一分钟陡升 | 分时 M1 |
| [止跌后进攻](core/index_rebound/README.md) | 指数急跌时抗跌，确认企稳后才拉升 | 分时 B2 |
| [量化火车轨](core/railroad_strategy/README.md) | 高相对强度股票的有序回调 | 主策略 v3a |
| [大盘阶段分析](core/market_regime_strategy/README.md) | 多窗口对照下跌抗跌和上涨共振 | 主策略 R2b |
| [弱转强(竞价)](core/weak_to_strong/README.md) | 近期有板、昨日阴线、今天高开 | 主策略 R2a |
| [底部爆量首板(埋伏)](core/bottom_volume_board/README.md) | 底部首板后量能和支撑是否延续 | 主策略 v3a |

## [Astra 研究](../research/astra-20261216/README.md)

| 策略 | 简述 | 当前状态 |
|---|---|---|
| [行业轮动](astra/astra_rotation/README.md) | 检验行业领先是否足以追强 | 仅研究 |
| [日线回撤](astra/astra_daily/README.md) | 观察急跌后的修复 | 仅研究 |
| [题材扩散代理](astra/astra_theme/README.md) | 细分行业近板共振后的扩散 | 仅研究 |
| [指数与宽度](astra/astra_index/README.md) | 大盘有利时回看主板调整股 | 仅研究 |
| [分歧修复](astra/astra_repair/README.md) | 行业相对强，个股暂时落后且缩量收阳 | 仅研究 |

## [Sequoia-X](https://github.com/sngyai/Sequoia-X)

| 策略 | 简述 | 当前状态 |
|---|---|---|
| [海龟突破(Sequoia-X)](sequoia-x/ref_turtle_trade/README.md) | 放量阳线突破前 20 日高点 | 仅研究 |
| [均线放量(Sequoia-X)](sequoia-x/ref_ma_volume/README.md) | 放量配合 MA5 上穿 MA20 | 仅研究 |
| [高旗形整理(Sequoia-X)](sequoia-x/ref_high_tight_flag/README.md) | 急涨后高位窄幅缩量 | 仅研究 |
| [涨停洗盘(Sequoia-X)](sequoia-x/ref_limit_up_shakeout/README.md) | 涨停后大幅放量收阴，昨收支撑未破 | 仅研究 |
| [上升趋势跌停(Sequoia-X)](sequoia-x/ref_uptrend_limit_down/README.md) | 均线多头中的放量急跌 | 仅研究 |
| [RPS突破(Sequoia-X)](sequoia-x/ref_rps_breakout/README.md) | 主板 120 日相对强度靠前且接近高点 | 仅研究 |

## [KHunter](https://github.com/ling-0729/KHunter)

| 策略 | 简述 | 当前状态 |
|---|---|---|
| [启明星(KHunter)](khunter/ref_morning_star/README.md) | 长阴后小实体，第三日放量收复 | 仅研究 |
| [多方炮(KHunter)](khunter/ref_multi_party_cannon/README.md) | 两阳夹缩量阴线，第三日放量转强 | 仅研究 |
| [次新腰斩(KHunter)](khunter/ref_new_stock_drawdown/README.md) | 上市 20–120 根日线内从高位回撤过半 | 仅研究 |
| [2560战法(KHunter)](khunter/ref_2560/README.md) | 价格和均量同时上穿较长均线 | 仅研究 |
| [多金叉共振(KHunter)](khunter/ref_multi_golden_cross/README.md) | 均线、KDJ 和 MACD 近期同时上穿 | 仅研究 |
| [阻力位突破(KHunter)](khunter/ref_resistance_breakout/README.md) | 放量突破反复受阻的价格区间 | 仅研究 |
| [金三角(KHunter)](khunter/ref_golden_triangle/README.md) | 短中期均线先后交叉形成三角 | 仅研究 |
| [涨停回马枪(KHunter)](khunter/ref_limit_up_pullback/README.md) | 涨停后缩量回调再放量收复 | 仅研究 |
| [主升低吸(KHunter)](khunter/ref_main_uptrend_dip_buy/README.md) | 主升后回落不破起涨低点，再度放量 | 仅研究 |
| [超跌反弹(KHunter)](khunter/ref_oversold_rebound/README.md) | 深度回撤后的放量阳线反弹 | 仅研究 |
| [低位企稳(KHunter)](khunter/ref_low_stabilize/README.md) | 动量末位出现底部形态与量能改善 | 仅研究 |
| [仙人指路(KHunter)](khunter/ref_immortal_guidance/README.md) | 趋势中长上影后再度确认 | 仅研究 |
| [龙头(KHunter·近似)](khunter/ref_leader/README.md) | 近似二连板，排除一字板和异常放量 | 仅研究 |

## 本项目早期动量指标

| 策略 | 简述 | 当前状态 |
|---|---|---|
| [12-1月动量](legacy/momentum_12_1/README.md) | 跳过近月的平滑月度相对动量 | 仅研究 |
| [12-1周动量](legacy/momentum_12_1_weekly/README.md) | 跳过近周的平滑周度相对动量 | 仅研究 |
| [52周新高](legacy/fifty_two_week_high/README.md) | 距窗口最高收盘价不到 2% | 仅研究 |
| [MA60 双模式](legacy/ma60/README.md) | 指数状态驱动的旧分析 | 历史归档 |
| [定增事件](legacy/placement/README.md) | 发行日期观察 | 手动查询 |
