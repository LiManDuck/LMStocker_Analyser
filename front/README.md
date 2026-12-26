# 静态研究台生成器

[正式站](https://tocker-front.limanduck.workers.dev/) · [数据流](../docs/spec/architecture.md) · [运行手册](../docs/spec/scripts.md) · [文件契约](../docs/spec/frontend.md)

从分析仓根目录构建，模板和生成器都在本仓，相邻仓 `LMStocker_front` 只接收静态产物。本机 16:00 入口调用 `--strategies daily`。命令行省略此选项时默认 `all`，会额外计算 19 项移植参考。5 项 Astra 只挂接既有研究。

```bash
# 小样本验证。独立临时目录，不发布、不生成正式回放
target=$(mktemp -d)
python -m front.build_site --offline --strategies daily --limit 28 --out "$target"

# 已具备完整主板行情、研究和历史快照时，在正式输出目录重建主策略
python -m front.build_site --offline --strategies daily --out ../LMStocker_front
```

重建会写入前端仓。未使用 `--limit` 时，指定其他 `--out` 也可能更新本机共享选股数据库。在线日更另校验行情是否为上海当天。研究批次不随日更重跑，空目录仅构建模板和名单无法恢复正式站。当前交付以 Cloudflare Workers 为准。

| 路径 | 作用 |
|---|---|
| `build_site.py`、`strategies/` | 解析策略、主板股票池和数据日，注入 RPS，合并元数据，复制模板 |
| `desk.py`、`replay.py` | 十一个主策略键的名单、主题、历史来源、分时双榜、变化矩阵与跟踪 |
| `market.py`、`rotation.py`、`panorama.py` | 大盘、板块轮动、超买超卖、涨停概念、主升浪和历史标签 |
| `study.py`、`catalog.py`、`tiger.py` | 通用逐笔与行情分片、版本参数以及 Tiger 60 日两分支研究 |
| `charts.py`、`minute_charts.py` | 共享日线、近期和历史分钟切片、信号标记 |
| `templates/app.js`、`desk.js`、`review.js` | 导航、选股、历史、回测和走势 |
| `templates/patterns.js`、`evidence.js`、`panorama.js`、`tiger.js` | 策略图、评分与单参数比较、看盘、Tiger 分布和逐笔 |
| `templates/vendor/` | ECharts 与随附许可 |

发布前核对 `site.json` 的数据日、名单日、扫描版本和研究批次，再抽查信号来源和逐笔价格。已知风险见[审查清单](../ai-work/审查待办_2026-12-21.md)。
