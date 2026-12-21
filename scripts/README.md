# 脚本入口

在分析仓根目录执行。先运行 `python -m scripts` 查命令，按分类或加 `--help` 可缩小范围。下面四条命令只显示说明。

```bash
python -m scripts
python -m scripts daily
python -m scripts.daily.run_weak_auction --help
python -m scripts.daily.run_daily_update --help
```

| 目录 | 适用场景 |
|---|---|
| [daily](daily/) | 竞价、收盘、历史补算、后续走势和发布 |
| [data](data/) | 行情、板块、分钟线和研究数据采集与导入 |
| [study](study/) | 策略版本比较、因子实验和研究快照 |
| [backtest](backtest/) | 专项回测、参数搜索和曲线 |
| [recall](recall/) | 历史形态复盘与制图 |
| [check](check/) | 样本核验、配对统计和异常排查 |
| [report](report/) | 生成报告、手动测试邮件 |
| [archive](archive/) | 停用的批处理与历史辅助程序，不参与命令索引和日更 |

例如，执行 `python -m scripts.daily.refresh_tracking --offline` 会使用本地行情改写相邻前端仓近一个月选股的后续走势。日更、部署、邮件和全量重刷的边界见[运行手册](../docs/spec/scripts.md)。逐个脚本的用途和源码见[脚本索引](../docs/脚本索引.md)。

## 从旧命令迁移

- 使用 `python -m scripts.<分类>.<模块>`，不带 `.py` 后缀。原 `scripts/refresh_tracking.py` 对应 `python -m scripts.daily.refresh_tracking`。原先的 `daily.sh` 移至 `scripts/daily/daily.sh`，可通过 `PYTHON` 指定解释器。
- 原 `run_weak_auction.py` 和 `run_daily_update.py` 现分别通过 `python -m scripts.daily.run_weak_auction` 和 `python -m scripts.daily.run_daily_update` 启动。两个 LaunchAgent 保留旧的 `-m script.daily.…`。根目录的相对符号链接 `script -> scripts` 指向同一份源码，新旧命令都可用。工作目录为分析仓根目录。根目录只保留 `main.py` 作为旧版应用入口。
- 基础依赖见 [requirements.txt](../requirements.txt)，历史复核、行业导入和项目索引的额外依赖见 [requirements-research.txt](requirements-research.txt)。

新增命令请放在对应分类，使用 `from scripts import ROOT` 定位仓库，耗时操作放进 `main()`，用 `if __name__ == "__main__"` 启动。同步更新[脚本索引](../docs/脚本索引.md)，并执行 `python -m unittest discover -s test -p 'test_script_layout.py'`。
