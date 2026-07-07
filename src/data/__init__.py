# 容错导入：data_fetcher 依赖 akshare，但 history_fetcher 等子模块只用 aiohttp。
# 用 try/except 避免 akshare 缺失时拖累整个 src.data 包的导入。
try:
    from .data_fetcher import StockDataFetcher
    __all__ = ['StockDataFetcher']
except ImportError:
    __all__ = []
