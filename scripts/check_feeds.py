#!/usr/bin/env python3
"""
Feed 健康检查脚本
==============
读取 config.yaml 中所有数据源，对每个 URL 发起请求，
检测是否可被正常解析，输出 JSON 报告到 dist/feed_health_report.json。

用法：
    python scripts/check_feeds.py [--config config.yaml]
"""

import json
import logging
import sys
import urllib.request
import urllib.error
from datetime import datetime, timezone
from pathlib import Path

# 将项目根目录加入 Python path，以便导入 src 包
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

import yaml
import feedparser

from src.fetchers.rss_fetcher import clean_xml_content, _is_xml_error
from src.fetchers.html_fetcher import HTMLFetcher

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)


def load_config(config_path: str = "config.yaml") -> dict:
    """加载 YAML 配置文件"""
    path = PROJECT_ROOT / config_path
    if not path.exists():
        logger.error(f"配置文件不存在: {path}")
        sys.exit(1)
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def _get_all_sources(config: dict) -> list[dict]:
    """从新旧配置格式中提取所有数据源"""
    sources = []

    # 新格式 sources.rss
    sources_section = config.get("sources", {})
    for rss_src in sources_section.get("rss", []):
        sources.append({**rss_src, "_raw_type": "rss"})

    for html_src in sources_section.get("html", []):
        sources.append({**html_src, "_raw_type": "html"})

    # 旧格式 rss_sources
    for src in config.get("rss_sources", []):
        sources.append({**src, "_raw_type": src.get("type", "rss")})

    return sources


def check_feed(source: dict) -> dict:
    """
    检查单个数据源的健康状况。

    Returns:
        {
            "name": str,
            "url": str,
            "type": str,
            "status_code": int | None,
            "content_type": str | None,
            "parse_ok": bool,
            "entry_count": int,
            "error": str | None,
            "suggested_action": str | None,
        }
    """
    name = source.get("name", "Unknown")
    url = source.get("url", "")
    source_type = source.get("type", source.get("_raw_type", "rss"))

    result = {
        "name": name,
        "url": url,
        "type": source_type,
        "status_code": None,
        "content_type": None,
        "parse_ok": False,
        "entry_count": 0,
        "error": None,
        "suggested_action": None,
    }

    if not url:
        result["error"] = "empty_url"
        result["suggested_action"] = "update_feed_url"
        return result

    # ── HTTP 请求 ──
    try:
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "AI-Weekly-News-Bot/1.0"},
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            result["status_code"] = resp.status
            result["content_type"] = resp.headers.get("Content-Type", "")
            raw_content = resp.read()
    except urllib.error.HTTPError as e:
        result["status_code"] = e.code
        result["error"] = f"HTTP {e.code}"
        if e.code in (404, 410):
            result["suggested_action"] = "update_feed_url_or_use_html_fallback"
        else:
            result["suggested_action"] = "check_url_and_retry"
        return result
    except urllib.error.URLError as e:
        result["error"] = f"网络错误: {e.reason}"
        result["suggested_action"] = "check_network_or_url_validity"
        return result
    except Exception as e:
        result["error"] = f"请求失败: {e}"
        result["suggested_action"] = "check_url_and_retry"
        return result

    # ── RSS 解析 ──
    if source_type == "rss":
        # Strategy A: 直接解析
        feed = feedparser.parse(
            url,
            request_headers={"User-Agent": "AI-Weekly-News-Bot/1.0"},
        )

        if feed.entries:
            result["parse_ok"] = True
            result["entry_count"] = len(feed.entries)
        elif feed.bozo:
            error_msg = str(feed.bozo_exception) if feed.bozo_exception else "unknown"
            if _is_xml_error(error_msg):
                # Strategy B: XML 清洗后重试
                cleaned = clean_xml_content(raw_content)
                feed2 = feedparser.parse(cleaned.decode("utf-8", errors="ignore"))
                if feed2.entries:
                    result["parse_ok"] = True
                    result["entry_count"] = len(feed2.entries)
                    result["error"] = f"cleaned_after: {error_msg[:120]}"
                    result["suggested_action"] = "feed_is_malformed_xml_cleanable"
                else:
                    result["error"] = f"xml_parse_error: {error_msg[:200]}"
                    result["suggested_action"] = "use_html_fallback_or_update_feed_url"
            else:
                result["error"] = f"parse_error: {error_msg[:200]}"
                result["suggested_action"] = "investigate_error_type"
        else:
            result["error"] = "no_entries_found"
            result["suggested_action"] = "check_feed_content"

        # 检查 Content-Type 是否匹配
        ct = (result.get("content_type") or "").lower()
        if "html" in ct and not result["parse_ok"]:
            result["error"] = f"html_content_not_xml: {ct}"
            result["suggested_action"] = "use_html_fallback_or_update_feed_url"

    elif source_type == "html":
        # HTML 抓取检查
        try:
            fetcher = HTMLFetcher(lookback_days=30)  # 不限制时间看能抓到什么
            items = fetcher.fetch(source)
            result["parse_ok"] = len(items) > 0
            result["entry_count"] = len(items)
            if not items:
                result["error"] = "no_articles_extracted"
                result["suggested_action"] = "check_html_structure_or_selectors"
        except Exception as e:
            result["error"] = f"html_extract_failed: {e}"
            result["suggested_action"] = "check_html_structure_or_selectors"

    return result


def generate_report(sources: list[dict]) -> dict:
    """生成完整的健康检查报告"""
    feeds = []
    for source in sources:
        logger.info(f"检查: {source.get('name', 'Unknown')} ({source.get('url', '')})")
        feed_result = check_feed(source)
        status_icon = "✓" if feed_result["parse_ok"] else "✗"
        logger.info(
            f"  {status_icon} status={feed_result['status_code']} "
            f"type={feed_result['content_type']} "
            f"entries={feed_result['entry_count']} "
            f"{('error: ' + feed_result['error']) if feed_result['error'] else ''}"
        )
        feeds.append(feed_result)

    return {
        "checked_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "total_feeds": len(feeds),
        "ok_count": sum(1 for f in feeds if f["parse_ok"]),
        "fail_count": sum(1 for f in feeds if not f["parse_ok"]),
        "feeds": feeds,
    }


def main():
    config_path = sys.argv[1] if len(sys.argv) > 1 else "config.yaml"
    config = load_config(config_path)
    sources = _get_all_sources(config)

    if not sources:
        logger.warning("未找到任何数据源")
        report = {
            "checked_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "total_feeds": 0,
            "ok_count": 0,
            "fail_count": 0,
            "feeds": [],
        }
    else:
        logger.info(f"开始检查 {len(sources)} 个数据源...\n")
        report = generate_report(sources)

    # ── 写入报告 ──
    output_dir = PROJECT_ROOT / "dist"
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / "feed_health_report.json"

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    logger.info(f"\n✓ Feed 健康报告已导出: {output_path}")
    logger.info(
        f"  总计: {report['total_feeds']} | "
        f"正常: {report['ok_count']} | "
        f"异常: {report['fail_count']}"
    )


if __name__ == "__main__":
    main()
