"""三年主板 Tiger 研究，保留所有触发、不可买入、未成熟与完整样本。"""
import argparse
from bisect import bisect_left, bisect_right
from collections import Counter
from datetime import date
import json
from pathlib import Path
import sys
import tempfile

import numpy as np

from config.stock_universe import get_strategy_stocks, is_main_board_code, symbol_for_code
from front.study import pack
from src.analysis.factor_report import write_json
from src.analysis.tiger import (
    JIUYANG, EMEI, NOTES, SCORES, SCORE_NOTE, VERSIONS, _anchor, _features, _snapshot,
    find_signals, limit_flags,
)
from src.analysis.tiger_study import observe, rank_rows, totals
from src.data.history_fetcher import StockHistory, local_history
from src.data.minute_archive import DAILY_SOURCE
from src.data.observations import CACHE
from sync_study_history import prepend


EXAMPLES = (
    ("002242", JIUYANG, "2026-07-27", "2026-09-11"),
    ("002242", JIUYANG, "2026-09-11", "2026-09-28"),
    ("000888", EMEI, "2026-10-27", "2026-11-11"),
)


def describe_example(h, code, key, name, start, day, flags, matched):
    a, b = h.dates.index(start), h.dates.index(day)
    products, ratio, _ = _anchor(h, a)
    v = _features(h, a, b, products, flags.exact)
    v["trigger_price"] = v["b_close"] if key == JIUYANG else round(v["a_high"] * 1.1, 8)
    header = f"A 量为前 60 日均量 {ratio:.6f} 倍，两日间有 {b-a-1} 个交易日。"
    if key == JIUYANG:
        text = (f"整理期区间 {v['min_low']:.2f} 至 {v['max_high']:.2f}，"
                f"允许 {v['a_low']*.96:.4f} 至 {v['a_high']*1.04:.4f}。")
        if ratio <= 1.5:
            text += "量比未严格超过 1.5。"
        if b-a-1 < 10:
            text += "排除 A、B 当天后不足 10 日。"
        if v["max_high"] > v["a_high"] * 1.04:
            text += "盘中最高价超过未取整上沿。"
    else:
        text = (f"A 低点 {v['a_low']:.2f}，期间最低 {v['min_low']:.2f}。"
                f"触发价 {v['trigger_price']:.2f}，当日最高 {v['b_high']:.2f}。"
                "按首次触及规则处理，不等上影线后再次突破。")
    return dict(code=code, key=key, version=VERSIONS[key], name=name, day=day, values=v,
                matched=matched, detail=header + text)


def historical_names():
    """名称仅用于展示，退市样本采用历史快照中最后可见名称。"""
    path = CACHE / "sources/raw.tar"
    if not path.exists():
        return {}
    from scripts.prepare_history import tables
    if (CACHE / "study_lib/pyarrow").exists():
        sys.path.append(str(CACHE / "study_lib"))
    try:
        _, frame = next(tables(path, r"raw/industry_snapshots/(industry_monthly)\.parquet"))
    except (ImportError, StopIteration):
        return {}
    names = frame.sort_values("snapshot_date").drop_duplicates("code", keep="last")
    return {c[-6:]: n for c, n in zip(names.code, names.code_name)
            if c.startswith(("sh.60", "sz.00")) and isinstance(n, str)}


def extend(code, h, dates, bars):
    """只向当前前复权价格以前补预热。历史面板以交叠收盘等比例缩放，禁止无锚拼接。"""
    if bars is None:
        return h, "current_only"
    valid = ((bars[:, 5] >= 2) & (bars[:, 4] > 0) & (bars[:, 3] > 0))
    pos = np.flatnonzero(valid)
    if not len(pos):
        return h, "current_only"
    old_days = [dates[i] for i in pos]
    prices = bars[pos, :5].astype(float)
    if h:
        i = bisect_left(old_days, h.dates[0])
        if not i:
            return h, "current_only"
        first = dict(zip(h.dates[:20], h.closes[:20]))
        ratios = [first[d]/prices[j, 3] for j, d in enumerate(old_days[i:i+20], i) if d in first]
        if len(ratios) < 3 or any(abs(r / ratios[0] - 1) > .001 for r in ratios[:3]):
            return h, "rejected_overlap"
        factor = ratios[0]
        prices = prices[:i]
        old_days = old_days[:i]
        kind = "extended"
    else:
        raw = _snapshot(code)
        if raw is None:
            return None, "no_price"
        ix = {int(d.replace("-", "")): j for j, d in enumerate(old_days)}
        anchor = next((r for r in reversed(raw) if int(r[0]) in ix and r[4] > 0), None)
        if anchor is None:
            return None, "no_price"
        factor = anchor[4] / prices[ix[int(anchor[0])], 3]
        kind = "historical_only"
    prices[:, :4] *= factor
    prices[:, 4] /= 100  # 历史源为股，当前日线为手。
    data = dict(zip(("opens", "highs", "lows", "closes", "volumes"), prices.T))
    if h:
        old_days.extend(h.dates)
        data = {k: np.r_[v, getattr(h, k)] for k, v in data.items()}
    return StockHistory(code=code, dates=old_days, **data), kind


