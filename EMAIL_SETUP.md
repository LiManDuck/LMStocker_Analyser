# 收盘日报与历史邮件入口

本机工作日 16:00 的 LaunchAgent 通过 `python -m scripts.daily.run_daily_update --deploy --email` 调用 [收盘入口](scripts/daily/run_daily_update.py)。日报读取相邻前端仓的 `data/site.json` 和各主策略 `selection.json`，跳过日期不符的策略，默认每项最多展示 10 只。收盘选股构建失败时停止发布和发送。发布失败后仍可能发送本地日报，收到邮件不能证明线上已经同步。进攻分时当前按合并名单截取，双榜名次以站点为准。

## 配置

[配置文件](config/config.py)读取项目根目录的 `.env`。QQ 邮箱需启用 SMTP 并生成授权码，收件人可用英文逗号分隔。先对照 [.env.example](.env.example)，已有配置只修改对应字段。

```dotenv
EMAIL_ADDRESS=your_qq_email@qq.com
EMAIL_PASSWORD=your_smtp_auth_code
TO_EMAIL=first@example.com,second@example.com
```

## 只预览已有日报

在分析仓根目录执行。此命令仅读取已生成的文件，不刷新行情、不连接 SMTP。

```bash
python -c "from scripts.daily.publish_site import FRONT_DIR; from src.notification.daily_digest import send_daily_digest; send_daily_digest(FRONT_DIR, dry_run=True)"
```

预览只打印前 2,000 个字符。`python -m scripts.daily.run_daily_update --email-dry` 会先执行日更，适用于还需重建选股时。排程日志见 `logs/daily.log` 和[运行手册](docs/spec/scripts.md)。

## 其他入口

- `python -m scripts.report.test_email` 和 `python main.py --mode test` 会实际发送测试邮件。
- `python main.py --mode email` 读取最近一次旧版分析报告。`--mode daemon` 启用独立的 MA60 调度器，受 `SCHEDULE_CONFIG` 控制，默认分析后即时发送并另设备用检查。
- `python -m scripts.report.send_momentum_report --no-send` 运行独立的多策略扫描，不发送邮件。去掉 `--no-send` 会尝试投递。

当前两个 LaunchAgent 无需启动旧守护进程。
