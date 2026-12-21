"""下载公开主题卡片与 README 到忽略目录，供人工审阅。不会运行被研究项目的程序。"""
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from scripts import ROOT

import requests
from bs4 import BeautifulSoup

CACHE = ROOT / "cache" / "sources"
TOPIC = "https://github.com/topics/a-stock"
ADDITIONAL = [
    "quantjuzi/reversal", "quantskills/skill-rotation-radar", "laozdao/dao-quant-research",
    "yueshu0317/a-share-quant-research", "guoyaohua/limit-up-sniper", "XiyiRao/a-share-quant-research",
    "simonlin1212/a-stock-data", "hugo2046/QuantsPlaybook", "noblechang/a-share-data",
    "Kevinhuang287/a-share-auction-collector", "HonestQuantTech/hqdata", "tiantianlaolao/astock-data-toolkit",
    "DR-EUPHORIA/quant", "Yanyan-0523/QuantDataHub",
    "microsoft/qlib", "quantopian/alphalens", "sngyai/Sequoia-X", "ling-0729/KHunter",
    "zengbin93/czsc", "akfamily/akshare", "ranaroussi/quantstats", "QUANTAXIS/QUANTAXIS",
    "ricequant/rqalpha", "mpquant/MyTT", "vnpy/vnpy",
    "ZhuLinsen/daily_stock_analysis", "zhouqinglong520/trading-mastery", "AIPMAndy/youzi-trading-skill",
    "yeh2017/QFO-Quant-Platform", "zhou343-de/stock-trader-ai",
]


def fetch(url, path, params=None):
    if path.exists():
        return path.read_text()
    for delay in (1, 3, 6):
        try:
            r = requests.get(url, params=params, timeout=(6, 18))
            if r.status_code == 404:
                return ""
            r.raise_for_status()
            text = r.content.decode("utf-8", errors="replace")
            path.write_text(text)
            return text
        except requests.RequestException:
            time.sleep(delay)
    return ""


def pages(order=""):
    params = {"s": "updated", "o": "desc"} if order else {}
    seen = {}
    for page in range(1, 101):
        text = fetch(TOPIC, CACHE / f"topic{order}-{page}.html", {**params, "page": page})
        if not text:
            raise RuntimeError(f"主题页 {page} 读取失败，不能认定为最后一页")
        html = BeautifulSoup(text, "html.parser")
        items = html.select("article h3 a:last-child")
        for item in items:
            name = item.get("href").strip("/")
            if re.fullmatch(r"[\w.-]+/[\w.-]+", name):
                seen.setdefault(name, []).append(page)
        count = re.search(r"Here are\s+([\d,]+)\s+public", " ".join(html.stripped_strings))
        print(page, len(items), len(seen), count[1] if count else "-", flush=True)
        if not items:
            break
        time.sleep(1.3)
    return seen


def readme(name):
    path = CACHE / (name.replace("/", "__") + ".md")
    for filename in ("README.md", "readme.md", "README.MD", "README.rst"):
        body = fetch(f"https://raw.githubusercontent.com/{name}/HEAD/{filename}", path)
        if body:
            return name, len(body)
    return name, 0


def collect():
    CACHE.mkdir(parents=True, exist_ok=True)
    seen = pages()
    alt = pages("-updated")
    names, extra = set(), set()
    for label, query in [("api","topic:a-stock"), ("forks","topic:a-stock fork:true"),
                         ("expanded","A股量化 stars:>=50"), ("share","topic:a-share stars:>=50")]:
        for page in range(1, 11):
            params = {"q": query, "per_page":100, "page":page}
            key = label if page == 1 else f"{label}-{page}"
            data = fetch("https://api.github.com/search/repositories", CACHE/f"{key}.json", params)
            if not data:
                raise RuntimeError(f"公开搜索接口不可用 {key}")
            api = json.loads(data)
            if api.get("incomplete_results"):
                raise RuntimeError(f"请重试搜索 {key}")
            target = names if label in ("api","forks") else extra
            target.update(i["full_name"] for i in api["items"])
            print(key, api["total_count"], len(api["items"]), flush=True)
            if api["total_count"] <= 100 * page:
                break
            time.sleep(6)
    topic = set(seen) | set(alt) | names
    with ThreadPoolExecutor(4) as pool:
        sizes = dict(pool.map(readme, sorted(set(ADDITIONAL) | topic | extra)))
    print("未找到说明", [k for k,v in sizes.items() if not v])
    (CACHE/"index.json").write_text(json.dumps({"pages":seen,"updated":alt,"api":sorted(names),
        "extra":sorted(extra), "sizes":sizes}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    import argparse
    argparse.ArgumentParser(description=__doc__).parse_args()
    collect()
