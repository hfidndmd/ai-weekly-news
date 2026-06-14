"""
RSS 源抓取器
使用 feedparser 解析各类 RSS/Atom 源，返回统一的 NewsItem 数据结构。
"""

import re
import logging
from time import mktime
from datetime import datetime, timezone, timedelta
from typing import Optional
from dataclasses import dataclass

import feedparser

logger = logging.getLogger(__name__)


@dataclass
class NewsItem:
    """统一的资讯数据结构，所有 Fetcher 都返回此格式"""
    title: str                          # 标题
    url: str                            # 链接
    source: str                         # 来源名称
    category: str                       # 分类：industry/research/opensource/community/media
    language: str                       # 语言：en/zh
    published: Optional[datetime]       # 发布时间
    summary: str = ""                   # 摘要（截断到 200 字符）
    score: float = 0.0                  # 热度分数，用于排序（0-1）


class RSSFetcher:
    """从 RSS/Atom 源抓取资讯"""

    def __init__(self, sources: list, lookback_days: int = 7):
        """
        Args:
            sources: config.yaml 中配置的 RSS 源列表
            lookback_days: 只保留最近 N 天的内容
        """
        self.sources = sources
        self.lookback_days = lookback_days
        self.cutoff_date = datetime.now(timezone.utc) - timedelta(days=lookback_days)

    def fetch_all(self) -> list[NewsItem]:
        """遍历所有配置的 RSS 源，逐个抓取并汇总"""
        all_items = []
        for source in self.sources:
            try:
                items = self._fetch_single(source)
                all_items.extend(items)
                logger.info(f"  ✓ RSS [{source['name']}]: 获取到 {len(items)} 条")
            except Exception as e:
                # ⚠️ 单个源失败不中断整体流程
                logger.warning(f"  ✗ RSS [{source['name']}]: 抓取失败 - {e}")
        return all_items

    def _fetch_single(self, source: dict) -> list[NewsItem]:
        """抓取单个 RSS 源，解析并过滤"""
        feed = feedparser.parse(
            source["url"],
            request_headers={"User-Agent": "AI-Weekly-News-Bot/1.0"}
        )

        # 部分源可能返回 bozo（格式不规范），但仍可能有有效 entries
        if feed.bozo and not feed.entries:
            raise Exception(f"Feed 解析失败: {feed.bozo_exception}")

        items = []
        for entry in feed.entries:
            # 尝试解析发布时间
            published = self._parse_date(entry)

            # 过滤掉超出时间范围的旧内容
            if published and published < self.cutoff_date:
                continue

            # 构建统一的 NewsItem 对象
            item = NewsItem(
                title=self._clean_text(entry.get("title", "无标题")),
                url=entry.get("link", ""),
                source=source["name"],
                category=source.get("category", "other"),
                language=source.get("language", "en"),
                published=published,
                summary=self._extract_summary(entry),
                score=self._calculate_score(entry, published),
            )
            items.append(item)

        return items

    # ───────────────────── 辅助方法 ─────────────────────

    def _parse_date(self, entry) -> Optional[datetime]:
        """解析发布时间，兼容 feedparser 的多种时间格式"""
        for field in ["published_parsed", "updated_parsed", "created_parsed"]:
            time_struct = entry.get(field)
            if time_struct:
                try:
                    dt = datetime.fromtimestamp(mktime(time_struct), tz=timezone.utc)
                    return dt
                except (TypeError, ValueError, OverflowError):
                    continue
        return None

    def _extract_summary(self, entry) -> str:
        """提取摘要并截断到 200 字符"""
        summary = entry.get("summary", "") or entry.get("description", "")
        # 去除 HTML 标签
        clean = re.sub(r"<[^>]+>", "", summary)
        clean = re.sub(r"\s+", " ", clean).strip()
        if len(clean) > 200:
            clean = clean[:200] + "..."
        return clean

    def _calculate_score(self, entry, published: Optional[datetime]) -> float:
        """
        计算热度分数。
        采用指数衰减策略：越新的内容分数越高。
        """
        if not published:
            return 0.5  # 无时间信息给默认分数
        now = datetime.now(timezone.utc)
        hours_ago = (now - published).total_seconds() / 3600
        max_hours = self.lookback_days * 24
        # 线性衰减：24 小时前 ≈ 0.86，7 天前 ≈ 0
        score = max(0, 1.0 - (hours_ago / max_hours))
        return round(score, 3)

    @staticmethod
    def _clean_text(text: str) -> str:
        """清理文本：去除 HTML 标签和多余空白"""
        text = re.sub(r"<[^>]+>", "", text)
        text = re.sub(r"\s+", " ", text).strip()
        return text
