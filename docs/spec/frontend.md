# 前端展示规范（2026-12-14 改版）

## 页面

- 左侧：**大盘 / 板块 / 概念** + 24 个策略（6 个主策略 + 19 个参考策略；已隐藏 12-1月动量、12-1周、52周新高）。
- 策略页 4 个 tab：**当日选股 / 历史选股 / 选股变化 / 历史回测**。

## K 线展示（内联、带策略标注）

- 每行股票都有「展开K线」按钮；顶部「一键展开全部K线 / 收起全部」。K 线在行下方内联展示。
- 数据契约：\`stocks[i].kline\`（dates/open/high/low/close/volume/ma）+ \`stocks[i].marks\`（日期标记）+ \`stocks[i].lines\`（横向参考线）。
- 标注由后端 \`front/strategies/base.py:stock_marks()\` 按策略生成：
  - \`tiger_capture\`：A 板 / B 板（信号）日期标记。
  - \`railroad_strategy\`：\`ma_periods=(10,20,250)\` 下发「轨」均线；标记信号日。
  - \`market_regime_strategy\`：\`benchmark\`（沪深300 序列）叠加在 K 线上（缩放对齐），标记信号日。
  - \`weak_to_strong\`：竞价信号 + 昨日收盘参考线。
  - \`bottom_volume_board\`：首板标记 + 首板开盘（止损）参考线。
  - \`offensive_intraday\`：窗口日标记 + 分钟分时图。
- 回测 K 线：按**交易日期窗口**截取（前后 pad），叠加 买/卖/信号 日期标记；行标题显示买入/卖出/收益。

## 历史选股 & 选股变化

- 「历史选股」日期下拉（近 10 天，默认最新）。每日 \`data/<策略>/history/<日期>.json\`。
- 「选股变化」用 ECharts 热力图：横轴=日期，纵轴=股票（命中次数多者在前，最多 40 只），另附命中天数条形图。
- 后端 \`changes.json\` 是最近 N 天 × 代码 的命中矩阵（\`dates\`, \`codes[{code,name,hits:{date:1}}]\`）。

## 回测版本

- 版本下拉 + 当前版本语义（\`note\`）+ 可展开的「全部版本语义」列表。
- \`note\` 由 \`front/strategies/base.py:version_note()\` 从 stats.json 的 config 自动翻译。
- 已补齐：railroad (8 个参数版本)、weak_to_strong (含 csi300 v1)、tiger (6 个版本)、market_regime (3 个版本)、offensive (v1)。

## 大盘页

- 沪深300 日K（K线 + 成交额）——不再是单点收盘价。
- 每日涨跌停家数 / 涨跌停比例 / 连板家数/涨停家数 的比例 / 赚钱效应指数（上涨家数占比）多日图表 + 最新卡片。
- 每日热门板块（按涨停家数，多日）。
- 热门概念：同花顺多周期排行（即时/3日/5日/10日/20日）+ 按日概念排行快照。
- 板块资金流排行。

## 数据日

页脚与标题显示「数据日」（最后一根日K日期），避免「运行时间新、数据旧」的误判。\`site.json.data_date\`。
