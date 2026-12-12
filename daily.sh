#!/usr/bin/env bash
# 一键日更（供 cron 调用）
# crontab 示例（工作日 16:40 更新数据+重建前端）：
#   40 16 * * 1-5 cd /Users/a1-6/code/LMStocker_Analyser && ./daily.sh >> logs/daily_update.log 2>&1
set -euo pipefail
cd "$(dirname "$0")"
PY=/opt/homebrew/Caskroom/miniconda/base/bin/python
exec "$PY" run_daily_update.py "$@"
