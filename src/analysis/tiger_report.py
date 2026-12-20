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


def _archive(destination, summary, rows, prefix="", paired=False):
    keys = ["version", "code", "name", "day", "rank", "score", "primary", "group_rank",
            "a_date", "a_open", "a_low", "a_high", "a_close", "exact_a", "low60", "vol_ratio",
            "volume_record", "interval", "min_low", "max_high", "trigger_price", "b_high",
            "b_close", "entry_day", "entry_exact", "start", "price", "end", "last", "target",
            "peak_day", "peak", "hit_day", "sellable_day", "status", "mature", "win", "sellable_win"]
    if paired:
        keys.extend(["a_volume", "prior_volume_max", "prior_volume_ratio", "a_signal_pct", "low_distance_pct",
                     "b_low", "b_volume", "b_vol_ratio", "exact_b", "amplitude_pct", "max_intraday_pct",
                     "upper_days", "lower_days", "upper_pct", "lower_pct", "end_close", "net",
                     "benchmark", "excess", "positive"])
    if summary.get("horizon"):
        keys.extend(["bars", "multiple", "bucket", "sellable_peak", "sellable_peak_day", "sellable_multiple",
                     "sellable_bucket", "a_target", "a_hit_day", "a_sellable_day", "a_win", "a_sellable_win",
                     "a_multiple", "a_bucket", "a_sellable_multiple", "a_sellable_bucket"])
    with (destination / (prefix + "signals.csv")).open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore", lineterminator="\n")
        writer.writeheader()
        for r in rows:
            writer.writerow({**r["values"], **r})
    (destination / (prefix + "summary.json")).write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")


def _pct(v):
    return "—" if v is None else f"{v:.2f}%"


