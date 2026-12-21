# 开发任务1 实施计划

> 目标：① 股票池从"仅沪深300"扩展为可选范围（全A股/沪深300/科创50/ETF），入口可配置；② 抽象出与策略无关、可多选的动量策略模块，至少含 12-1 月动量、12-1 周动量；③ 新增 QQ 邮箱一键发送"多策略前 100 只股票"脚本。

## 已确认的范围决策

- **ETF**：精选主流宽基/行业 ETF 清单（约 30 只），非全市场 900 只。
- **北交所**：默认不含（仅沪主板/深主板/创业板/科创板）；`symbol_for_code` 仍支持 `bj`，便于后续开启。
- **默认股票池**：`a_share + etf`（即上证+深圳+科创 + 精选ETF），与开发任务描述一致。

## 关键约束（来自代码阅读）

1. 股票池当前在 `market_analyzer._load_csi300_stocks()` 与 `financial_report_fetcher._load_csi300_codes()` 两处锁死，都读 `data/csi300_stocks.json`。
2. 现有 sh/sz 前缀逻辑 `startswith('6')→sh else sz` 对 ETF（588/510 应为 sh）错误；需统一前缀映射。
3. 现有历史数据仅 ~30 个交易日，无法算 12 月动量；需新增"深历史"获取路径（腾讯 fqkline，单码最多 800 根）。
4. 三种现有策略是 `StockFilter` 方法、由 `market_mode` 二选一硬编码；新策略模块需独立、可插拔、不耦合。
5. 本地环境仅装了 `requests`，无法实跑；交付后用 `py_compile` 做语法检查，实际运行在用户机器。

## 文件清单

### 新增

| 文件 | 作用 |
|------|------|
| `config/stock_universe.py` | 股票范围配置：`symbol_for_code()`、精选ETF清单、`get_universe_stocks(ranges)`、`DEFAULT_UNIVERSE` |
| `src/data/history_fetcher.py` | 深历史异步批量获取（腾讯 fqkline，~300 根/码），磁盘缓存 `cache/history_deep/`（7天），含基准指数历史 |
| `src/analysis/strategies/__init__.py` | 包导出 |
| `src/analysis/strategies/base.py` | `Strategy` 抽象基类 + `StrategyResult` 数据结构（纯价格驱动，与 StockFilter 解耦） |
| `src/analysis/strategies/momentum_12_1.py` | 12-1 **月**动量（平均价、市场基线调整） |
| `src/analysis/strategies/momentum_12_1_weekly.py` | 12-1 **周**动量（同上，时间尺度为周） |
| `src/analysis/strategies/fifty_two_week_high.py` | 52 周新高距离（George-Hwang 经典动量变体，价格驱动，兼容 ETF） |
| `src/analysis/strategies/registry.py` | 策略注册表 + `run_momentum_scan()` 运行器（取历史→算分→合并→排名→TopN） |
| `script/report/send_momentum_report.py` | 一键脚本：构建池→跑多策略→渲染HTML/MD→QQ邮箱发送前100只 |

### 修改（最小化、向后兼容）

| 文件 | 改动 |
|------|------|
| `src/data/async_data_fetcher.py` | 内联前缀逻辑替换为 `symbol_for_code`（修复 588/159 等 ETF 前缀；csi300 行为不变） |
| `src/data/data_fetcher.py` | 同上 |
| `src/data/financial_report_fetcher.py` | `_load_csi300_codes()` → `_load_target_codes(target_codes=None)`；默认仍 csi300，传入新池即覆盖全池（`stock_yjbb_em` 本就返回全市场，仅放宽客户端过滤） |
| `src/analysis/market_analyzer.py` | `run_daily_analysis(universe=None)` 增加可选 universe 参数；默认仍 csi300，保持回测/邮件链路不变 |
| `main.py` | 增加 `--universe` 参数与 `--mode momentum`（调用 send_momentum_report 的主函数）；保留现有模式 |

## 核心设计要点

### 1. `config/stock_universe.py`

