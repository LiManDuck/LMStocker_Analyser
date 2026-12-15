#!/usr/bin/env bash
# 一键日更（供 cron 调用）
# 手动入口，工作日 16:00 的 LaunchAgent 直接调用 Python。
set -euo pipefail
cd "$(dirname "$0")"
PY=/opt/homebrew/Caskroom/miniconda/base/bin/python
exec "$PY" run_daily_update.py "$@"
