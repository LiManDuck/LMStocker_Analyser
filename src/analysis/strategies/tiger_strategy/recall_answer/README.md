# tiger 策略 阶段2 回测复盘 — 汇总说明（recall_answer/）

> 生成时间：2026-07-08 ｜ 股票池：默认池 = 全 A（`a_share`）排除 **etf / 科创板(688) / 北交所** = **4594 只**
> ｜ 深历史：320 个交易日（约 15 个月，截至最新）｜ 成本：双边 5bps
> ｜ 买入：`b1_open`（B+1 开盘买）｜ 持有期：f1/f2/f3 = 买入后持 1/2/3 个交易日卖出

本目录下 **4 个子文件夹 = 4 个配置变体**（不同超参/不同卖出基准 → 不同文件夹，对齐阶段2 子任务4）。
每个子文件夹含：`total_analysis.md`（汇总：配置+核心约束+全局统计+逐笔Top100）、`stats.json`、`trades.csv`（完整逐笔）、`charts/`（300 张 K线图+MD，按 f2 降序）。

## 配置变体一览

| 变体 | 预设 | 关键参数 | 洗盘约束 | 卖出 |
|---|---|---|---|---|
| `stage2_pc7_va60_vm2_lb50_rvm1.5_bavgon_a_open_booff_buy-b1_open_sell-open`  | **spec**（阶段2默认） | pc7/va60/vm2/lb50/rvm1.5/突破近60日均价 | a_open | 开盘 |
| `stage2_pc7_va60_vm2_lb50_rvm1.5_bavgon_a_open_booff_buy-b1_open_sell-close` | **spec** | 同上 | a_open | 收盘 |
| `stage2_pc6_va5_vm1.2_lb20_rvm1_bavgoff_depth-3_boon_q0.6_buy-b1_open_sell-open`  | **calibrated**（阶段1标定） | pc6/va5/vm1.2/lb20/rvm1.0/底部q0.6 | depth -3% | 开盘 |
| `stage2_pc6_va5_vm1.2_lb20_rvm1_bavgoff_depth-3_boon_q0.6_buy-b1_open_sell-close` | **calibrated** | 同上 | depth -3% | 收盘 |

> 两预设都**始终生效**核心约束 `no_break_a_open=True`（A→B 洗盘期不得跌破 A 当日开盘价，用户 review 点1）。
> `calibrated` 在核心之上**叠加** `depth -3%`（A→B 最低 ≤ A收盘×0.97）+ 底部前提(q0.6/bl60)。
> K线图窗口均含 **A 前 k=volume_avg_days 个交易日**（spec: k=60；calibrated: k=5），用户 review 点2，代码级验证通过。

## 全局统计对比（默认池 4594 只 × 320 日）

| 变体 | 信号数 | 有信号日 | 频率 | f1 均收/胜率 | f2 均收/胜率 | f3 均收/胜率 | f2夏普 |
|---|---|---|---|---|---|---|---|
| spec / 卖开盘 | 2543 | 257 | 1.25天/信号 | -0.62% / 41.7% | **-0.94%** / 40.8% | -1.17% / 39.4% | -0.091 |
| spec / 卖收盘 | 2543 | 257 | 1.25天/信号 | -0.16% / 44.4% | **-0.46%** / 42.5% | -0.77% / 42.0% | -0.040 |
| calibrated / 卖开盘 | 585 | 168 | 1.90天/信号 | -0.18% / 45.0% | **+0.04%** / 43.3% | +0.11% / 45.3% | 0.005 |
| calibrated / 卖收盘 | 585 | 168 | 1.90天/信号 | +0.35% / 47.1% | **+0.23%** / 46.5% | +0.30% / 45.7% | 0.027 |

## 结论与分析

1. **spec（用户默认参数）在默认全池为负**（f2 -0.94%~-0.46%）。严格教科书参数（7%大涨/60日均量/2倍量/50日窗口）在全 A 池信号过密(2543 个/1.25天一个)、胜率不足 41%，说明"我设置的默认参数没太大问题"在全池不成立——spec 需配合底部过滤/洗盘约束才可能盈利。
2. **calibrated（阶段1标定）在默认全池接近打平**（f2 +0.04%~+0.23%，胜率 43~47%）。比 spec 显著更优，体现"多变体配置"价值；但**未达阶段1 +5%/60% 目标**。
3. **阶段1 +5.26%/72.7% 目标是在 csi300（280只）上达成的**；本复盘按用户要求改用**默认全池(4594只)**后，小盘股噪声显著拉低胜率与收益——calibrated 标定参数未泛化到全池。**若需在全池上达 +5%/60%，需针对全池重新标定**（用户已授权"允许基于回测结果调整参数"，但用户亦称"默认参数没太大问题"，故本轮保留用户默认 spec 不擅自改动）。
4. **卖收盘 > 卖开盘**：两预设下"卖出日收盘价"均优于"卖出日开盘价"，持仓过夜到收盘有正贡献。
5. **核心约束已验证生效**（代码级，非读图）：4 变体共 6256 个信号，`no_break_a_open` 违反数 = 0；K线图窗口 100% 含 A 前 k 个交易日。

## 文件清单

每个变体文件夹：
- `total_analysis.md` — 配置 + 核心约束 + 全局统计 + 逐笔 Top100（按 f2 降序）
- `stats.json` — 机器可读统计
- `trades.csv` — **完整逐笔**（全部信号，含 a/b/买/卖日期价、f1/f2/f3 收益）
- `charts/<code>_<B日>.png` + `.md` — 单信号 K线复盘（标注 A/B/买/f1·f2·f3卖，含 A 前 k 个交易日）

## 复现命令

```bash
# 单变体（conda env stock）
python -m script.recall.run_tiger_recall --universe a_share --exclude-star --top 300 --preset spec       --sell-mode open
python -m script.recall.run_tiger_recall --universe a_share --exclude-star --top 300 --preset spec       --sell-mode close
python -m script.recall.run_tiger_recall --universe a_share --exclude-star --top 300 --preset calibrated --sell-mode open
python -m script.recall.run_tiger_recall --universe a_share --exclude-star --top 300 --preset calibrated --sell-mode close
# 或一键 4 变体：bash _run_all_recall.sh
```

> 注：本需求**未提交代码**（开发任务2 阶段2 子任务6），仅本地落盘供 check。
