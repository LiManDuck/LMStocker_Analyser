"""从 Tiger 冻结分片导出逐版说明、分组结果和完整逐笔 CSV。"""
import csv
import json
from math import sqrt
from pathlib import Path

from .tiger import EMEI, JIUYANG
from .tiger_study import summarize


def _ci(wins, n):
    if not n:
        return "—"
    z = 1.96
    p = wins / n
    width = z * sqrt((p * (1 - p) + z * z / (4 * n)) / n)
    mean = p + z * z / (2 * n)
    scale = 100 / (1 + z * z / n)
    return f"{max(0, mean-width)*scale:.2f}%–{min(1, (mean+width)/(1+z*z/n))*100:.2f}%"


def _table(groups):
    lines = ["| 分组 | 信号 | 成熟日 | 成熟笔 | 命中 | 触达率 | Wilson 95% | 可卖期命中 |",
             "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for name, rows in groups:
        s = summarize(rows)
        win = f"{s['win']:.2f}%" if s["n"] else "—"
        lines.append(f"| {name} | {s['signals']} | {s['valid_days']} | {s['n']} | {s['wins']} | "
                     f"{win} | {_ci(s['wins'], s['n'])} | {s['sellable']} |")
    return "\n".join(lines)


def _version(summary, rows, key):
    version = summary["versions"][key]
    name = "九阳区间" if key == JIUYANG else "峨眉山突破"
    selection = [r for r in rows if r["key"] == key]
    scores = []
    for lo, hi in [(0, 40), (40, 60), (60, 80), (80, 101)]:
        block = [r for r in selection if lo <= r["score"] < hi]
        label = f"[{lo}, {hi})" if hi <= 100 else "[80, 100]"
        scores.extend([(label, block), (label + " 原榜首", [r for r in block if r["rank"] == 1]),
                       (label + " 原前三", [r for r in block if r["rank"] <= 3])])
    spans = [(1, 9), (10, 20), (21, 40), (41, 100), (101, 9999)]
    if key == JIUYANG:
        spans = spans[1:-1]
    controls = [("60 日天量", [r for r in selection if r["values"]["volume_record"]]),
                ("未创天量", [r for r in selection if not r["values"]["volume_record"]])]
    for lo, hi in spans:
        title = f"{lo}–{hi} 日" if hi < 9999 else "100 日以上"
        controls.append((title, [r for r in selection if lo <= r["values"]["interval"] <= hi]))
    examples = []
    for e in summary["examples"]:
        if e["key"] == key:
            status = "触发" if e["matched"] else "未触发"
            examples.append(f"- {e['name']} {e['code']}，{e['values']['a_date']} 至 "
                            f"{e['day']}，{status}。{e['detail']}")
    stats = summary["totals"][key]
    lines = [
        f"# Tiger · {name} {version}",
        f"[总报告](README.md) · [完整逐笔](signals.csv) · [摘要](summary.json) · 批次 `{summary['run']}`",
        f"信号区间 {summary['start']} 至 {summary['end']}，按原始信号日归年。",
        summary["notes"][key],
        ("同日出现多个合格起点时只用最近的 A。中间至少有一个完整交易日，"
         "不设 100 日上限。触发日盘中如跌破 A 低点，即使之后反弹也剔除。"
         if key == EMEI else
         "中间天数不含 A、B 两日。整理区间按盘中极值判断，百分比阈值不取整，B 自身不套区间。"),
        f"评分为 {summary['scores'][key]}。{summary['score_note']}",
        "## 目标与分年",
        "信号后首个市场交易日开盘买入，至下一自然月同日，最高价达到 A 收盘价的两倍即命中。"
        "触达率以已买且观察完整的笔数为分母。可卖期自买入次日开始。"
        "停牌或缺报价不顺延。Wilson 区间按逐笔独立假设计算，未调整同日与同股相关性。",
        _table([("全部", selection)] +
               [(y, [r for r in selection if r["day"].startswith(y)]) for y in summary["years"]]),
        f"不可买入 {stats['blocked']} 笔，待开盘或尚未到期 {stats['pending']} 笔"
        f"（其中提前触及 {stats['early']} 笔），入场后区间有缺口 {stats['gaps']} 笔。",
        "## 原始名次与形态分组",
        _table([("榜首", [r for r in selection if r["rank"] == 1]),
                ("前三", [r for r in selection if r["rank"] <= 3]),
                ("前十", [r for r in selection if r["rank"] <= 10])] + controls),
        "## 评分区间",
        "本轮未按独立训练样本校准分档，以下只按固定分数区间描述分布。"
        "原始名次先于可买判断和分段计算，过滤后不重新排位。少于 30 个有效日的分组样本偏少。",
        _table(scores),
        "## 形态复核",
        "\n".join(examples),
        "这些案例参与了规则设计。所有三年数据都已用于核对，后续需要新样本验证分数与触达率的关系。",
    ]
    return "\n\n".join(lines) + "\n"


def export(source: Path, destination: Path):
    summary = json.loads((source / "summary.json").read_text())
    rows = json.loads((source / "rows.json").read_text())
    destination.mkdir(parents=True, exist_ok=True)
    keys = ["version", "code", "name", "day", "rank", "score", "primary", "group_rank",
            "a_date", "a_open", "a_low", "a_high", "a_close", "exact_a", "low60", "vol_ratio",
            "volume_record", "interval", "min_low", "max_high", "trigger_price", "b_high",
            "b_close", "entry_day", "entry_exact", "start", "price", "end", "last", "target",
            "peak_day", "peak", "hit_day", "sellable_day", "status", "mature", "win", "sellable_win"]
    with (destination / "signals.csv").open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore", lineterminator="\n")
        writer.writeheader()
        for r in rows:
            writer.writerow({**r, **r["values"]})
    (destination / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    for key, version in summary["versions"].items():
        (destination / (version + ".md")).write_text(_version(summary, rows, key))
