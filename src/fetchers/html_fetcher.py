"""
HTML 页面抓取器
==============
对没有 RSS/Atom feed 的博客/新闻网站，
直接从 HTML 页面中提取文章链接和标题。

使用标准库 urllib + html.parser，无额外依赖。
"""

import logging
import re
import urllib.request
import urllib.parse
from datetime import datetime, timezone, timedelta
from html.parser import HTMLParser
from typing import Optional

from .rss_fetcher import NewsItem

logger = logging.getLogger(__name__)


class _LinkExtractor(HTMLParser):
    """从 HTML 中提取所有 <a href> 链接及文本"""

    def __init__(self, base_url: str):
        super().__init__()
        self.base_url = base_url
        self.links: list[dict] = []  # [{href, text, aria_label}, ...]
        self._current_tag: Optional[str] = None
        self._current_attrs: list = []
        self._text_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]):
        self._current_tag = tag
        self._current_attrs = attrs
        if tag == "a":
            self._text_parts = []

    def handle_endtag(self, tag: str):
        if tag == "a":
            attrs_dict = dict(self._current_attrs)
            href = attrs_dict.get("href", "")
            text = "".join(self._text_parts).strip()
            aria_label = attrs_dict.get("aria-label", "")
            if href:
                self.links.append({
                    "href": href,
                    "text": text,
                    "aria_label": aria_label,
                })
            self._text_parts = []
        self._current_tag = None
        self._current_attrs = []

    def handle_data(self, data: str):
        if self._current_tag == "a":
            self._text_parts.append(data)


class HTMLFetcher:
    """从 HTML 博客/新闻列表页抓取文章链接"""

    def __init__(self, lookback_days: int = 7):
        """
        Args:
            lookback_days: 只保留最近 N 天的内容
        """
        self.lookback_days = lookback_days
        self.cutoff_date = datetime.now(timezone.utc) - timedelta(days=lookback_days)

    def fetch(self, source_config: dict) -> list[NewsItem]:
        """
        从单个 HTML 页面抓取文章列表。

        Args:
            source_config: config.yaml 中单个源的配置字典，
                           至少包含 name, url, category, language

        Returns:
            NewsItem 列表
        """
        source_name = source_config.get("name", "Unknown")
        source_url = source_config.get("url", "")
        category = source_config.get("category", "other")
        language = source_config.get("language", "en")

        if not source_url:
            logger.warning(f"  ✗ HTML [{source_name}]: 无有效 URL")
            return []

        try:
            html = self._fetch_html(source_url)
            items = self._extract_items(html, source_url, source_name, category, language)

            # 时间过滤（无发布时间则保留但降分）
            filtered = []
            for item in items:
                if item.published and item.published < self.cutoff_date:
                    continue
                filtered.append(item)

            logger.info(
                f"  ✓ HTML [{source_name}]: 提取 {len(filtered)} 条"
                f"（原始 {len(items)} 条，过滤 {len(items) - len(filtered)} 条）"
            )
            return filtered

        except Exception as e:
            logger.warning(f"  ✗ HTML [{source_name}]: 抓取失败 - {e}")
            return []

    def _fetch_html(self, url: str, timeout: int = 15) -> str:
        """
        请求 HTML 页面并返回解码后的文本。

        Raises:
            Exception: 网络请求失败或状态码非 200
        """
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "AI-Weekly-News-Bot/1.0"},
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            # 检查 Content-Type，如果是 XML 建议用 RSS 抓取
            content_type = resp.headers.get("Content-Type", "")
            raw = resp.read()

        # 尝试解码
        for encoding in ["utf-8", "gbk", "gb2312", "latin-1"]:
            try:
                return raw.decode(encoding)
            except (UnicodeDecodeError, LookupError):
                continue
        return raw.decode("utf-8", errors="ignore")

    def _extract_items(
        self,
        html: str,
        base_url: str,
        source_name: str,
        category: str,
        language: str,
    ) -> list[NewsItem]:
        """
        从 HTML 中提取文章条目。

        策略：
        1. 使用 HTMLParser 提取所有链接
        2. 按路径模式过滤（/blog/, /research/, /news/, /articles/ 等）
        3. 排除导航/社交/分页链接
        4. 按 URL 去重
        5. 标题优先取 aria-label，其次链接文本，再次从 URL 推断
        """
        parser = _LinkExtractor(base_url)
        parser.feed(html)

        # ── 过滤文章链接 ──
        article_paths = ["/blog/", "/research/", "/news/", "/articles/", "/article/",
                         "/posts/", "/post/", "/archives/", "/p/"]
        exclude_patterns = [
            r"/page/\d+", r"/category/", r"/tag/", r"/author/",
            r"/cdn-cgi/", r"#", r"javascript:", r"mailto:",
            r"twitter\.com", r"facebook\.com", r"linkedin\.com",
            r"/login", r"/signup", r"/subscribe", r"/search",
        ]

        candidates: list[dict] = []
        seen_urls: set[str] = set()

        for link in parser.links:
            href = link["href"].strip()

            # 跳过空链接和锚点
            if not href or href.startswith("#"):
                continue

            # 转为绝对 URL
            absolute_url = urllib.parse.urljoin(base_url, href)

            # 去重
            if absolute_url in seen_urls:
                continue
            seen_urls.add(absolute_url)

            # 排除非文章链接
            is_article = any(p in href for p in article_paths)
            if not is_article:
                continue

            skip = False
            for pat in exclude_patterns:
                if re.search(pat, href, re.IGNORECASE):
                    skip = True
                    break
            if skip:
                continue

            # 确定标题
            title = link.get("aria_label", "") or link.get("text", "")
            if not title or len(title) < 3:
                # 从 URL 最后一段推断标题
                path_parts = [p for p in href.rstrip("/").split("/") if p]
                if path_parts:
                    raw_title = path_parts[-1].replace("-", " ").replace("_", " ")
                    title = raw_title[:100]
            if not title:
                continue

            candidates.append({
                "title": title,
                "url": absolute_url,
            })

        # ── 限制数量，避免卡片过大 ──
        max_items = 20
        if len(candidates) > max_items:
            logger.info(
                f"    HTML [{source_name}]: 候选文章过多"
                f"（{len(candidates)} → 取前 {max_items}）"
            )
            candidates = candidates[:max_items]

        # ── 构建 NewsItem ──
        items: list[NewsItem] = []
        for c in candidates:
            item = NewsItem(
                title=self._clean_title(c["title"]),
                url=c["url"],
                source=source_name,
                category=category,
                language=language,
                published=None,  # HTML 抓取无法可靠获取时间
                summary="[published_unknown] 来自 HTML 页面抓取",
                score=0.40,  # 无时间信息，降低分数
            )
            items.append(item)

        return items

    @staticmethod
    def _clean_title(title: str) -> str:
        """清理标题文本"""
        title = re.sub(r"\s+", " ", title).strip()
        # 去除前后多余空白和换行
        return title
