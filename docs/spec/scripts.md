# 脚本与定时任务

## 核心入口

| 脚本 | 用途 |
|---|---|
| \`run_daily_update.py\` | 一键日更：主表/快照 + 大盘市场数据 + 重建前端（可 \`--deploy\` / \`--email\`） |
| \`run_recompute.py\` | 按 \`--strategies\` 与 \`--start-dates\`（可多个）重算历史选股；默认增量，\`--force\` 覆盖 |
| \`run_weak_auction.py\` | 9:25 弱转强竞价实时选股并刷新前端（\`--deploy\`） |
| \`front/build_site.py\` | 站点构建（\`--strategies\` / \`--universe\` / \`--exclude\` / \`--force-history\` / \`--history-display\`） |
| \`daily.sh\` | 旧版 cron 包装（保留） |

## 常用用法

\`\`\`bash
# 每日一键（数据 + 重算 + 站点 + 部署 + 邮件）
python run_daily_update.py --deploy --email

# 按策略重算历史选股（多个起始日期）
python run_recompute.py --strategies tiger_capture,railroad_strategy \
  --start-dates 2026-12-01,2026-12-05 --force

# 只补最近 10 个交易日里缺失的历史
python run_recompute.py --strategies all --days 10

# 9:25 竞价（手动触发）
python run_weak_auction.py --deploy
\`\`\`

## 数据同步脚本

- \`sync_stock_data.py\`（主表/快照，\`--master-only\` / \`--snapshot-only\`）
- \`sync_market_data.py --days 24\`（涨跌停池增量、板块、概念排行、资金流、指数）
- \`refresh_history.py\`（全量日K刷新，等价于 build_site --force-history 的简单入口）

## 回测/参数扫描脚本

\`run_tiger_recall.py\`、\`run_tiger_capture_recall.py\`、\`run_railroad_recall.py\`、\`run_railroad_weak_recall.py\`、
\`run_weak_to_strong_recall.py\`、\`run_market_regime_recall.py\`、\`run_bottom_volume_recall.py\`、
\`run_bottom_volume_sweep.py\`、\`run_strategy_backtest.py\`、\`run_backtest_optimized.py\`
（回测产物落到各策略 \`recall_answer/\` 与 \`test/\`，前端从那里读取版本）。

## 定时任务（LaunchAgents）

macOS 的 \`crontab\` 写入 /var/at/tabs 需要更高权限（本机写入会挂起），因此使用 LaunchAgents：

| plist | 时间 | 命令 |
|---|---|---|
| \`com.lmstocker.weakauction\` | 工作日 09:25 | \`run_weak_auction.py --deploy\` |
| \`com.lmstocker.daily\` | 工作日 16:00 | \`run_daily_update.py --deploy --email\` |

> 9:25 弱转强：脚本自身计算约 3s（日K缓存加载 ~2s + 腾讯批量行情 ~1s + 竞价量并发 ~1s），9:25 启动可在 9:30 前写完数据。
> plist 已显式设置 \`EnvironmentVariables.PATH/HOME\`，保证 LaunchAgent 下能找到 \`npx\`；脚本用 \`_npx_cmd()\` 兜底解析 nvm/node。
> **「刷新线上页面」取决于 \`npx wrangler deploy\`**：需要 Cloudflare 登录有效（OAuth 或 \`CLOUDFLARE_API_TOKEN\`）。
> 登录失效时 \`--deploy\` 静默失败，但本地 \`data/weak_to_strong/*.json\` 仍会正常写入（16:00 日更部署时一并上线）。

安装 / 卸载：

\`\`\`bash
cp <plist> ~/Library/LaunchAgents/
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/<name>.plist
launchctl bootout  gui/$(id -u) ~/Library/LaunchAgents/<name>.plist
\`\`\`
