# A 股量化研究目录 · 2026-12-16

- [主题逐仓索引](topic.md) 覆盖 [GitHub a-stock](https://github.com/topics/a-stock) 这次可见的 77 仓。数字是去重数。
- [主题外补检](extended.md) 另有 120 仓，来自 A股量化、a-share 和网页检索，以及上一轮对照。共 197 个条目，192 份 README 有内容，5 条未能读取且名称无关。完整[指纹台账](snapshot.csv)记录页码和 SHA256。
- [重点代码与网页精读](readings.md) 给出代码入口、偏差和实验判断。[研究结果](../../research/astra-20261216/README.md) 与 [策略总表](../../strategies/README.md) 为下一步入口。

## 覆盖边界

[默认分页](https://github.com/topics/a-stock?page=1) 返回 20、20、20、17、0 张可见卡片。[更新时间排序](https://github.com/topics/a-stock?s=updated&o=desc) 返回 19、20、20、18、0。两组并集仍 77。页面宣称 78。[搜索接口](https://api.github.com/search/repositories?q=topic%3Aa-stock&per_page=100) 默认报 76 返回 75，[含分支](https://api.github.com/search/repositories?q=topic%3Aa-stock+fork%3Atrue&per_page=100) 报 78 返回 77。另查 Python 分页 20、20、19、1 张，未新增。另以星数升序和分支数降序补检，各自仍是同一批 77 项。网页搜索的旧快照还命中了 [zzhahn/a_stock_level2_data](https://github.com/zzhahn/a_stock_level2_data)，检索时项目已标 a-share，在主题外索引收录。当前没有足够证据确认它就是第 78 项。仓库改变标签、改名、搜索索引刷新均会导致未来结果变化。主题外以两组 ≥50 星补检（68 与 47 条）和人工补充为主，不宣称穷尽无标签、私有或被隐藏的仓库。

复查使用 `python -m script.data.catalog_sources`，默认复用 cache/sources，换快照前请另存旧目录及公开行情包。只读取说明和源码，不安装或运行第三方仓库。逐仓筛查表示已经阅读说明、判断是否值得追踪，深入研究的项目另列，重复分支只算一个思路。
