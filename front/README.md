# front/ —— 量化策略前端静态站点生成器

把各策略的「选股结果」与「历史回测」生成为可直接部署的静态站点（Cloudflare Pages）。

## 结构

```
front/
  build_site.py          # CLI 入口
  charts.py              # 日K线 / 1分钟分时图渲染
  strategies/
    base.py              # 通用生成器（选股=策略compute，回测读recall/test产物）
    __init__.py          # GENERATORS 注册表（顺序=侧边栏顺序）
    momentum_12_1.py ... # 每个策略一个生成器模块
    offensive_intraday.py# 分钟数据选股 + 每日分时图（自定义）
  templates/
    index.html / app.js / style.css   # 复制到输出目录
```

## 用法

```bash
python -m front.build_site --strategies all --universe csi300 --out /tmp/site
python -m front.build_site --strategies tiger_capture --universe a_share
```

## 数据来源

| 内容 | 来源 |
|---|---|
| 选股 | 各策略 compute()（深历史 cache/history_deep） |
| 回测 | test/backtest_<name>_*.{csv,json} 或 <strategy>/recall_answer/<dir>/ |
| K线/分时 | plot_candlestick，输出到 assets/ |

## 新增一个策略页

1. 在 `front/strategies/` 新建 `xxx.py`，继承 `BaseGenerator`，声明 `name/display/backtest_candidates`；
2. 在 `front/strategies/__init__.py` 的 `GENERATOR_CLASSES` 里加入（顺序=侧边栏顺序）。

多数策略无需写额外代码；只有需要特殊选股逻辑（如分钟级数据）时才覆盖 `compute_selection`。
