#!/usr/bin/env bash
# 阶段2 回测复盘：4 个配置变体 × 默认股票池(a_share 排除科创板/北交所/etf)
# 输出到 src/analysis/strategies/tiger_strategy/recall_answer/<tag>/
set -e
cd "E:/code/my-project/JYSstock_analyzer"
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
RUN="conda run --no-capture-output -n stock python run_tiger_recall.py --universe a_share --exclude-star --top 300"

echo "=== [1/4] spec preset, sell@open (spec默认: B+1开盘买/卖出日开盘卖) ==="
$RUN --preset spec --sell-mode open

echo "=== [2/4] spec preset, sell@close ==="
$RUN --preset spec --sell-mode close

echo "=== [3/4] calibrated preset, sell@open ==="
$RUN --preset calibrated --sell-mode open

echo "=== [4/4] calibrated preset, sell@close ==="
$RUN --preset calibrated --sell-mode close

echo "=== ALL DONE ==="
