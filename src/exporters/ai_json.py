"""
AI 可读 JSON 导出模块
==============
将处理后的分组资讯导出为结构化 JSON 文件，
每条资讯显式包含 title / source / url，
确保后续 AI 处理时不会丢失链接。
"""

import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path

from ..fetchers.rss_fetcher import NewsItem

logger = logging.getLogger(__name__)

# ── 分类显示名 → 英文 key 映射 ──
CATEGORY_KEY_MAP = {
    "🏢 行业动态": "industry",
    "📄 前沿研究": "research",
    "🔧 开源项目": "opensource",
    "💬 社区热议": "community",
    "📰 媒体报道": "media",
    "📋 其他资讯": "other",
}


def export_ai_json(
    grouped_items: dict[str, list[NewsItem]],
    output_path: str = "dist/ai_weekly_news.json",
    week: str | None = None,
    period: str = "过去 7 天",
) -> str:
    """
    将分组资讯导出为 AI 可读的 JSON 文件。

    Args:
        grouped_items: NewsProcessor.process() 的输出，
                       {分类显示名: [NewsItem, ...]}
        output_path: 输出文件路径（相对于项目根目录）
        week: 周标识，如 "2026-W25"，为空则自动计算
        period: 统计周期描述

    Returns:
        输出文件的绝对路径
    """
    # ── 构建输出目录 ──
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    # ── 构建元数据 ──
    now_utc = datetime.now(timezone.utc)
    today_str = now_utc.strftime("%Y-%m-%d")

    if week is None:
        iso_week = now_utc.isocalendar()
        week = f"{iso_week[0]}-W{iso_week[1]:02d}"

    # 收集所有来源名
    source_names: set[str] = set()
    all_items: list[dict] = []
    idx = 0

    for cat_name, items in grouped_items.items():
        cat_key = CATEGORY_KEY_MAP.get(cat_name, "other")
        for item in items:
            idx += 1
            source_names.add(item.source)

            # 格式化发布时间
            if item.published:
                published_str = item.published.strftime("%Y-%m-%dT%H:%M:%SZ")
            else:
                published_str = None

            all_items.append({
                "id": f"S{idx:03d}",
                "category": cat_name,
                "category_key": cat_key,
                "title": item.title,
                "source": item.source,
                "url": item.url,
                "published_at": published_str,
                "language": item.language,
                "summary": item.summary,
                "score": item.score,
            })

    # ── 组装完整 JSON ──
    result = {
        "run_meta": {
            "week": week,
            "date": today_str,
            "generated_at": now_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "period": period,
            "total_count": len(all_items),
            "source_count": len(source_names),
        },
        "items": all_items,
    }

    # ── 写入文件 ──
    with open(out, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    logger.info(
        "✓ AI-readable JSON exported (%d items, %d sources) → %s",
        len(all_items), len(source_names), out,
    )

    return str(out.resolve())
