# 竞价、分钟覆盖与导入验证

2026-12-24 收盘后 · 仓库基线 `bef0ab6` · [返回选型结论](market-tools.md)

本页使用本机已有数据和合成记录。没有调用付费接口。统计用于衡量新数据源的增量价值，不能由此推断某家的覆盖率或策略收益。

## 开盘前的量和首笔代理量有多大差别

从 [竞价任务](../../../scripts/daily/run_weak_auction.py) 归档的 `auction_open` 取出 09:25 至 09:30 前、成交量为正的主板 `snapshot`。按证券代码和交易日，左连接本地 `auction` 中腾讯 `day/query` 的 09:30 记录。按本仓约定以手为单位直接对比，不对缺失值补零。

| 日期 | 盘前快照 | 有 09:30 对照 | 两者数值相等 |
|---|---:|---:|---:|
| 12-16 | 140 | 140 | 140 |
| 12-18 | 97 | 97 | 97 |
| 12-21 | 83 | 0 | 0 |
| 12-22 | 32 | 0 | 0 |
| 12-23 | 142 | 0 | 0 |
| 合计 | 494 | 237 | 237 |

**目前没有证据说明这 237 条代理量存在数值偏差。** 两个接口同属腾讯，仅涉及两个配对日，样本来自预筛池。12 月 18 日还发生过[前序日线过期](../../reviews/2026-12-21/README.md)，该日只比较量值。其余 257 条无本地同日对照，不能算作不一致。近期代理库止于 12 月 18 日，早盘任务直接请求近几天记录，库内缺行不能证明当时请求失败。12 月 24 日任务在 09:30 后采样，不在盘前快照内。

需要第三方验证两件事。其一，同一撮合事件的数据是否一致。其二，结果能否在决策截止前到达。即使量相同，09:30 才看到的值也不能提前用于 09:25。历史回补只能做事后研究。现有策略在 09:30 前用盘前量作分子，历史分母仍是首笔代理均量，至少要求最近两天有效。若改为全历史撮合量，须新建研究版本并同时替换分子和分母。

## 哪些股票缺分钟记录

| 2026-12-24 本地校验 | 数量 | 解释 |
|---|---:|---|
| 主板策略池 | 3,193 | 使用缓存名录复现项目过滤，含名称排除条件 |
| 有当日日线 | 3,178 | 策略池的 99.53% |
| 当日近期分钟库满足基本长度要求 | 2,681 | 限策略池，至少 230 根，全部首尾标签为 09:31 和 15:00 |
| 同时有日线和当日分钟窗口 | 2,679 | 占有日线样本的 84.30%，另有 2 只仅满足分钟条件 |
| 有日线、没有合格当日分钟记录 | **499** | 优先向候选源查询这些股票，单独核实停牌、稀疏成交和采集缺失 |
| 有日线且连续三个交易日分钟窗口通过 | 2,583 | 12 月 22–24 日，占有当日日线样本的 81.28% |

分钟库 2,681 只中，1,891 只有 238 根，其余 790 只有 230–237 根。全部没有 09:30、14:58、14:59 这三个时间标签。要先核实区间起止、集合竞价并入哪根和零成交处理，不能直接认定丢了三分钟成交。窗口通过只表示 [concat_window](../../../src/analysis/strategies/offensive_intraday/signal.py) 的输入检查通过，还要检验连续时钟、量价、股本、涨幅等条件才能入选。

当日日志中 `bars 有效响应 3197` 使用采集范围，含不同于策略池的代码，且返回其他日期也可能计为有效。[采集循环](../../../scripts/data/sync_observations.py) 先判断响应是否非空，[写入函数](../../../src/data/observations.py) 再逐日筛长度与尾时。建议同时记录请求成功数、目标日入库数、策略池交集、三日连续合格数。新来源的价值用 **499 只中新增通过的股票数** 和两源冲突数衡量，不能直接相减两个接口的返回行数。

## 复查本地样本

