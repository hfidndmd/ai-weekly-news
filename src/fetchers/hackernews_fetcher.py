"""
Hacker News API 抓取器
通过官方 Firebase API 获取 AI 相关的热门讨论帖子。
API 文档：https://github.com/HackerNews/API
"""

import json
import logging
import urllib.request
from datetime import datetime, timezone, timedelta
from typing import Optional, Any

from .rss_fetcher import NewsItem

logger = logging.getLogger(__name__)

# Hacker News 官方 API 地址
HN_API_BASE = "https://hacker-news.firebaseio.com/v0"


class HackerNewsFetcher:
    """从 Hacker News 抓取 AI 相关热门帖子"""

    def __init__(self, config: dict, lookback_days: int = 7):
        """
        Args:
            config: config.yaml 中 hackernews 段的配置
            lookback_days: 只保留最近 N 天的内容
        """
        self.keywords = [kw.lower() for kw in config.get("keywords", ["AI", "LLM", "GPT"])]
        self.min_score = config.get("min_score", 50)
        self.max_items = config.get("max_items", 15)
        self.lookback_days = lookback_days
        # 计算截止时间戳（Unix 秒）
        self.cutoff_timestamp = (
            datetime.now(timezone.utc) - timedelta(days=lookback_days)
        ).timestamp()

    def fetch_all(self) -> list[NewsItem]:
        """获取 AI 相关的热门讨论帖子"""
        try:
            # 获取 Top Stories（当前热门）
            top_ids = self._api_get(f"{HN_API_BASE}/topstories.json")
            if not top_ids:
                logger.warning("  HackerNews: 无法获取 top stories")
                return []

            # 同时获取 Best Stories 增加覆盖面
            best_ids = self._api_get(f"{HN_API_BASE}/beststories.json") or []

            # 合并去重，各取前 200 条
            all_ids = list(dict.fromkeys(top_ids[:200] + best_ids[:200]))

            ai_items = []
            checked = 0

            # 逐个检查帖子详情
            for item_id in all_ids:
                if len(ai_items) >= self.max_items:
                    # 已经收集够了
                    break

                item = self._api_get(f"{HN_API_BASE}/item/{item_id}.json")
                checked += 1

                # 只处理 story 类型，跳过评论、工作招聘等
                if not item or item.get("type") != "story":
                    continue

                # 时间过滤
                if item.get("time", 0) < self.cutoff_timestamp:
                    continue

                # 分数过滤
                if item.get("score", 0) < self.min_score:
                    continue

                # 标题关键词匹配
                title = item.get("title", "")
                if self._is_ai_related(title):
                    news_item = NewsItem(
                        title=title,
                        url=item.get("url", f"https://news.ycombinator.com/item?id={item_id}"),
                        source="Hacker News",
                        category="community",
                        language="en",
                        published=datetime.fromtimestamp(item["time"], tz=timezone.utc),
                        summary=(
                            f"Score: {item.get('score', 0)} | "
                            f"Comments: {item.get('descendants', 0)}"
                        ),
                        score=min(item.get("score", 0) / 500, 1.0),  # 归一化到 0-1
                    )
                    ai_items.append(news_item)

            logger.info(
                f"  ✓ HackerNews: 检查了 {checked} 条，"
                f"筛选出 {len(ai_items)} 条 AI 相关热门帖"
            )
            return ai_items

        except Exception as e:
            # ⚠️ 抓取失败不抛异常，返回空列表
            logger.warning(f"  ✗ HackerNews: 抓取失败 - {e}")
            return []

    def _is_ai_related(self, title: str) -> bool:
        """判断标题是否与 AI 关键词匹配（不区分大小写）"""
        title_lower = title.lower()
        return any(keyword.lower() in title_lower for keyword in self.keywords)

    @staticmethod
    def _api_get(url: str, timeout: int = 10) -> Optional[Any]:
        """
        发送 HTTP GET 请求并解析 JSON 响应。
        使用标准库 urllib，避免额外依赖。
        """
        try:
            req = urllib.request.Request(
                url,
                headers={"User-Agent": "AI-Weekly-News-Bot/1.0"}
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception:
            return None
