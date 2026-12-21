#!/usr/bin/env bash
# 从任意工作目录调用日更，参数原样传给 Python。
set -euo pipefail
cd "$(dirname "$0")/../.."
python_bin="${PYTHON:-/opt/homebrew/Caskroom/miniconda/base/bin/python}"
if [[ ! -x "$python_bin" && -z "${PYTHON:-}" ]]; then
  python_bin=python3
fi
exec "$python_bin" -m scripts.daily.run_daily_update "$@"