def _performance(groups):
    rows = ["| 分组 | 信号 | 有效日 | 命中 / 成熟 | 触达率 | 可卖期命中 | 正收益率 | 净均值 | 净中位 | 净 P10 | 平均超额 |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for label, s in groups:
        rows.append(f"| {label} | {s['signals']} | {s['valid_days']} | {s['wins']} / {s['n']} | "
                    f"{_pct(s['win'])} | {s['sellable']} | {_pct(s['positive_rate'])} | "
                    f"{_pct(s['mean'])} | {_pct(s['median'])} | {_pct(s['tail'])} | {_pct(s['excess'])} |")
    return "\n".join(rows)


_HISTORY = {
    "J3": ("底部双涨停", "J2", "撤销二板成交量至少为首板 1.5 倍的硬门槛，以扩大可观察样本。"
           "仍按 B/A 连续量比打分。首板天量、整理时长、7% 盘中涨幅上限和价格区间全部保留。"),
    "J1": ("九阳区间", "J2", "首版用连续两个封板夹出的窄区间近似整理。首板创量作为加分项，时间占最高权重。"),
    "J2": ("底部双涨停", "J1", "前版依赖区间极值，盘中大冲高也可能留在箱体内。本版逐日限制涨幅，"
           "将天量改为必选条件，增加二板放量确认。整理上限从 100 日缩至 90 日，保留时间为主要评分依据。"),
    "E1": ("峨眉山突破", "E2", "首版把多次试盘简化为守住首板低点之后首次向上突破。未限定影线、振幅或最长等待天数。"),
    "E2": ("底部震荡向上", "E1", "为过滤低波动横盘，要求首板创量、整理 10–90 天，区间内有足够的振幅和双侧影线。"
           "评分重心从天量转向震荡质量。"),
}


_PHASES = (("buckets", "买价 · 第 1–60 日"), ("sellable_buckets", "买价 · 第 2–60 日"),
           ("a_buckets", "首板 · 第 1–60 日"), ("a_sellable_buckets", "首板 · 第 2–60 日"))


def _bands(groups):
    lines = ["| 分组 | 成熟 | ≤1 | (1, 1.2) | [1.2, 1.5) | [1.5, 2) | [2, 3) | ≥3 |",
             "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for label, stats, field in groups:
        lines.append(f"| {label} | {stats['n']} | " + " | ".join(str(v) for v in stats[field]) + " |")
    return "\n".join(lines)


def _distribution_csv(destination, snapshots):
    with (destination / "distribution.csv").open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["edition", "scope", "year", "rank", "basis", "period", "signals", "n", "bucket",
                         "label", "count", "share_pct"])
        for summary in snapshots:
            versions = summary["versions"]
            edition = "+".join(versions.values())
            for year, groups in {"all": summary["totals"], **summary["years"]}.items():
                for key, data in groups.items():
                    for rank in ("all", "first", "top3"):
                        group = data if rank == "all" else data[rank]
                        for field, _ in _PHASES:
                            for i, count in enumerate(group[field]):
                                n = group["n"]
                                writer.writerow([edition, versions.get(key, key), year, rank,
                                                 "anchor" if field.startswith("a_") else "entry",
                                                 "2-60" if "sellable" in field else "1-60",
                                                 group["signals"], n, i, summary["bucket_labels"][i], count,
                                                 round(100 * count / n, 5) if n else ""])


def _paired_version(summary, rows, key, prefix):
    tag = summary["versions"][key]
    title, other, history = _HISTORY[tag]
    stepped = bool(summary.get("horizon"))
    if stepped and tag == "J2":
        other = "J3"
        history += "本次用相同 60 日窗口复跑，供 J3 对照。"
    if stepped and tag == "E2":
        history += "本批次沿用 E2 信号定义，观察长度和分档基准更新。"
    baseline = (f"[此前月度回测](../tiger-v2-20261220/{tag}.md)"
                if stepped and tag == "E2" else f"[对照版本 {other}]({other}.md)")
    s = summary["totals"][key]
    records = [r for r in rows if r["key"] == key]
    by_year = [(y, stats[key]) for y, stats in summary["years"].items()]
    distribution = []
    for lo, hi in [(0, 40), (40, 60), (60, 70), (70, 80), (80, 101)]:
        block = [r for r in records if lo <= r["score"] < hi]
        title_band = f"[{lo}, {hi})" if hi <= 100 else "[80, 100]"
        for rank, label in ((None, ""), (1, " 榜首"), (3, " 前三")):
            distribution.append((title_band + label, summarize([r for r in block if not rank or r["rank"] <= rank])))
    examples = []
    for ex in summary["examples"]:
        if ex["key"] == key:
            status = "触发" if ex["matched"] else "未触发"
            examples.append(f"- {ex['name']} {ex['code']}，{ex['values']['a_date']} 至 {ex['day']}，"
                            f"{status}。{ex['detail']}")
    extra = ("两板间全部日线的最低和最高价都要在区间内。A、B 不计入整理天数，B 为 A 后首个收盘封板。"
             if key == JIUYANG else
             "同一交易日出现多个合格起点取最近的 A。A、B 不计整理天数，B 也要守住 A 低点。"
             "若先触及后回落，此后再次触及不再作为该 A 的信号。")
    if tag == "E2":
        extra += ("日振幅为最高价减最低价再除昨收，整理期取算术平均。上影是最高价超过开收较高值的部分，"
                  "下影是开收较低值超过最低价的部分。分别除昨收后独立计数，同一天可两侧都满足。")
    groups = [("全部", s), ("原榜首", s["first"]), ("原前三", s["top3"])] + by_year
    windows = [
        "## 60 个交易日最高价分布",
        "以 D+1 开盘模拟买入，买入日为第 1 个交易日，最高价除以买入价。分组每笔仅入一档。"
        "另给出首板收盘基准与可卖期第 2–60 日最高价。完整明细见[各年及排名分布](distribution.csv)。",
        _bands([(label, s, field) for field, label in _PHASES]
               + [(label, stats, "buckets") for label, stats in groups[1:]]),
        "## 第 60 日收益与达到 2 倍的比例",
        "下表和分数表的命中指第 1–60 日最高价至少达到买入价的 2 倍。可卖期从第 2 日开始。"
        "净收益取第 60 日收盘相对买价涨幅，扣 0.10 个百分点。"
        "超额扣除沪深 300 同期涨幅。净 P10 为逐笔净收益的第 10 百分位。",
    ] if stepped else [
        "## 触达与收益",
        "D 收盘确认后在下一交易日开盘尝试买入。至入场后一个自然月同日，最高价达到 A 收盘的两倍算命中。"
        "可卖期从入场后一个交易日算起。净收益取截至到期日最后一个交易日收盘相对入场价涨幅，扣 0.10 个百分点。"
        "超额扣除沪深 300 同期涨幅。净 P10 为逐笔净收益的第 10 百分位。",
    ]
    sections = [
        f"# Tiger {tag} · {title}",
        f"[总报告](README.md) · {baseline} · [逐笔]({prefix}signals.csv) · "
        f"[汇总与参数]({prefix}summary.json) · [单因子实验](sweeps.md)",
        f"批次 `{summary['run']}`，{summary['start']} 至 {summary['end']}。{history}",
        "## 筛选与强度",
        summary["notes"][key] + extra,
        f"强度分为 {summary['scores'][key]}。{summary['score_note']}仅用信号日及以前数据。",
        *windows,
        _performance(groups),
        f"不可买 {s['blocked']} 笔，待开盘或未到期 {s['pending']} 笔（提前触及 {s['early']} 笔），"
        f"入场后区间缺口 {s['gaps']} 笔。完整样本触达率的 Wilson 95% 区间为 {_ci(s['wins'], s['n'])}。"
        "同日、同股与重叠持有期之间存在相关性，区间按独立样本近似。",
        "## 分数段与原始排名",
        "先按信号日全体候选排位，再分段、检验可买和是否到期。空组显示破折号。"
        "少于 30 个有效信号日的结果仅供个案核对，分数未校准为概率。",
        *([_bands([(label, stats, "buckets") for label, stats in distribution])] if stepped else []),
        _performance(distribution),
        "## 指定样本核验",
        "\n".join(examples),
        "## 运算参数",
        "以下为本次回测中的实际参数。可选筛选器的 `null` 表示停用，权重 0 表示不计分。"
        "字段释义见汇总文件的 `labels`。",
        "```json\n" + json.dumps(summary["params"][tag], indent=2, ensure_ascii=False) + "\n```",
    ]
    return "\n\n".join(sections) + "\n"


def _sweeps(destination, curves):
    stepped = "J3" in curves
    j = "J3" if stepped else "J2"
    sections = [
        f"# Tiger {j} 与 E2 单因子实验",
        f"[总报告](README.md) · [{j} 默认条件]({j}.md) · [E2 默认条件](E2.md) · "
        "[各年全组、榜首、前三完整数据](sweeps.csv)",
        "每条曲线只改动对应版本参数字典中的一个字段，★ 为默认值。每个点都重新搜索起点与触发点、"
        "按该点的全体信号独立排序。名次在次日能否买入之前确定。合计和分年均按信号日归属。"
        "所有实验都用了同一段行情，请保留未参与调参的后续样本做验证。",
        "触达率以成熟笔数为分母，目标为 A 收盘价的两倍。正收益率和净收益均按入场开盘至满一个自然月的最后交易日收盘计算。"
        "超额为净收益减同期沪深 300。表中榜首、前三展示命中笔数 / 成熟笔数。",
        "停用最短天数时保留至少一个中间交易日。停用单边影线长度时取消两侧天数筛选，影线分计零。"
        "调整首日收涨条件时使用严格大于，突破线仍按 A 高点，目标仍按 A 收盘。"
        "调整突破幅度会同时改变入场时点及目标相对入场价的距离。评分权重单独变化时其余权重固定，不重新归一化。",
    ]
    if stepped:
        sections[3] = ("六档依次为 ≤1、(1, 1.2)、[1.2, 1.5)、[1.5, 2)、[2, 3)、≥3，最高价以次日开盘买价为基准。"
                       "表中每档为笔数。命中为第 1–60 日最高价达到买价的 2 倍及以上，正收益率按第 60 日收盘扣费计算。"
                       "超额为净收益减同期沪深 300。榜首、前三为命中笔数 / 成熟笔数。")
        sections[4] = ("停用最短天数时保留至少一个中间交易日。停用单边影线长度时取消两侧天数筛选，影线分计零。"
                       "首日收涨条件取严格大于，突破线仍按 A 高点，入场基准为触发后次日开盘。"
                       "评分权重单独变化时其余权重固定，不重新归一化。")
    metrics = ("signals", "stocks", "days", "valid_days", "bought", "blocked", "gaps", "pending", "early",
               "n", "wins", "win", "sellable", "sellable_win", "returns", "positive_rate", "mean", "median",
               "tail", "excess")
    if stepped:
        metrics += ("a_wins", "a_win", "a_sellable", "a_sellable_win")
    bucket_cols = [f"{field}_{i}" for field, _ in _PHASES for i in range(6)] if stepped else []
    with (destination / "sweeps.csv").open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["version", "factor", "label", "value", "point", "is_base", "year", "rank", *metrics, *bucket_cols])
        for tag, lines in curves.items():
            sections.append(f"## {tag} · {_HISTORY[tag][0]}")
            for line in lines:
                sections.append(f"### {tag} · {line['label']} · `{line['factor']}`")
                table = ["| 取值 | 信号 | 命中 / 成熟 | 触达率 | 正收益率 | 平均净收益 | 净中位 | 净 P10 | 平均超额 | 榜首 | 前三 |",
                         "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
                if stepped:
                    table[0] += " 六档笔数 |"
                    table[1] += "---:|"
                for p in line["points"]:
                    label = p["label"] + (" ★" if p["is_base"] else "")
                    values = [_pct(p[k]) for k in ("win", "positive_rate", "mean", "median", "tail", "excess")]
                    ranks = [f"{p[k]['wins']} / {p[k]['n']}" for k in ("first", "top3")]
                    table.append(f"| {label} | {p['signals']} | {p['wins']} / {p['n']} | "
                                 + " | ".join(values + ranks) + " |")
                    if stepped:
                        table[-1] += " " + " / ".join(map(str, p["buckets"])) + " |"
                    for year, data in {"all": p, **p["years"]}.items():
                        for rank in ("all", "first", "top3"):
                            subset = data if rank == "all" else data[rank]
                            bins = [n for field, _ in _PHASES for n in subset[field]] if stepped else []
                            writer.writerow([tag, line["factor"], line["label"], json.dumps(p["value"], ensure_ascii=False),
                                             p["label"], p["is_base"], year, rank, *(subset[k] for k in metrics), *bins])
                sections.append("\n".join(table))
    (destination / "sweeps.md").write_text("\n\n".join(sections) + "\n")


def export(source: Path, destination: Path):
    destination.mkdir(parents=True, exist_ok=True)
    paired = (source / "sweeps.json").exists()
    if paired:
        _sweeps(destination, json.loads((source / "sweeps.json").read_text()))
    snapshots = []
    for prefix in (["", "baseline_"] if paired else [""]):
        summary = json.loads((source / (prefix + "summary.json")).read_text())
        rows = json.loads((source / (prefix + "rows.json")).read_text())
        _archive(destination, summary, rows, prefix, paired)
        snapshots.append(summary)
        for key, tag in summary["versions"].items():
            if prefix and tag == snapshots[0]["versions"][key]:
                continue
            content = _paired_version(summary, rows, key, prefix) if paired else _version(summary, rows, key)
            (destination / (tag + ".md")).write_text(content)
    if snapshots[0].get("horizon"):
        _distribution_csv(destination, snapshots)