```python
def symbol_for_code(code) -> str:
    # 60/68/5xxx → sh  ｜ 00/30/159/15x → sz ｜ 43/83/87/88/920 → bj ｜ 兜底 sz
    # 用前缀元组精确匹配，避免 '5' 误伤

DEFAULT_UNIVERSE = ['a_share', 'etf']   # 上证+深圳+科创 + 精选ETF

ETF_CURATED = [  # ~30 只主流宽基+行业ETF
    {'code':'510300','name':'沪深300ETF'}, {'code':'510500','name':'中证500ETF'},
    {'code':'588000','name':'科创50ETF'}, {'code':'510050','name':'50ETF'},
    {'code':'159915','name':'创业板ETF'}, {'code':'512100','name':'中证1000ETF'},
    # ... 588050/512760/515790/512660/512010/512800/159901 等
]

def get_universe_stocks(ranges, include_bj=False) -> pd.DataFrame:
    # a_share: ak.stock_info_a_code_name() → 剔除北交所(8/4/920开头)，type='stock'
    # csi300 : 读 data/csi300_stocks.json（回退 ak.index_stock_cons('000300')）
    # star50 : ak.index_stock_cons('000688')
    # etf    : ETF_CURATED，type='etf'
    # 合并去重，返回 [code,name,market,type]
```

### 2. 动量策略定义（平均价 + 市场基线）

统一用"端点 20 日均价平滑"的经典 12-1 动量，再做市场调整：

```
# 12-1 月动量（lookback ≈ 273 交易日）
entry = mean(closes[-273:-253])   # ~12个月前，20日均价
exit  = mean(closes[-31:-11])     # ~1个月前，20日均价（跳过最近~10日，规避反转）
raw_mom = exit / entry - 1
mkt_mom = 同法算基准(沪深300 sh000300)
excess_mom = raw_mom - mkt_mom      # 市场基线调整
score = excess_mom                  # 越大越强；运行器内做排名归一化

# 12-1 周动量（lookback ≈ 75 交易日）
entry = mean(closes[-75:-65])      # ~12周前
exit  = mean(closes[-15:-5])       # ~1周前
（其余同上）

# 52周新高距离（lookback 252）
dist = closes[-1] / max(closes[-252:]) - 1   # ≤0，越接近0越强
score = -dist                                # 转成越大越强
```

`Strategy` 基类只依赖 `closes: np.ndarray` 与可选 `benchmark_closes`，与 `StockFilter` 完全解耦 → 满足"策略无关模块、可选多个策略"。每个策略输出 `{score, raw_mom, excess_mom, detail}`。

### 3. `run_momentum_scan()` 流程

1. `get_universe_stocks(ranges)` 取池；
2. `fetch_deep_history(codes, days=300)` 异步取深历史（缓存7天）+ 基准；
3. 逐策略 `compute()` → 每股每策略一个 `StrategyResult`；
4. 合并：每股 `{code,name,price, strategies:{name:{score,raw_mom,excess_mom}}}`；
5. 每策略独立排名 + 复合排名（各策略排名均值）；返回 TopN（默认100）+ 各策略 TopN。

### 4. `script/report/send_momentum_report.py`

```
python -m script.report.send_momentum_report
  [--universe a_share,etf]        # 默认
  [--strategies momentum_12_1,momentum_12_1_weekly,fifty_two_week_high]  # 默认全部
  [--top 100] [--benchmark csi300] [--limit N]（测试用） [--no-send]
```
- 顶部禁用代理（同 main.py）；
- HTML 表格列：排名 | 名称 | 代码 | 现价 | 各策略(原始动量/超额动量/得分) | 复合排名；
- Markdown 报告落 `reports/`；邮件走 `EmailSender._send_email`（复用 .env 的 QQ SMTP）；未配邮箱则只存报告并提示。

## 性能与兼容

- 首次全A股深历史获取（~5000 码 × 300 根）较慢（预计 10-30 分钟，受限于腾讯无 Key 限流）；磁盘缓存 7 天，后续运行秒级。提供 `--limit` 便于快速验证。
- 所有改动对现有 csi300 分析/回测/邮件链路**向后兼容**：默认参数行为不变；前缀映射对 6/0/3 码输出与旧逻辑一致。
- ETF 无 PE/PB/ROE，基本面评分为空——动量策略纯价格驱动，ETF 仍是有效候选；现有基本面策略不纳入新模块。

## 验证方式

1. `python -m py_compile` 逐文件语法检查（本地可做）；
2. 用户机器：`python -m script.report.send_momentum_report --limit 30 --no-send` 小样本验证流程；
3. `python -m script.report.send_momentum_report` 全量生成报告 + 发邮件；
4. `python main.py --mode analysis` 确认旧链路无回归。
