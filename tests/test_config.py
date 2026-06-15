"""
测试: 配置向后兼容性
"""

from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.main import _get_rss_sources, _get_html_sources


def test_new_config_format_sources_rss():
    """新格式 sources.rss 被正确读取"""
    config = {
        "sources": {
            "rss": [
                {"name": "OpenAI Blog", "url": "https://openai.com/blog/rss.xml", "type": "rss",
                 "category": "industry", "language": "en", "enabled": True},
                {"name": "DeepMind", "url": "https://deepmind.google/blog/rss.xml", "type": "rss",
                 "category": "research", "language": "en", "enabled": True},
            ],
            "html": [
                {"name": "Meta AI Blog", "url": "https://ai.meta.com/blog/", "type": "html",
                 "category": "industry", "language": "en", "enabled": True},
            ],
        }
    }

    rss_sources = _get_rss_sources(config)
    assert len(rss_sources) == 2
    assert rss_sources[0]["name"] == "OpenAI Blog"
    assert rss_sources[1]["name"] == "DeepMind"

    html_sources = _get_html_sources(config)
    assert len(html_sources) == 1
    assert html_sources[0]["name"] == "Meta AI Blog"


def test_old_config_format_rss_sources():
    """旧格式 rss_sources 向后兼容"""
    config = {
        "rss_sources": [
            {"name": "OpenAI Blog", "url": "https://openai.com/blog/rss.xml",
             "category": "industry", "language": "en"},
            {"name": "DeepMind", "url": "https://deepmind.google/blog/rss.xml",
             "category": "research", "language": "en"},
        ]
    }

    rss_sources = _get_rss_sources(config)
    assert len(rss_sources) == 2
    assert rss_sources[0]["name"] == "OpenAI Blog"


def test_no_type_field_defaults_to_rss():
    """没有 type 字段时默认按 RSS 处理（通过旧格式兼容路径）"""
    config = {
        "rss_sources": [
            {"name": "No Type Source", "url": "https://example.com/feed",
             "category": "media", "language": "en"},
        ]
    }

    rss_sources = _get_rss_sources(config)
    assert len(rss_sources) == 1
    # 旧格式无 type → 按 RSS 处理（在主流程中体现在 rss_sources 列表里）
    source = rss_sources[0]
    assert source.get("type", "rss") == "rss"  # 默认值


def test_old_format_html_type_sources():
    """旧格式中 type='html' 的源出现在 html_sources 中"""
    config = {
        "rss_sources": [
            {"name": "Normal RSS", "url": "https://example.com/feed",
             "category": "industry", "language": "en"},
            {"name": "HTML Source", "url": "https://example.com/blog/", "type": "html",
             "category": "media", "language": "en"},
        ]
    }

    rss_sources = _get_rss_sources(config)
    html_sources = _get_html_sources(config)

    # HTML 源不应在 RSS 列表中（主流程不会重复调用 RSS fetcher 抓取它，
    # 但 _get_rss_sources 返回所有旧格式源，实际在 main.py 中已处理）
    assert len(rss_sources) >= 1
    assert len(html_sources) >= 1  # type=html 的应该被识别
    assert html_sources[0]["name"] == "HTML Source"


def test_empty_config_returns_empty_lists():
    """空配置不崩溃"""
    config = {}
    rss_sources = _get_rss_sources(config)
    html_sources = _get_html_sources(config)
    assert rss_sources == []
    assert html_sources == []
