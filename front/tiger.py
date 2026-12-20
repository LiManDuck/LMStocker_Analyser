"""把一次全量 Tiger 研究接到静态站，日更沿用已发布的冻结批次。"""
from collections import Counter
import gzip
import json
from pathlib import Path
import shutil

from config.stock_universe import is_main_board_code
from src.analysis.factor_report import write_json
from src.analysis.tiger_study import HORIZON, BUCKET_LABELS, bucket_index
from src.data.observations import CACHE
from .study import pack

KEYS = ('tiger_capture', 'tiger_strategy')


def validate_distribution(summary, rows):
    """检查完整 60 交易日、双分母、买入日与可卖期分档。"""
    if summary["horizon"] != HORIZON or summary.get("bucket_labels") != BUCKET_LABELS:
        raise ValueError("Tiger 观察长度或分档定义不一致")
    for row in rows:
        if row["mature"] != (row["win"] is not None):
            raise ValueError("Tiger 成熟标记与结果不一致")
        if row["mature"] and (row["bars"] != HORIZON or not row["end"] or row["last"] != row["end"]
                              or not row["start"] < row["sellable_peak_day"] <= row["last"]):
            raise ValueError("Tiger 完整样本的交易日数量或最高价日期不一致")
        for prefix in ("", "a_", "sellable_", "a_sellable_"):
            bucket = row[prefix + "bucket"]
            if not row["mature"]:
                if bucket is not None or row[prefix + "multiple"] is not None:
                    raise ValueError("Tiger 非完整样本不可分档")
                continue
            peak = row["sellable_peak" if "sellable" in prefix else "peak"]
            ratio = peak / (row["values"]["a_close"] if prefix.startswith("a_") else row["price"])
            if (abs(row[prefix + "multiple"] - ratio) > 1e-7 or bucket_index(ratio) != bucket
                    or row[prefix + "win"] != (bucket >= 4)):
                raise ValueError("Tiger 逐笔最高价与分档不一致")


def validate(summary, rows):
    """确保分支没有截取前十，且同日同股在合计只占一条。"""
    if "horizon" in summary:
        validate_distribution(summary, rows)
    keys = set()
    primary = Counter()
    for row in rows:
        key, code, day = row['key'], row['code'], row['day']
        if (key not in KEYS or not is_main_board_code(code)
                or row['version'] != summary['versions'][key]
                or not summary['start'] <= day <= summary['end']):
            raise ValueError(f'Tiger 信号不在研究范围 {key} {code} {day}')
        if (day, code, key) in keys:
            raise ValueError(f'Tiger 分支内重复信号 {key} {code} {day}')
        keys.add((day, code, key))
        primary[day, code] += int(row['primary'])
        if row.get('start') and row['start'] <= day:
            raise ValueError('Tiger 禁止信号日买入')
    if any(n != 1 for n in primary.values()):
        raise ValueError('Tiger 总表存在重复或漏计')
    for key in ('all', *KEYS):
        selected = [r for r in rows if (r['primary'] if key == 'all' else r['key'] == key)]
        for year, groups in [('', summary['totals']), *summary['years'].items()]:
            subset = [r for r in selected if r['day'].startswith(year)]
            actual = (len(subset), sum(r['win'] is not None for r in subset),
                      sum(r['win'] is True for r in subset))
            if "horizon" in summary:
                for prefix in ("", "a_", "sellable_", "a_sellable_"):
                    bins = Counter(r[prefix + "bucket"] for r in subset if r["mature"])
                    if [bins[i] for i in range(6)] != groups[key][prefix + "buckets"]:
                        raise ValueError(f'Tiger 分档与汇总不一致 {key} {year} {prefix}')
            if actual != tuple(groups[key][k] for k in ('signals','n','wins')):
                raise ValueError(f'Tiger 逐笔与汇总不一致 {key} {year} {actual}')