def run(out):
    benchmark = local_history("sh000300")
    if not benchmark or len(benchmark) < 730:
        raise ValueError("沪深 300 日历不足，请先同步 800 日日线")
    end = benchmark.dates[-1]
    asof = date.fromisoformat(end)
    boundary = f"{asof.year - 3:04d}" + end[4:]
    with np.load(CACHE / "pit.npz", allow_pickle=False) as source:
        if str(source["digest"]) != DAILY_SOURCE:
            raise ValueError("历史面板与未复权价格指纹不一致")
        frozen_dates = source["dates"].tolist()
        # 预热向前再取约两年。长历史用于首个信号的回看，不将预热期计入结果。
        cut = bisect_left(frozen_dates, str(asof.year - 4) + "-01-01")
        frozen_dates = frozen_dates[cut:]
        lookup = {c: i for i, c in enumerate(source["codes"].tolist())}
        panel = source["panel"][cut:].copy()
    dates = frozen_dates[:bisect_left(frozen_dates, benchmark.dates[0])] + benchmark.dates
    overlap = set(benchmark.dates).intersection(frozen_dates)
    if not overlap or dates != sorted(set(dates)) or dates[0] >= boundary:
        raise ValueError("基准日历不足三年")
    market = {d: i for i, d in enumerate(dates)}
    start = dates[bisect_right(dates, boundary)]
    names = historical_names()
    current = {r["code"]: r["name"] for r in get_strategy_stocks(as_dataframe=False)}
    names.update(current)
    relevant = np.any(panel[bisect_right(frozen_dates, boundary):, :, 5] > 0, axis=0)
    codes = sorted(set(current) | {c for c, j in lookup.items() if relevant[j] and is_main_board_code(c)})
    rows, examples = [], []
    counts = Counter()
    for n, code in enumerate(codes, 1):
        current_h = local_history(symbol_for_code(code)) if code in current else None
        if current_h and current_h.dates[-1] > end:
            raise ValueError("基准早于个股数据，请先同步基准")
        if current_h and current_h.dates[-1] == end:
            counts["current_asof"] += 1
        old = panel[:, lookup[code]] if code in lookup else None
        # 优先使用同源扩展日线，首尾相接前校验至少三个交叠日的收盘。
        h = prepend(symbol_for_code(code), current_h) if current_h else None
        if h is not None and h is not current_h:
            mode = "tencent_extended"
        else:
            h, mode = extend(code, current_h, frozen_dates, old)
        counts[mode] += 1
        if not h or h.dates[-1] < start:
            continue
        counts["quoted"] += 1
        if len(h) < 63:
            counts["short_history"] += 1
            continue
        counts["tested"] += 1
        if bisect_left(h.dates, start) >= 161:
            counts["prewarmed"] += 1
        name = names.get(code) or "历史标的"
        flags = limit_flags(code, h)
        member_rows = []
        for key in VERSIONS:
            signals = find_signals(key, code, h, market, limits=flags)
            member_rows.extend(observe(key, s, name, h, flags, dates, market)
                               for s in signals if start <= s.signal_date <= end)
        rows.extend(member_rows)
        if member_rows:
            counts["signals_stocks"] += 1
            if code not in current:
                counts["historical_signals_stocks"] += 1
        anchors = [r["values"]["a_date"] for r in member_rows]
        for sample, key, a, d in EXAMPLES:
            if sample == code and a in h.dates and d in h.dates:
                matched = any(r["day"] == d and r["key"] == key and r["values"]["a_date"] == a
                              for r in member_rows)
                examples.append(describe_example(h, code, key, name, a, d, flags, matched))
                anchors.append(a)
        if anchors:
            first = max(0, h.dates.index(min(anchors)) - 60)
            pack(out / "quotes" / (code + ".bin"), [h.dates[first:]] +
                 [np.asarray(field[first:]).tolist() for field in
                  (h.opens, h.highs, h.lows, h.closes, h.volumes)])
        if n % 500 == 0:
            print(n, "主板标的，累计触发", len(rows), flush=True)
    if counts["current_asof"] < .9 * len(current):
        raise ValueError("当前主板名单日线覆盖低于 90%")
    rank_rows(rows)
    result = dict(run=out.name, start=start, end=end, universe=len(codes), stocks=counts["tested"],
                  current=len(current), coverage=dict(counts), versions=VERSIONS, notes=NOTES,
                  scores=SCORES, score_note=SCORE_NOTE, totals=totals(rows),
                  years={year: totals([r for r in rows if r["day"].startswith(year)])
                         for year in sorted({d[:4] for d in dates if d >= start}, reverse=True)},
                  examples=sorted(examples, key=lambda x: x["day"]))
    write_json(out / "rows.json", rows)
    write_json(out / "summary.json", result)
    return result, rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", default="tiger-" + date.today().strftime("%Y%m%d"), help="新的冻结研究批次名")
    parser.add_argument("--report-only", action="store_true", help="仅读取已有冻结批次生成文档，不再回测")
    args = parser.parse_args()
    if not args.run.startswith("tiger-") or Path(args.run).name != args.run:
        raise ValueError("批次名应为 tiger-日期")
    target = CACHE / "studies" / args.run
    target.parent.mkdir(exist_ok=True, parents=True)
    if args.report_only:
        from src.analysis.tiger_report import export
        export(target, Path("docs/research") / args.run)
        return
    if target.exists():
        raise FileExistsError(f"{target} 已冻结，请指定新的 --run")
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        stage = Path(tmp) / args.run
        result, rows = run(stage)
        stage.rename(target)
    print(target, json.dumps(result["totals"], ensure_ascii=False))


if __name__ == "__main__":
    main()
