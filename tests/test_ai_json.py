"""
测试: AI 可读 JSON 导出模块
"""

import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.fetchers.rss_fetcher import NewsItem
from src.exporters.ai_json import export_ai_json, CATEGORY_KEY_MAP


def make_item(title, url, source, category, language="en", published=None, summary="", score=0.8):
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


def test_export_ai_json_outputs_valid_json():
    """export_ai_json() 输出合法 JSON，文件存在"""
    grouped = {
        "🏢 行业动态": [
            make_item("Test Article", "https://example.com/1", "Test Source", "industry"),
        ]
    }
    with tempfile.TemporaryDirectory() as tmpdir:
        out_path = os.path.join(tmpdir, "test_output.json")
        result = export_ai_json(grouped, output_path=out_path, week="2026-W25")

        assert os.path.exists(result)
        with open(result, "r", encoding="utf-8") as f:
            data = json.load(f)

        assert "run_meta" in data
        assert "items" in data
        assert data["run_meta"]["week"] == "2026-W25"
        assert data["run_meta"]["total_count"] == 1
        assert data["run_meta"]["source_count"] == 1


def test_export_ai_json_items_have_url():
    """JSON 中每条 item 都必须包含 url"""
    grouped = {
        "📄 前沿研究": [
            make_item("Paper A", "https://arxiv.org/abs/1234", "arXiv [cs.AI]", "research", score=0.7),
            make_item("Paper B", "https://arxiv.org/abs/5678", "arXiv [cs.LG]", "research", score=0.65),
        ],
        "🏢 行业动态": [
            make_item("News 1", "https://example.com/news1", "OpenAI Blog", "industry", score=0.9),
        ],
    }
    with tempfile.TemporaryDirectory() as tmpdir:
        out_path = os.path.join(tmpdir, "test_url.json")
        result = export_ai_json(grouped, output_path=out_path)

        with open(result, "r", encoding="utf-8") as f:
            data = json.load(f)

        assert len(data["items"]) == 3
        for item in data["items"]:
            assert "url" in item, f"Item {item.get('id')} missing 'url'"
            assert item["url"], f"Item {item.get('id')} has empty url"
            assert item["url"] != ""


def test_export_ai_json_items_have_ids():
    """JSON 中的 item ID 为 S001, S002 递增"""
    grouped = {
        "🏢 行业动态": [
            make_item("A", "https://a.com", "Src A", "industry"),
            make_item("B", "https://b.com", "Src B", "industry"),
        ],
    }
    with tempfile.TemporaryDirectory() as tmpdir:
        out_path = os.path.join(tmpdir, "test_id.json")
        result = export_ai_json(grouped, output_path=out_path)

        with open(result, "r", encoding="utf-8") as f:
            data = json.load(f)

        ids = [item["id"] for item in data["items"]]
        assert ids == ["S001", "S002"]


def test_export_ai_json_published_at_null():
    """没有发布时间时，published_at 为 null"""
    grouped = {
        "📋 其他资讯": [
            make_item("Unknown Time", "https://example.com/u", "Unknown", "other", published=None),
        ]
    }
    with tempfile.TemporaryDirectory() as tmpdir:
        out_path = os.path.join(tmpdir, "test_null.json")
        result = export_ai_json(grouped, output_path=out_path)

        with open(result, "r", encoding="utf-8") as f:
            data = json.load(f)

        assert data["items"][0]["published_at"] is None


def test_export_ai_json_iso8601_dates():
    """有发布时间时，published_at 是 ISO 8601 格式"""
    dt = datetime(2026, 6, 15, 10, 30, 0, tzinfo=timezone.utc)
    grouped = {
        "🏢 行业动态": [
            make_item("Timed", "https://example.com/t", "Source", "industry", published=dt),
        ]
    }
    with tempfile.TemporaryDirectory() as tmpdir:
        out_path = os.path.join(tmpdir, "test_date.json")
        result = export_ai_json(grouped, output_path=out_path)

        with open(result, "r", encoding="utf-8") as f:
            data = json.load(f)

        assert data["items"][0]["published_at"] == "2026-06-15T10:30:00Z"


def test_export_ai_json_generated_at_is_utc_iso8601():
    """generated_at 必须是 UTC ISO 8601"""
    grouped = {
        "🏢 行业动态": [
            make_item("A", "https://a.com", "Src", "industry"),
        ]
    }
    with tempfile.TemporaryDirectory() as tmpdir:
        out_path = os.path.join(tmpdir, "test_gen.json")
        result = export_ai_json(grouped, output_path=out_path)

        with open(result, "r", encoding="utf-8") as f:
            data = json.load(f)

        gen_at = data["run_meta"]["generated_at"]
        assert gen_at.endswith("Z")
        # 应该能被解析
        datetime.fromisoformat(gen_at.replace("Z", "+00:00"))


def test_export_ai_json_category_key_mapping():
    """每个 item 包含中文 category 和英文 category_key"""
    grouped = {
        "🏢 行业动态": [
            make_item("A", "https://a.com", "Src", "industry"),
        ],
        "📄 前沿研究": [
            make_item("B", "https://b.com", "Src", "research"),
        ],
    }
    with tempfile.TemporaryDirectory() as tmpdir:
        out_path = os.path.join(tmpdir, "test_cat.json")
        result = export_ai_json(grouped, output_path=out_path)

        with open(result, "r", encoding="utf-8") as f:
            data = json.load(f)

        for item in data["items"]:
            assert "category" in item
            assert "category_key" in item
            # 验证映射关系
            expected_key = CATEGORY_KEY_MAP.get(item["category"])
            assert item["category_key"] == expected_key, (
                f"Expected {expected_key}, got {item['category_key']} for {item['category']}"
            )


def test_export_ai_json_default_week():
    """没有指定 week 时自动计算 ISO week"""
    grouped = {
        "🏢 行业动态": [
            make_item("A", "https://a.com", "Src", "industry"),
        ]
    }
    with tempfile.TemporaryDirectory() as tmpdir:
        out_path = os.path.join(tmpdir, "test_auto_week.json")
        result = export_ai_json(grouped, output_path=out_path)

        with open(result, "r", encoding="utf-8") as f:
            data = json.load(f)

        week = data["run_meta"]["week"]
        # 应该匹配 YYYY-WNN 格式
        import re
        assert re.match(r"^\d{4}-W\d{2}$", week), f"Invalid week format: {week}"
