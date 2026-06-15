"""
测试: Feed 健康检查脚本
"""

import json
import os
import tempfile
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scripts.check_feeds import check_feed, generate_report


SAMPLE_HTML = """<!DOCTYPE html>
<html>
<head><title>Test Blog</title></head>
<body>
<main>
  <article>
    <h2><a href="/blog/first-post">First Blog Post</a></h2>
  </article>
  <article>
    <h2><a href="/blog/second-post">Second Blog Post</a></h2>
  </article>
</main>
</body>
</html>"""


def test_check_feed_validates_html_source():
    """check_feed 能验证 HTML 源（mock 场景）"""
    source = {
        "name": "Test Blog",
        "url": "https://www.anthropic.com/research",
        "type": "html",
        "category": "research",
        "language": "en",
    }
    result = check_feed(source)

    # 基本结构
    assert "name" in result
    assert result["name"] == "Test Blog"
    assert "url" in result
    assert "parse_ok" in result
    assert "entry_count" in result
    assert "error" in result
    # HTML 源应该有建议操作
    assert "suggested_action" in result


def test_check_feed_handles_empty_url():
    """check_feed 处理空 URL"""
    source = {
        "name": "Empty URL",
        "url": "",
        "type": "rss",
    }
    result = check_feed(source)
    assert result["error"] == "empty_url"
    assert result["suggested_action"] == "update_feed_url"


def test_check_feed_returns_structured_result():
    """check_feed 返回结构化结果"""
    source = {
        "name": "Structured Test",
        "url": "https://example.com/feed.xml",
        "type": "rss",
    }
    result = check_feed(source)

    # 所有字段应该存在
    required_fields = ["name", "url", "type", "status_code", "content_type",
                       "parse_ok", "entry_count", "error", "suggested_action"]
    for field in required_fields:
        assert field in result, f"Missing field: {field}"


def test_generate_report_creates_valid_json():
    """generate_report 生成合法 JSON"""
    sources = [
        {"name": "Test RSS", "url": "https://example.com/feed.xml", "type": "rss",
         "category": "industry", "language": "en"},
        {"name": "Test HTML", "url": "https://example.com/blog/", "type": "html",
         "category": "media", "language": "en"},
    ]
    report = generate_report(sources)

    assert "checked_at" in report
    assert "total_feeds" in report
    assert "ok_count" in report
    assert "fail_count" in report
    assert "feeds" in report
    assert len(report["feeds"]) == 2

    # 验证可以序列化为 JSON
    json_str = json.dumps(report, ensure_ascii=False)
    parsed = json.loads(json_str)
    assert parsed["total_feeds"] == 2


def test_generate_report_empty_sources():
    """generate_report 处理空源列表"""
    report = generate_report([])
    assert report["total_feeds"] == 0
    assert report["feeds"] == []


def test_feed_health_report_json_format():
    """报告 JSON 格式符合文档规范"""
    source = {
        "name": "Anthropic Research",
        "url": "https://www.anthropic.com/research",
        "type": "html",
        "category": "research",
        "language": "en",
    }
    report = generate_report([source])

    json_str = json.dumps(report, ensure_ascii=False)
    data = json.loads(json_str)

    # 验证顶层字段
    assert "checked_at" in data
    assert data["checked_at"].endswith("Z")  # UTC

    feed = data["feeds"][0]
    assert feed["name"] == "Anthropic Research"
    assert "status_code" in feed
    assert "parse_ok" in feed
    assert "entry_count" in feed
    assert "error" in feed