def validate_experiment(summary, base, sweeps):
    """同样本、同日期、同版本基线才能在页面中联动。"""
    if base.get('horizon') != summary.get('horizon'):
        raise ValueError('Tiger 对照与当前版观察长度不一致')
    if any(base[k] != summary[k] for k in ('start', 'end', 'universe', 'stocks')):
        raise ValueError('Tiger 对照组与新版本样本不一致')
    for key, tag in summary['versions'].items():
        if not sweeps.get(tag):
            raise ValueError(f'{tag} 无实验结果')
        for spec in sweeps[tag]:
            current = [p for p in spec['points'] if p['is_base']]
            if len(current) != 1 or any(current[0][k] != summary['totals'][key][k]
                                        for k in ('signals', 'n', 'wins')):
                raise ValueError(f"{tag} {spec['factor']} 基线不一致")
            for p in spec['points']:
                if "horizon" in summary:
                    for group in (p, *p["years"].values()):
                        for stat in (group, group["first"], group["top3"]):
                            for prefix in ("", "a_", "sellable_", "a_sellable_"):
                                counts = stat[prefix + "buckets"]
                                if len(counts) != 6 or sum(counts) != stat["n"]:
                                    raise ValueError(f"{tag} {spec['factor']} 分档与样本不一致")
                for k in ('signals', 'n', 'wins'):
                    if sum(group[k] for group in p['years'].values()) != p[k]:
                        raise ValueError(f"{tag} {spec['factor']} 年度合计不一致")


def validate_windows(path, events):
    """校验实际发布的价格序列，防止前端只能显示截短的首板窗口。"""
    dates = json.loads(gzip.decompress(path.read_bytes()))[0]
    at = {date: i for i, date in enumerate(dates)}
    for anchor, day in events:
        if at.get(anchor, -1) < 60 or at.get(day, -1) <= at[anchor]:
            raise ValueError(f'{path.name} 缺少首板前 60 日行情 {anchor} {day}')


def publish(data_root: Path, run: str, cache=CACHE):
    source = cache/'studies'/run
    dest = data_root/'studies'/run
    marker = dest/'summary.json'
    if marker.exists() and (dest/'rows.bin').exists():
        summary = json.loads(marker.read_text())
    elif (source/'summary.json').is_file():
        summary = json.loads((source/'summary.json').read_text())
        rows = json.loads((source/'rows.json').read_text())
        validate(summary, rows)
        records = rows + summary.get('examples', [])
        if (source/'baseline_summary.json').is_file():
            base = json.loads((source/'baseline_summary.json').read_text())
            base_rows = json.loads((source/'baseline_rows.json').read_text())
            sweeps = json.loads((source/'sweeps.json').read_text())
            validate(base, base_rows)
            validate_experiment(summary, base, sweeps)
            records.extend(base_rows + base.get('examples', []))
            summary['comparison'] = True
            pack(dest/'baseline_rows.bin', base_rows)
            pack(dest/'sweeps.bin', sweeps)
            write_json(dest/'baseline_summary.json', base)
        elif summary.get('params'):
            raise ValueError('缺少 Tiger 同样本对照组')
        codes = {}
        for r in records:
            codes.setdefault(r['code'], set()).add((r['values']['a_date'], r['day']))
        (dest/'quotes').mkdir(exist_ok=True, parents=True)
        for code in sorted(codes):
            if not is_main_board_code(code):
                raise ValueError('非法股票代码')
            name = code+'.bin'
            if summary.get('comparison'):
                validate_windows(source/'quotes'/name, codes[code])
            shutil.copyfile(source/'quotes'/name, dest/'quotes'/name)
        pack(dest/'rows.bin', rows)
        write_json(marker, summary)
    else:
        return None
    if summary.get('comparison'):
        for name in ('sweeps.bin','baseline_summary.json','baseline_rows.bin'):
            if not (dest/name).is_file():
                raise ValueError(f'Tiger 缺少发布分片 {name}')
    return {k: summary[k] for k in ('run','start','end','versions','totals','comparison','horizon','bucket_labels') if k in summary}
