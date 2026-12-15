"""分数分组的前向行为复核。后续数据仅用于评估，不回写任何信号。"""
import csv
import json
import sqlite3
from collections import defaultdict
from pathlib import Path

import numpy as np

from .factor_report import load_prices, write_json
from .research_signals import PROB
from .strategies.conditional_strength import returns_and_scale


def conditional_follow(prices, rows, bounds):
    """同一未来交易日的沪深主板成功率作对照。逐个信号观察后 20 日。"""
    index = prices["index"][0]
    n = len(index)
    mr, scale = returns_and_scale(prices["index"][4])
    valid = np.isfinite(mr + scale)
    states = np.where(mr <= -.75*scale, 0, np.where(mr >= .75*scale, 2, 1))
    total, hits = np.zeros(n), np.zeros(n)
    stock_hits = {}
    for code, (dates, _, _, _, close, volume) in prices.items():
        if code == "index":
            continue
        aligned = np.full(n, np.nan)
        for day, i in dates.items():
            if day in index and volume[i] > 0:
                aligned[index[day]] = close[i]
        ret, sigma = returns_and_scale(aligned)
        mask = valid & np.isfinite(ret+sigma)
        success = np.choose(states, [ret > mr, ret > .25*sigma, ret >= .8*mr])
        total += mask
        hits += mask & success
        stock_hits[code] = np.where(mask, success.astype(float), np.nan)
    control = np.divide(hits, total, out=np.full(n, np.nan), where=total>0)
    results = {}
    for group in ("low", "high", "top"):
        outcome = defaultdict(list)
        for r in rows:
            if "20" not in r:
                continue
            if group == "top" and r["rank"] > 3:
                continue
            if group == "high" and r["score"] < bounds[1]:
                continue
            if group == "low" and r["score"] > bounds[0]:
                continue
            start = index[r["day"]]+1
            for i in range(start, start+20):
                v = stock_hits[r["code"]][i]
                if np.isfinite(v):
                    outcome[i].append(v)
        results[group] = []
        for state in range(3):
            days = [i for i in outcome if states[i] == state]
            if not days:
                results[group].append({"days":0})
                continue
            results[group].append(dict(days=len(days), observations=sum(len(outcome[i]) for i in days),
                rate=round(float(np.mean([np.mean(outcome[i]) for i in days]))*100, 2),
                market=round(float(control[days].mean())*100, 2)))
    return results


def monthly(rows):
    daily = defaultdict(list)
    for r in rows:
        if r["rank"] <= 3 and "5" in r:
            daily[r["day"]].append(r["5"][2])
    months = defaultdict(list)
    for d, returns in daily.items():
        months[d[:7]].append(np.mean(returns))
    return {m: dict(days=len(v), excess=round(float(np.mean(v)), 3)) for m,v in sorted(months.items())}


def audit(path: Path, root: Path, output: Path):
    output.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path)
    names = json.loads((root/"names.json").read_text())
    cases = {}
    settings = {}
    with (output/"versions.csv").open("w", encoding="utf-8-sig", newline="") as f:
        fields = ["strategy","version","selected","note","period","scope","horizon","signals",
                  "blocked","n","days","mean","median","excess","daily_excess","win",
                  "peak","trough","tail","hit","fail"]
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for summary in sorted(root.glob("*/summary.json")):
            info = json.loads(summary.read_text())
            key = info["strategy"]
            settings[key] = {k: info[k] for k in ("run", "start", "end", "digest", "periods",
                                                   "cost", "selected", "reason")}
            settings[key]["versions"] = [{k: val for k,val in v.items() if k not in ("years","periods")}
                                         for v in info["versions"]]
            for v in info["versions"]:
                for label, s in v["periods"].items():
                    if not s["signals"]:
                        continue
                    for scope in ("horizons","top"):
                        for h, stats in s[scope].items():
                            writer.writerow(dict(strategy=key, version=v["tag"], selected=v["tag"]==info["selected"],
                                note=v["note"], period=label, scope=scope, horizon=h,
                                signals=s["signals"], blocked=s["blocked"], **stats))
                if v["tag"] != info["selected"]:
                    continue
                rows = json.loads((summary.parent/(v["tag"]+"-2026.json")).read_text()) if "2026" in v["years"] else []
                high = [r for r in rows if r["rank"]<=3 and "5" in r and
                        (not v["bounds"] or r["score"] >= v["bounds"][1])]
                sample = sorted(high, key=lambda r: r["5"][2])
                examples = []
                if sample:
                    for r in (sample[0],sample[-1]):
                        details, = db.execute("SELECT details FROM signals WHERE strategy=? AND version=? AND day=? AND code=?",
                                              (key,v["tag"],r["day"],r["code"])).fetchone()
                        examples.append(dict(r, name=names[r["code"]], values=json.loads(details)))
                cases[key] = dict(tag=v["tag"], monthly=monthly(rows), examples=examples)
                if key==PROB and v["bounds"]:
                    cases[key]["behavior"] = conditional_follow(load_prices(db), rows, v["bounds"])
    write_json(output/"diagnostics.json", cases)
    write_json(output/"parameters.json", settings)
    db.close()

