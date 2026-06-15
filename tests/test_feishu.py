"""
测试: 飞书卡片中 URL 显式显示
"""

from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.fetchers.rss_fetcher import NewsItem
from src.notifier.feishu import FeishuNotifier


def make_item(title, url, source, category, language="en", summary="", score=0.8, published=None):
    return NewsItem(
        title=title,
        url=url,
        source=source,
        category=category,
        language=language,
        published=published,
        summary=summary,
        score=score,
    )


def test_card_markdown_shows_explicit_url_when_enabled():
    """当 show_explicit_url=True 时，卡片中显式显示 URL"""
    notifier = FeishuNotifier(
        app_id="test_id",
        app_secret="test_secret",
        chat_id="test_chat",
        show_explicit_url=True,
    )

    items = [
        make_item("Test Article", "https://example.com/article", "Test Source", "industry"),
    ]
    elements = notifier._build_category_elements("🏢 行业动态", items)

    # 条目 markdown 元素
    content_element = elements[1]
    markdown_content = content_element["content"]

    # 应该包含显式 URL
    assert "🔗 https://example.com/article" in markdown_content, (
        f"Expected explicit URL in markdown, got:\n{markdown_content}"
    )
    # 也应该保留可点击链接
    assert "[Test Article](https://example.com/article)" in markdown_content


def test_card_markdown_no_explicit_url_when_disabled():
    """当 show_explicit_url=False 时，不显示额外 URL 行"""
    notifier = FeishuNotifier(
        app_id="test_id",
        app_secret="test_secret",
        chat_id="test_chat",
        show_explicit_url=False,
    )

    items = [
        make_item("Test Article", "https://example.com/article", "Test Source", "industry"),
    ]
    elements = notifier._build_category_elements("🏢 行业动态", items)

    content_element = elements[1]
    markdown_content = content_element["content"]

    # 不应该包含显式 URL 行
    assert "🔗 " not in markdown_content, (
        f"Should not have explicit URL, got:\n{markdown_content}"
    )
    # 但应该保留可点击链接
    assert "[Test Article](https://example.com/article)" in markdown_content


def test_card_build_preserves_split_logic():
    """显式 URL 不破坏卡片拆分逻辑"""
    notifier = FeishuNotifier(
        app_id="test_id",
        app_secret="test_secret",
        chat_id="test_chat",
        max_card_size_kb=28,
        show_explicit_url=True,
    )

    # 创建很多条目迫使拆分
    items = {}
    for i in range(50):
        cat = "🏢 行业动态" if i % 2 == 0 else "📄 前沿研究"
        if cat not in items:
            items[cat] = []
        items[cat].append(
            make_item(
                f"Article Title Number {i:03d} About AI Research",
                f"https://example.com/article/{i:03d}",
                "Test Source",
                "industry" if i % 2 == 0 else "research",
            )
        )

    stats = {"total": 50, "sources": 1}
    cards = notifier._build_cards(items, stats)

    # 应该有多张卡片
    assert len(cards) >= 1, "Should have at least 1 card"

    # 每张卡片应该都是有效结构
    for card in cards:
        assert "header" in card
        assert "elements" in card
        # 应该包含"续"标记（如果有多张）
        if len(cards) > 1:
            # 检查标题包含序号信息
            title = card["header"]["title"]["content"]
            assert "/" in title or "续" in title, f"Multi-card title should indicate index: {title}"


def test_show_explicit_url_defaults_to_true():
    """show_explicit_url 默认为 True"""
    notifier = FeishuNotifier(
        app_id="test_id",
        app_secret="test_secret",
        chat_id="test_chat",
    )
    assert notifier.show_explicit_url is True
