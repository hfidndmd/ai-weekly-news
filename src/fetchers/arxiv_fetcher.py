"""
arXiv 论文抓取器
通过 arXiv API 获取最新 AI/ML 相关论文。
API 文档：https://info.arxiv.org/help/api/index.html
"""

import logging
import urllib.request
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta
from typing import Optional

from .rss_fetcher import NewsItem

logger = logging.getLogger(__name__)

# arXiv API 地址
ARXIV_API_BASE = "http://export.arxiv.org/api/query"

# XML 命名空间（用于解析响应）
ATOM_NS = "http://www.w3.org/2005/Atom"
ARXIV_NS = "http://arxiv.org/schemas/atom"


class ArxivFetcher:
    """从 arXiv 获取最新 AI 论文"""

    def __init__(self, config: dict, lookback_days: int = 7):
        """
        Args:
            config: config.yaml 中 arxiv 段的配置
            lookback_days: 只保留最近 N 天的内容
        """
        self.categories = config.get("categories", ["cs.AI", "cs.LG"])
        self.max_results = config.get("max_results", 10)
        self.sort_by = config.get("sort_by", "submittedDate")
        self.lookback_days = lookback_days

    def fetch_all(self) -> list[NewsItem]:
        """遍历所有配置的 arXiv 分类，逐个抓取并汇总"""
        all_items = []
        for category in self.categories:
            try:
                items = self._fetch_category(category)
                all_items.extend(items)
                logger.info(f"  ✓ arXiv [{category}]: 获取到 {len(items)} 篇")
            except Exception as e:
                # ⚠️ 单个分类失败不中断整体流程
                logger.warning(f"  ✗ arXiv [{category}]: 抓取失败 - {e}")
        return all_items

    def _fetch_category(self, category: str) -> list[NewsItem]:
        """抓取单个 arXiv 分类的最新论文"""
        # 构建查询 URL
        query = f"cat:{category}"
        params = urllib.parse.urlencode({
            "search_query": query,
            "start": 0,
            "max_results": self.max_results,
            "sortBy": self.sort_by,
            "sortOrder": "descending",
        })
        url = f"{ARXIV_API_BASE}?{params}"

        # 发送请求（arXiv 可能较慢，给 30 秒超时）
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "AI-Weekly-News-Bot/1.0"}
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            xml_data = resp.read().decode("utf-8")

        return self._parse_response(xml_data, category)

    def _parse_response(self, xml_data: str, category: str) -> list[NewsItem]:
        """解析 arXiv 的 Atom XML 响应"""
        ns = {"atom": ATOM_NS, "arxiv": ARXIV_NS}
        root = ET.fromstring(xml_data)

        items = []
        cutoff = datetime.now(timezone.utc) - timedelta(days=self.lookback_days)

        for entry in root.findall("atom:entry", ns):
            # ── 解析标题 ──
            title_elem = entry.find("atom:title", ns)
            title_text = (
                title_elem.text.strip().replace("\n", " ")
                if title_elem is not None and title_elem.text
                else "无标题"
            )

            # ── 解析链接（优先取 HTML 链接） ──
            link = ""
            for link_elem in entry.findall("atom:link", ns):
                if link_elem.get("type") == "text/html":
                    link = link_elem.get("href", "")
                    break
            if not link:
                id_elem = entry.find("atom:id", ns)
                link = id_elem.text if id_elem is not None else ""

            # ── 解析发布时间 ──
            published_elem = entry.find("atom:published", ns)
            published = self._parse_datetime(
                published_elem.text if published_elem is not None else ""
            )

            # 时间过滤
            if published and published < cutoff:
                continue

            # ── 解析摘要 ──
            summary_elem = entry.find("atom:summary", ns)
            summary = ""
            if summary_elem is not None and summary_elem.text:
                summary = summary_elem.text.strip().replace("\n", " ")
                if len(summary) > 200:
                    summary = summary[:200] + "..."

            # ── 解析作者（最多显示 3 位） ──
            authors = []
            author_elems = entry.findall("atom:author", ns)
            for author in author_elems[:3]:
                name = author.find("atom:name", ns)
                if name is not None:
                    authors.append(name.text)
            if authors:
                author_str = ", ".join(authors)
                if len(author_elems) > 3:
                    author_str += " et al."
                summary = f"[{author_str}] {summary}"

            # ── 构建统一数据结构 ──
            item = NewsItem(
                title=title_text,
                url=link,
                source=f"arXiv [{category}]",
                category="research",
                language="en",
                published=published,
                summary=summary,
                score=0.70,  # 论文给固定中等分数，靠时间和标题质量排序
            )
            items.append(item)

        return items

    @staticmethod
    def _parse_datetime(date_str: str) -> Optional[datetime]:
        """
        解析 ISO 8601 格式的时间字符串。
        例如: "2024-01-15T10:30:00Z" → datetime 对象
        """
        if not date_str:
            return None
        try:
            # Python 3.11+ 支持 Z 后缀
            date_str = date_str.replace("Z", "+00:00")
            return datetime.fromisoformat(date_str)
        except (ValueError, TypeError):
            return None
