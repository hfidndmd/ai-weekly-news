"""
RSS 源抓取器
使用 feedparser 解析各类 RSS/Atom 源，返回统一的 NewsItem 数据结构。

支持三种抓取策略（自动降级）：
  Strategy A: 标准 feedparser 解析
  Strategy B: XML 清洗后重试（处理格式不规范但内容完整的 XML）
  Strategy C: HTML fallback（对返回 HTML 的源）
"""

import re
import io
import logging
import urllib.request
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


# ───────────────────── XML 清洗工具 ─────────────────────


def clean_xml_content(content: bytes) -> bytes:
    """
    清洗 XML 内容中的非法字符，解决 feedparser 因控制字符
    或未转义特殊字符导致的解析失败。

    处理:
    - 移除 XML 不允许的控制字符（保留 \n \r \t）
    - 忽略无效 UTF-8 字节
    """
    text = content.decode("utf-8", errors="ignore")
    # 移除非法 XML 控制字符（除 \t \n \r 外，0x00-0x1F 为非法）
    text = "".join(
        ch for ch in text
        if ch in ("\n", "\r", "\t") or ord(ch) >= 32
    )
    return text.encode("utf-8")


def _is_xml_error(error_msg: str) -> bool:
    """判断 feedparser 错误是否是 XML 格式问题（可尝试清洗后重试）"""
    if not error_msg:
        return False
    msg_lower = str(error_msg).lower()
    xml_indicators = [
        "not well-formed",
        "invalid token",
        "mismatched tag",
        "xml",
        "not an xml media type",
        "syntax error",
        "unexpected",
        "unclosed",
        "parse error",
    ]
    return any(indicator in msg_lower for indicator in xml_indicators)


class RSSFetcher:
    """从 RSS/Atom 源抓取资讯"""

    def __init__(self, sources: list[dict], lookback_days: int = 7):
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
            if not source.get("enabled", True):
                logger.info(f"  - RSS [{source.get('name', 'Unknown')}]: 已禁用，跳过")
                continue
            try:
                items = self._fetch_single(source)
                all_items.extend(items)
                logger.info(f"  ✓ RSS [{source['name']}]: 获取到 {len(items)} 条")
            except Exception as e:
                # ⚠️ 单个源失败不中断整体流程
                logger.warning(f"  ✗ RSS [{source.get('name', 'Unknown')}]: 抓取失败 - {e}")
        return all_items

    def _fetch_single(self, source: dict) -> list[NewsItem]:
        """
        抓取单个 RSS 源，按策略链自动降级：
          Strategy A → 标准 feedparser 解析
          Strategy B → XML 清洗后重试
          Strategy C → 抛出异常，由调用方决定是否 HTML fallback
        """
        url = source["url"]
        name = source.get("name", url)

        # ── 先请求 URL，获取原始响应 ──
        raw_content = self._http_get(url)

        # ── Strategy A：标准 feedparser 解析 ──
        items = self._try_parse(raw_content, source, strategy="A")

        if items is not None:
            return items

        # ── Strategy B：XML 清洗后重试 ──
        logger.warning(
            f"  ⚠ RSS [{name}] Strategy A 失败，尝试 XML 清洗重试 (Strategy B)..."
        )
        cleaned = clean_xml_content(raw_content)
        items = self._try_parse(cleaned, source, strategy="B")

        if items is not None:
            logger.info(f"  ✓ RSS [{name}] XML 清洗后解析成功 (Strategy B)")
            return items

        # ── Strategy C：全部失败，抛出异常 ──
        raise Exception(
            f"RSS [{name}] 解析失败，Strategy A 和 Strategy B 均未成功"
        )

    def _try_parse(
        self,
        content: bytes,
        source: dict,
        strategy: str = "A",
    ) -> Optional[list[NewsItem]]:
        """
        尝试用 feedparser 解析内容。

        Strategy A: 从 URL 重新抓取并解析
        Strategy B: 从传入的清洗后内容解析

        Returns:
            NewsItem 列表（成功），或 None（需要降级）
        """
        name = source.get("name", source.get("url", ""))

        if strategy == "A":
            # Strategy A：让 feedparser 直接从 URL 抓取
            feed = feedparser.parse(
                source["url"],
                request_headers={"User-Agent": "AI-Weekly-News-Bot/1.0"},
            )
        else:
            # Strategy B：从清洗后的内容解析（避免再次网络请求）
            text = content.decode("utf-8", errors="ignore")
            fake_file = io.StringIO(text)
            feed = feedparser.parse(fake_file)

        # 若 feedparser 报告的 bozo 且无有效 entries，标记需要降级
        if feed.bozo and not feed.entries:
            error_msg = str(feed.bozo_exception) if feed.bozo_exception else ""
            if _is_xml_error(error_msg):
                logger.debug(
                    f"    RSS [{name}] Strategy {strategy}: "
                    f"XML 解析错误 - {error_msg[:120]}"
                )
                return None
            # 非 XML 错误的 bozo（如网络错误），也返回 None
            logger.debug(
                f"    RSS [{name}] Strategy {strategy}: "
                f"bozo error - {error_msg[:120]}"
            )
            return None

        # 即使 bozo=True，如果有 entries 也接受
        items = []
        for entry in feed.entries:
            published = self._parse_date(entry)

            # 过滤超出时间范围的旧内容
            if published and published < self.cutoff_date:
                continue

            item = NewsItem(
                title=self._clean_text(entry.get("title", "无标题")),
                url=entry.get("link", ""),
                source=name,
                category=source.get("category", "other"),
                language=source.get("language", "en"),
                published=published,
                summary=self._extract_summary(entry),
                score=self._calculate_score(entry, published),
            )
            items.append(item)

        return items

    @staticmethod
    def _http_get(url: str, timeout: int = 15) -> bytes:
        """
        发送 HTTP GET 请求，返回原始响应体。
        用于 Strategy B 清洗重试前保留原始内容。
        """
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "AI-Weekly-News-Bot/1.0"},
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read()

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
        采用线性衰减策略：越新的内容分数越高。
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
