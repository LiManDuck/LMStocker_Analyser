# 定向增发事件

[总表](../../README.md) · [查询代码](../../../../src/analysis/strategies/ref_sequoia/private_placement.py) · [来源](https://github.com/sngyai/Sequoia-X)

## 变化历史

从 Sequoia-X 参考项目中单列发行事件。按发行方式过滤，取今天向前七个自然日到今天的发行日期，倒序、代码去重。当前只展示沪深主板。日期新旧是展示顺序，没有连续形态分。

发行日与市场首次得知的时刻可能不同。旧接口失败也可能返回空列表。未取得公告时钟和完整历史前只保留手动观察，因此没有实跑收益或评分档位。