从分析仓根目录运行，读本地名录和行情，通过内存替换名录请求，数据库只读。缓存会补录，旧日线会滚动离开窗口。以上数字是检查时的快照，未来再次运行须记录复核日期。

```python
import json, sqlite3, zlib
from collections import Counter
from pathlib import Path
from unittest.mock import patch
from config.stock_universe import get_strategy_stocks, symbol_for_code
from src.data.history_fetcher import local_history
from src.data.observations import minute_series
from src.analysis.strategies.offensive_intraday.signal import concat_window

day = '2026-12-24'
listing = json.loads(Path('cache/a_share_list.json').read_text())
with patch('config.stock_universe._fetch_a_share_online', return_value=listing):
    pool = {x['code'] for x in get_strategy_stocks(['main_board'], as_dataframe=False)}
daily = {c for c in pool if (h := local_history(symbol_for_code(c), 800)) and day in h.dates}
db = sqlite3.connect('file:cache/observations.sqlite3?mode=ro', uri=True)
for x in db.execute("""
    SELECT day, COUNT(*), COUNT(volume),
           SUM(CASE WHEN hands=volume THEN 1 ELSE 0 END)
    FROM auction_open LEFT JOIN auction USING (code,day)
    WHERE source='snapshot' AND clock>='092500' AND clock<'093000'
      AND hands>0 AND substr(code,1,2) IN ('60','00')
      AND day BETWEEN '2026-12-16' AND '2026-12-24'
    GROUP BY day ORDER BY day
"""):
    print(x)
rows = {c: json.loads(zlib.decompress(b))['times'] for c,b in db.execute(
    'SELECT code,body FROM bars WHERE day=? AND n>=230', (day,)) if c in pool}
missing = daily - rows.keys()
print(len(pool), len(daily), len(rows), len(daily & rows.keys()), len(missing))
print(Counter((t[0],t[-1]) for t in rows.values()), Counter(map(len,rows.values())))
print({m:sum(m in t for t in rows.values()) for m in ('0930','0931','1458','1459','1500')})

calendar = local_history('sh000300', 800).dates
end = calendar.index(day) + 1
window = calendar[end-3:end]
usable = Counter()
for code in daily:
    bars = minute_series(db, code, day, 3)
    for n in (1, 3):
        if concat_window(bars, window[-n:])[0] is not None:
            usable[n] += 1
print(window, usable)
db.close()
```

## 现有竞价入口能复用到哪一步

以下合成数据测试只写内存库。12,300 股和 123 手经[现有导入器](../../../scripts/data/import_open_auction.py)归一为一条，冲突单位被拒绝，09:30 代理表保持空。合成样本只验证转换和冲突检查，不证明任一厂商的实际量纲。

```python
from pathlib import Path
from scripts.data.import_open_auction import ingest
from src.data.observations import database

with database(Path(':memory:')) as db:
    assert db.execute('PRAGMA database_list').fetchone()[2] == ''
    rows = [dict(ts_code='600000.SH',trade_date='20261216',vol='12300')]
    ingest(db, rows, 'shares')
    ingest(db, [dict(rows[0],vol='123')], 'hands')
    assert db.execute('SELECT clock,hands,source FROM auction_open').fetchall() == [
        ('092500', 123.0, 'verified')]
    assert db.execute('SELECT count(*) FROM auction').fetchone()[0] == 0
    try:
        ingest(db, rows, 'hands')
    except ValueError as exc:
        assert '已归档数据冲突' in str(exc)
    else:
        raise AssertionError('应拒绝同一代码同日的冲突记录')
```

**不能将第三方原始数据直接送到这个入口。** 现入口将时刻统一写成 `092500`、来源统一写成 `verified`，两家同股同日会共用一个键。试验时先独立保留提供者、交易所、原始代码、交易日、撮合事件时间、接收时间、采集批次、单位、原值、转换值和核验状态。历史接口的首次可用时间未知时留空。确认量纲与字段含义后，再导出 `ts_code,trade_date,vol` 做隔离验证，只有最终裁定的一份可进入核实表。导入本身不会改变线上弱转强取数路径。
