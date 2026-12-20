# 主板看盘与跟踪

## 收盘看盘

- [短线看盘](https://tocker-front.limanduck.workers.dev/#/sentiment) 使用基准交易日历。按 10% 普通涨停价四舍五入至分，要求收盘与最高均等于涨停价，跳过上市初始五根。能用原价时检查 ST 与有效交易状态，缺原价时以复权价估算，可能漏计除权、特殊涨幅限制及复权舍入边界。日线池是当前主板名录，停牌缺日中断连板。
- [月度曲线](https://tocker-front.limanduck.workers.dev/#/sentiment/months) 从 2026 年开始，以年为单位显示当年可用月份。默认按全年出现次数展示五个概念，可增删曲线，切换去重股数或活跃日数。月表和日表都可点板块查看个股。股票属于多个概念，不能把各组相加当成市场股数。
- 概念取东财快照，排除常见地域、指数及风格标签，仍可能混有细分行业。强度 = 100 × 命中去重股票数 ÷（该组主板成员数 + 10），小组收缩常数 10。按股数、频次、强度或历史妖股数排序。12 月 18 日收盘版本使用最晚 12 月 16 日的成分快照。更早成分回溯不能用于历史选股或回测。月底前为不完整月份。
- [历史妖股](https://tocker-front.limanduck.workers.dev/#/sentiment/spikes) 在近三年每个窗口终点检查复权收盘相对 30 个市场交易日前是否严格上涨超过 130%，中间有停牌缺口则跳过。标签保留涨幅最大区间，重复窗口可以重叠。历史信号只查看该信号日之前且仍在本轮三年档案内的命中，故较早日期的可查区间短于三年。标签仅作提醒。
- [日线主升浪](https://tocker-front.limanduck.workers.dev/#/trend) 用当年量化火车轨入选日定义观察点。重复入选计次数，行业、概念与股票数去重，不能将每个信号理解为已确认主升浪。
- [大盘](https://tocker-front.limanduck.workers.dev/#/market) 的 RSI 使用 14 期 Wilder 平滑。行业日等权收益连乘得到指数，概念用指数日收益还原相对价格。前 14 日正负价差分别取平均，以后每日用（旧值 × 13 + 当日值）÷ 14 更新。RSI = 100 × 平均涨幅 ÷（平均涨幅 + 平均跌幅绝对值）。全平记 50，断档重算。大于 70 标超买，小于 30 标超卖。参见 [StockCharts 对 RSI 的说明](https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/technical-indicators/relative-strength-index-rsi)。极值本身不能确定反转时间。

## 历史和后续走势

历史选股页可切换信号日，短线策略下方有 14 / 30 个交易日的概念跟踪，包含所选日，以沪深 300 日历往前取，标出实际覆盖天数。每天仅用主记录，盘前实选优先。分时双榜独立排序，附加封板条件不改变原始排名。W1p、W1q 和 W3p、W3q 回测按近 5、10 日封板先筛后排。旧版对照为 T10i、T10j 与 T11c、T11d。

后续走势按信号月份和自然周过滤。周一至周日，跨月周与选中月份取交集。一般观察采用信号收盘为基准，竞价采用信号当天开盘，均为毛收益。未覆盖或未到期用横线。固定回测另计 0.10% 费用，竞价当天收盘仅是浮盈。更新日见每行。

```bash
python -m scripts.refresh_tracking
python -m scripts.refresh_tracking --offline --strategies offensive_intraday weak_to_strong
python -m scripts.refresh_tracking --since 2026-10-01 --deploy
python -m scripts.refresh_tracking --all --offline
```

默认拉取最近一个月信号涉及股票的最新行情。起点是最新基准交易日上月同号，若不存在取月末，两端都包含。只续算价格和收益，旧信号、得分、来源、版本、排名和更早日期结果保留。早盘当天如无收盘报价不会计算收益。只在收盘后执行在线更新，日更已有日线时用离线命令即可。参考策略仅更新已有记录的后续价格，不产生新选股。

## 数据维护

`cache/selections.sqlite3` 存主策略每日原件和按版本重算的回放，frames 按策略、日期、类型、内容摘要保留历次结果，active 标识该策略、日期、类型下的当前帧，hits 按代码索引，空日也有 frames。真实竞价与收盘对照分别保存。更改筛选、评分要变更版本，日更发现版本不同会重刷至少 250 个交易日的有数据部分。手动强刷用 `python -m front.build_site --offline --strategies daily --replay-days 250 --out ../LMStocker_front`。研究冻结库和原始行情库另存。自定义小样本请用 `--limit` 与独立目录，避免影响全量回放。

静态站从 `data/panorama.bin` 读取板块、涨停、标签和历史聚合。个股 K 线按代码加载。回放、历史原件、收益跟踪分别位于各策略目录的 replay.bin、history 和 tracking.json。

## 已知的历史显示限制

切换历史来源仅枚举 `history`、`daily` 与 `replay` 当前可见记录。已进入 `archive/` 的同日旧版本并非全部可选。概念聚合下钻可能遗漏个股信号参数，核验时先从同日策略表打开。涨停池的请求日期与真实行情可能错位，不能直接用晋级名单代替主板日线标签。实测例子见[审查清单](../../ai-work/审查待办_2026-12-21.md)。
