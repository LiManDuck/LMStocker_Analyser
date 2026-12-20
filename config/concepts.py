"""项目题材字典。按完整标签匹配，原始供应商成员记录不变。"""
from collections import Counter
import json
from pathlib import Path
import re

CATALOG = json.loads(Path(__file__).with_suffix('.json').read_text())
VERSION = CATALOG['version']
GROUPS = CATALOG['groups']
EXCLUDED = frozenset(CATALOG['excluded'])
PARENT = {}
for parent, members in GROUPS.items():
    for tag in members:
        if tag in PARENT or tag in EXCLUDED:
            raise ValueError(f'细分概念重复或与剔除项冲突 {tag}')
        PARENT[tag] = parent
FINE = frozenset(PARENT).union(CATALOG['fine_only'])
if EXCLUDED & FINE:
    raise ValueError('概念同时出现在保留与排除清单')

# 独立行情指数与资金榜名称来自其他源，不强制使用个股成员清单。
RANK = re.compile(r'热(门)?股|人气榜|热门榜|热度榜|龙虎榜|涨幅榜|金股|^昨日')


def market_topic(name):
    text = (name or '').strip()
    return bool(text and text not in EXCLUDED and not RANK.search(text))


def classify(info):
    fine = {tag.strip() for tag in info.get('concepts') or ()} & FINE
    sources = fine | {(info.get('industry') or '').strip()}
    topics = {PARENT[tag] for tag in sources if tag in PARENT}
    return {**info, 'concepts': sorted(fine), 'topics': sorted(topics)}


def classify_boards(boards):
    return {code: classify(info) for code, info in boards.items()}


def pending(boards):
    """未知项默认不参与聚合，输出出现的股票数供人工审核。"""
    result = Counter()
    for info in boards.values():
        result.update({t.strip() for t in info.get('concepts') or () if t.strip()} - FINE - EXCLUDED)
    return result


if __name__ == '__main__':
    from src.data.observations import board_map, database
    with database() as db:
        raw = board_map(db, '9999-12-31')
    print(VERSION, len(GROUPS), '个上位概念', len(FINE), '个细分标签', len(EXCLUDED), '项剔除')
    print('待审核', pending(raw).most_common())
