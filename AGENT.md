# AGENT.md —— 本代码仓开发必读

> 长期记忆（需求原文、每轮记录）在 \`ai-work/\`；设计细节在 \`docs/spec/\`。
> 每次开发前先读本文件与当前需求文档（如 \`ai-work/开发需求-2026-12-14.md\`）。

## 核心约束

- 禁止「用 read 工具读图片」，本助手不做多模态。
- 不要向已删除的 fork（\`JYSstock_analyzer\`）推送；只推当前 \`origin\`。
- 当前所有策略仅用沪深主板股票（六位 60xxxx / 00xxxx）。选股、截面排名、调参、回测、跟踪均遵守。数据采集、指数基准及单独标注的市场概览可以覆盖全市场。
- 按功能分批提交。策略调整记录版本、样本期、比较基线、未达标结果与数据局限。需要账号或权限的补充数据源写入 docs/spec/data_sources.md。
- GitHub 网络不稳定：推送要循环重试；失败不阻塞后续工作。
- 不是量化交易：只做策略选股/回测/展示，不引入分仓、实盘下单模块。
- 现有实现的「妥协点」与数据源限制要写进文档，不要假装完美。

## 目录导航（细节在这里）

| 主题 | 文档 |
|---|---|
| 架构与数据流 | \`docs/spec/architecture.md\` |
| 数据来源与调用限制 | \`docs/spec/data_sources.md\` |
| 前端展示规范 | \`docs/spec/frontend.md\` |
| 策略说明与版本语义 | \`docs/spec/strategies.md\` |
| 脚本与定时任务 | \`docs/spec/scripts.md\` |
| 参考项目 | \`docs/ref_proj/README.md\` |
| 后续开发任务/能力进化 | \`docs/todo/README.md\` |
| 脚本分类（旧版索引） | \`docs/脚本索引.md\` |
| 历史 AGENT 笔记（旧内容） | \`docs/spec/legacy_agent_notes.md\` |

## 常用命令

\`\`\`bash
# 一键日更（数据 + 重算 + 前端 + 可选部署 + QQ邮件）
python run_daily_update.py --deploy --email

# 重算某策略、指定起始日期（可多个）
python run_recompute.py --strategies tiger_capture,railroad_strategy \
  --start-dates 2026-12-01,2026-12-05 --force

# 9:25 弱转强竞价
python run_weak_auction.py --deploy

# 单策略重建（旧写法仍有效）
python -m front.build_site --strategies tiger_capture --universe main_board \
  --out /Users/a1-6/code/LMStocker_front
\`\`\`

## 数据/前端要点（速记）

- 日K缓存：\`cache/history_deep/\`（腾讯 fqkline，800 根/只）；缓存校验「最后一根K线落后>2天」→ 自动重取；日更 \`--force-history\` 全量重拉。
- 历史选股：\`data/<策略>/history/<数据日>.json\`（不删除）；\`changes.json\` 近 N 日命中矩阵。
- 前端 SPA：\`front/templates/{index.html,app.js,style.css}\`，ECharts CDN，内联 K 线。
- 策略插件：\`src/analysis/strategies/registry.py\`；前端生成器：\`front/strategies/__init__.py\`。
- 前端仓：\`/Users/a1-6/code/LMStocker_front\`，部署 \`npx wrangler deploy\`（worker \`tocker-front\`，URL \`https://tocker-front.limanduck.workers.dev\`）。
- 本机定时：LaunchAgents（\`~/Library/LaunchAgents/com.lmstocker.weakauction.plist\` 9:25；\`com.lmstocker.daily.plist\` 16:00）。crontab 在本机写入会挂起，勿用。

## 数据源坑（速记）

- 东财 push2 会临时限流（5 分钟~更久）：先重试/回退，别在失败时密集重试。
- 同花顺 \`stock_fund_flow_concept_ths\` 支持 即时/3日排行/5日排行/10日排行/20日排行。
- 深交所名录 SSL 易断：重试 4 次 + 合并旧数据（绝不能覆盖成残缺列表）。
- 1 分钟数据只给 offensive_intraday 用，下载极慢（~50s/只），**不纳入日更**。
- \`.env\` 未配置 QQ SMTP 时日报会跳过发送，需设置 \`EMAIL_ADDRESS\` / \`EMAIL_PASSWORD\` / \`TO_EMAIL\`（模板见 \`.env.example\`）。
- 弱转强竞价已改走腾讯 \`qt.gtimg.cn\`（实时行情）+ \`day/query\`（09:30 竞价量），不再依赖东财盘前快照（易限流）。

## 开发流程

1. 读 \`ai-work/\` 最新需求；拆子需求并记录 todo。
2. 先改数据层（数据源/缓存/增量），再改生成器/前端，最后脚本与文档。
3. 每次改完跑：\`python -c "import ast..."\` + 小样本 \`front.build_site --limit\` + \`node --check front/templates/app.js\`。
4. 更新 \`docs/spec/*\`（实现妥协、限制、用法），写 \`ai-work/开发记录_<date>.md\`。
5. commit + 重试 push 到 \`origin\`。

## Review 记录

- 2026-12-15 的项目 review 与已修复项见 docs/spec/review.md。
