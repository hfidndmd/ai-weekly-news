"""
资讯处理器
负责去重、过滤无效内容、按分类分组、组内排序。
"""

import re
import logging
from .fetchers.rss_fetcher import NewsItem

logger = logging.getLogger(__name__)


class NewsProcessor:
    """对抓取到的原始资讯进行后处理"""

    def __init__(self, dedup_by: str = "title"):
        """
        Args:
            dedup_by: 去重依据，可选 "title"（按标题相似度）或 "url"（按链接）
        """
        self.dedup_by = dedup_by

    def process(self, items: list[NewsItem]) -> dict[str, list[NewsItem]]:
        """
        处理流水线：
          去重 → 过滤无效内容 → 按分类分组 → 组内按热度排序
        返回 {分类显示名: [NewsItem, ...]} 的字典
        """
        logger.info(f"开始处理 {len(items)} 条原始资讯")

        # ── 第一步：去重 ──
        items = self._deduplicate(items)
        logger.info(f"  去重后剩余 {len(items)} 条")

        # ── 第二步：过滤无效内容 ──
        items = self._filter_invalid(items)
        logger.info(f"  过滤后剩余 {len(items)} 条")

        # ── 第三步：按分类分组并排序 ──
        grouped = self._group_and_sort(items)

        for category, category_items in grouped.items():
            logger.info(f"  [{category}]: {len(category_items)} 条")

        return grouped

    def _deduplicate(self, items: list[NewsItem]) -> list[NewsItem]:
        """
        去重逻辑：
        - 如果 dedup_by="url"：标准化 URL 后精确匹配
        - 如果 dedup_by="title"：标准化标题后精确匹配
        """
        seen = set()
        unique_items = []

        for item in items:
            if self.dedup_by == "url":
                key = self._normalize_url(item.url)
            else:
                key = self._normalize_title(item.title)

            if key and key not in seen:
                seen.add(key)
                unique_items.append(item)

        return unique_items

    def _filter_invalid(self, items: list[NewsItem]) -> list[NewsItem]:
        """过滤掉无效或低质量的内容"""
        valid = []
        for item in items:
            # 跳过空标题或占位标题
            if not item.title or item.title == "无标题":
                continue
            # 跳过空链接
            if not item.url:
                continue
            # 跳过标题过短的内容（可能是垃圾/测试内容）
            if len(item.title) < 5:
                continue
            valid.append(item)
        return valid

    def _group_and_sort(self, items: list[NewsItem]) -> dict[str, list[NewsItem]]:
        """
        按分类分组，组内按热度分数降序排列。
        返回的字典按照预定义的分类顺序排列键。
        """
        # 分类键 → 显示名映射（带 emoji 图标）
        category_order = {
            "industry": "🏢 行业动态",
            "research": "📄 前沿研究",
            "opensource": "🔧 开源项目",
            "community": "💬 社区热议",
            "media": "📰 媒体报道",
            "other": "📋 其他资讯",
        }

        # 按显示名聚合
        grouped: dict[str, list[NewsItem]] = {}
        for item in items:
            display_name = category_order.get(item.category, f"📋 {item.category}")
            if display_name not in grouped:
                grouped[display_name] = []
            grouped[display_name].append(item)

        # 每组内按热度分数降序排列
        for category in grouped:
            grouped[category].sort(key=lambda x: x.score, reverse=True)

        # 按照预定义的分类顺序输出（保持 UI 稳定）
        ordered: dict[str, list[NewsItem]] = {}
        for cat_key, display_name in category_order.items():
            if display_name in grouped:
                ordered[display_name] = grouped[display_name]

        return ordered

    # ───────────────────── 静态工具方法 ─────────────────────

    @staticmethod
    def _normalize_title(title: str) -> str:
        """
        标准化标题用于去重比较：
        - 转小写
        - 去除标点符号
        - 合并多余空白
        这样可以匹配仅大小写/标点不同的重复标题
        """
        title = title.lower().strip()
        title = re.sub(r"[^\w\s]", "", title)
        title = re.sub(r"\s+", " ", title)
        return title

    @staticmethod
    def _normalize_url(url: str) -> str:
        """
        标准化 URL 用于去重：
        - 转小写
        - 去掉尾部斜杠
        - 去掉常见追踪参数（utm_source, ref 等）
        """
        url = url.lower().strip()
        url = url.rstrip("/")
        for param_prefix in ["?utm_", "&utm_", "?ref=", "&ref="]:
            idx = url.find(param_prefix)
            if idx > 0:
                url = url[:idx]
        return url
