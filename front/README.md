# 静态站生成器

分析仓维护模板，生成到相邻 LMStocker_front。在仓库根目录运行。完整流程见 [脚本手册](../docs/spec/scripts.md)。

```bash
python -m front.build_site --offline --history-display 35 --out ../LMStocker_front
python -m http.server 8197 --bind 127.0.0.1 --directory ../LMStocker_front
```

- build_site.py 加载主板股票池、行情、市场宽度及截面排名，刷新所选策略，合并其余策略元信息，最后复制模板。
- desk.py 构建九个主策略的选股、主题聚合、历史档案、变化和跟踪。study.py 单独导出冻结研究，并可复用同一日线指纹的已有行情分片。
- strategies/ 注册页面顺序与 19 个参考策略的通用生成器。charts.py 负责行情与分时数据转换，market.py 汇总市场页。
- templates/ 中 app.js 和 desk.js 处理路由、表格、图表及按需加载。tiger.js 展示双分支月内研究，evidence.js 提供参数差异与多种实验曲线，catalog.py 从冻结档案提供每个策略的参数。ECharts 本地文件连同许可放在 vendor 目录。

空目录首次构建需先导入研究分片或在完成新研究后执行 `python -m front.study <run>` 并更新研究配置。单独构建页面不会生成此前的回测和历史快照。调试用 `--limit` 请配合独立的 `--out`。见 [页面与数据契约](../docs/spec/frontend.md)。
