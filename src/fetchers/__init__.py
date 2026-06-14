# src/fetchers/__init__.py
# 数据抓取模块 - 统一导出所有 Fetcher
from .rss_fetcher import RSSFetcher, NewsItem
from .hackernews_fetcher import HackerNewsFetcher
from .arxiv_fetcher import ArxivFetcher

__all__ = ["RSSFetcher", "HackerNewsFetcher", "ArxivFetcher", "NewsItem"]
