# 策略总表

按来源和用途查找。每项详情保留算法、为何修改、是否采用和逐版报告。当前限沪深主板六位 60、00 开头。指数仅作状态和对照，采集不限板别。

[正式研究台](https://tocker-front.limanduck.workers.dev/) · [实验设计](../research/astra-20261216/design.md) · [专项核验](../research/astra-20261216/README.md) · [资料索引](../ref_proj/2026-12/README.md)

## 如何读分数

训练为 2023-08-25 至 2025-06-30，验证为 2025 下半年，复查为 2026 年至 12 月 15 日，复查走势已看过。五日指入场后再过五个交易日。前排按原始分降序，同分按代码升序，先排再去除不可观察样本。收益必须严格为正才算胜。缺失用横线表示。

档 1 至 5 由每版训练分数的 20%、40%、60%、80% 分位确定，原分不同单位不能跨策略直接比较。移植、早期动量和 Astra 每日保留前十，原主策略按完整信号池分档。Wilson 区间仅作逐笔参考，另给前三 20 个交易日分块区间。少于 30 个有效日、档位空缺和跨段反转都需要谨慎。分数不是概率。

固定持有、复权近板、当前名录和重叠窗口均有局限，见[研究口径](../spec/factor_study.md)。维护时按 [AGENT.md](../../AGENT.md) 追加版本，结果生成器只写对应批次。

## 本项目主策略

| 策略 | 简述 | 当前状态 |
|---|---|---|
| [底部双涨停(虎捕)](core/tiger_capture/README.md) | 双板之间存在长期整理，突破后能否延续 | 主策略 v4 |
| [泰格二次突破](core/tiger_strategy/README.md) | 双阳放量突破洗盘区 | 主策略 v2 |
| [三态条件强度](core/conditional_strength/README.md) | 分市场状态看相对强度能否延续 | 主策略 R2a |
| [进攻型分时](core/offensive_intraday/README.md) | 重复的独立分钟拉升是否有延续 | 按需分时 v3 |
| [较顺向火车轨](core/railroad_strategy/README.md) | 高相对强度股票的有序回调 | 主策略 v3a |
| [大盘阶段分析](core/market_regime_strategy/README.md) | 多窗口对照下跌抗跌和上涨共振 | 主策略 R2b |
| [弱转强(竞价)](core/weak_to_strong/README.md) | 近期有板、昨日阴线、今天高开 | 主策略 R2a |
| [底部爆量首板(埋伏)](core/bottom_volume_board/README.md) | 底部首板后量能和支撑是否延续 | 主策略 v3a |

## [Astra 研究](../../../research/astra-20261216/README.md)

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
| [海龟突破(Sequoia-X)](sequoia-x/ref_turtle_trade/README.md) | 收盘突破前20日最高 + 成交额>1亿 + 实体阳线且真 | 仅研究 |
| [均线放量(Sequoia-X)](sequoia-x/ref_ma_volume/README.md) | MA5 上穿 MA20 | 仅研究 |
| [高旗形整理(Sequoia-X)](sequoia-x/ref_high_tight_flag/README.md) | 40日区间涨幅>60% + 近10日振幅<15% + 高 | 仅研究 |
| [涨停洗盘(Sequoia-X)](sequoia-x/ref_limit_up_shakeout/README.md) | 昨日涨停 + 今日收阴 + 放量>昨日2倍 + 今日最低 | 仅研究 |
| [上升趋势跌停(Sequoia-X)](sequoia-x/ref_uptrend_limit_down/README.md) | 昨日MA20>MA60 + 今日close<=昨收*0. | 仅研究 |
| [RPS突破(Sequoia-X)](sequoia-x/ref_rps_breakout/README.md) | RPS120>=90 | 仅研究 |

## [KHunter](https://github.com/ling-0729/KHunter)

| 策略 | 简述 | 当前状态 |
|---|---|---|
| [启明星(KHunter)](khunter/ref_morning_star/README.md) | 三日形态：长阴 + 小实体 + 长阳 | 仅研究 |
| [多方炮(KHunter)](khunter/ref_multi_party_cannon/README.md) | 两阳夹一阴：第一阳涨幅>3%，第二阴实体≤第一阳50%且 | 仅研究 |
| [次新腰斩(KHunter)](khunter/ref_new_stock_drawdown/README.md) | 上市以来K线≤120根 + 自上市最高价回撤≥50% + | 仅研究 |
| [2560战法(KHunter)](khunter/ref_2560/README.md) | 收盘上穿MA25 + 5日均量线上穿60日均量线 + 收 | 仅研究 |
| [多金叉共振(KHunter)](khunter/ref_multi_golden_cross/README.md) | MA5上穿MA20 + KDJ金叉 + MACD金叉，三 | 仅研究 |
| [阻力位突破(KHunter)](khunter/ref_resistance_breakout/README.md) | 前70日平台窄幅(振幅≤25%)，平台最高点距今≥10日 | 仅研究 |
| [金三角(KHunter)](khunter/ref_golden_triangle/README.md) | C点MA10上穿MA20；A点MA5上穿MA10、B点M | 仅研究 |
| [涨停回马枪(KHunter)](khunter/ref_limit_up_pullback/README.md) | 近6日有放量涨停(量≥前5日均量2.2倍)，之后回调1~ | 仅研究 |
| [主升低吸(KHunter)](khunter/ref_main_uptrend_dip_buy/README.md) | 一拉(近60日 swing high 涨幅30~100% | 仅研究 |
| [超跌反弹(KHunter)](khunter/ref_oversold_rebound/README.md) | 排除次新(>120根) + 现价较120日高点腰斩(≥5 | 仅研究 |
| [低位企稳(KHunter)](khunter/ref_low_stabilize/README.md) | 近20日动量倒数前200 + 当日阳线且量较昨日+20% | 仅研究 |
| [仙人指路(KHunter)](khunter/ref_immortal_guidance/README.md) | 近20日趋势向上(R²≥0.5) + 前1~3日出现长上 | 仅研究 |
| [龙头(KHunter·近似)](khunter/ref_leader/README.md) | 严格第2板(近似) + 昨量<今量≤昨量2倍 + 非一字 | 仅研究 |

## 本项目早期动量指标

| 策略 | 简述 | 当前状态 |
|---|---|---|
| [12-1月动量](legacy/momentum_12_1/README.md) | 过去12个月(剔除最近1月)平均价动量，相对沪深300基 | 仅研究 |
| [12-1周动量](legacy/momentum_12_1_weekly/README.md) | 过去12周(剔除最近1周)平均价动量，相对沪深300基线 | 仅研究 |
| [52周新高](legacy/fifty_two_week_high/README.md) | 当前价相对过去52周最高价的距离(越接近高点越强)，Ge | 仅研究 |
| [MA60 双模式](legacy/ma60/README.md) | 指数状态驱动的旧分析 | 历史归档 |
| [定增事件](legacy/placement/README.md) | 发行日期观察 | 手动查询 |
