"""
测试: HTML 页面抓取器
"""

from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.fetchers.html_fetcher import HTMLFetcher


SIMPLE_HTML = """<!DOCTYPE html>
<html>
<head><title>Test Blog</title></head>
<body>
<header>
  <nav><a href="/">Home</a></nav>
</header>
<main>
  <article>
    <h2><a href="/blog/first-post" aria-label="First Blog Post Title">Read more</a></h2>
    <p>Summary of first post</p>
  </article>
  <article>
    <h2><a href="/blog/second-post">Second Blog Post</a></h2>
  </article>
  <article>
    <h2><a href="/blog/third-post">Third Post Title Here</a></h2>
  </article>
</main>
<footer>
  <a href="/page/2">Next</a>
  <a href="https://twitter.com/share">Share</a>
</footer>
</body>
</html>"""


def test_html_fetcher_extracts_article_links():
    """HTMLFetcher 能从简单 HTML 中抽取文章链接"""
    fetcher = HTMLFetcher(lookback_days=30)
    source = {
        "name": "Test Blog",
        "url": "https://example.com/blog/",
        "category": "industry",
        "language": "en",
    }

    # 用内部方法直接测试抽取逻辑
    items = fetcher._extract_items(SIMPLE_HTML, "https://example.com", "Test Blog", "industry", "en")

    assert len(items) >= 2, f"Expected at least 2 items, got {len(items)}"

    # 第一篇文章应该用 aria-label 作为标题
    titles = [item.title for item in items]
    assert "First Blog Post Title" in titles, f"Titles: {titles}"


def test_html_fetcher_excludes_navigation_links():
    """HTMLFetcher 排除导航和分页链接"""
    fetcher = HTMLFetcher(lookback_days=30)
    items = fetcher._extract_items(SIMPLE_HTML, "https://example.com", "Test Blog", "industry", "en")

    urls = [item.url for item in items]
    # 不应包含分页链接
    for bad_pattern in ["/page/2", "/category/", "/tag/", "twitter.com"]:
        for url in urls:
            assert bad_pattern not in url, f"Found excluded pattern '{bad_pattern}' in URL: {url}"


def test_html_fetcher_urls_are_absolute():
    """HTMLFetcher 输出的 URL 都是绝对路径"""
    fetcher = HTMLFetcher(lookback_days=30)
    items = fetcher._extract_items(SIMPLE_HTML, "https://example.com", "Test Blog", "industry", "en")

    for item in items:
        assert item.url.startswith("https://"), f"URL is not absolute: {item.url}"


def test_html_fetcher_items_have_required_fields():
    """HTMLFetcher 输出的 NewsItem 包含所有必要字段"""
    fetcher = HTMLFetcher(lookback_days=30)
    items = fetcher._extract_items(SIMPLE_HTML, "https://example.com", "Test Blog", "industry", "en")

    for item in items:
        assert item.title, "Title should not be empty"
        assert item.url, "URL should not be empty"
        assert item.source == "Test Blog"
        assert item.category == "industry"
        assert item.language == "en"
        assert item.score < 0.6, "HTML scraped items should have lower score"


def test_html_fetcher_empty_html_returns_empty():
    """空 HTML 不崩溃，返回空列表"""
    fetcher = HTMLFetcher(lookback_days=30)
    items = fetcher._extract_items("<html></html>", "https://example.com", "Test", "other", "en")
    assert items == []


def test_html_fetcher_deduplicates_urls():
    """重复 URL 被正确去重"""
    html_with_dup = """<html><body>
    <a href="/blog/same-post">Link 1</a>
    <a href="/blog/same-post">Link 2 (same)</a>
    <a href="/blog/different-post">Different</a>
    </body></html>"""
    fetcher = HTMLFetcher(lookback_days=30)
    items = fetcher._extract_items(html_with_dup, "https://example.com", "Test", "other", "en")

    urls = [item.url for item in items]
    # same-post 应该只出现一次
    assert urls.count("https://example.com/blog/same-post") == 1


def test_html_fetcher_fetch_method_graceful_failure():
    """fetch() 方法在无效 URL 时不抛异常"""
    fetcher = HTMLFetcher(lookback_days=7)
    source = {
        "name": "Bad Source",
        "url": "https://invalid.example.com/nonexistent",
        "category": "other",
        "language": "en",
    }
    items = fetcher.fetch(source)
    assert items == []  # 应该返回空列表，不抛异常
