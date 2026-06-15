"""
测试: RSS 抓取器容错能力
"""

from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.fetchers.rss_fetcher import clean_xml_content, _is_xml_error, RSSFetcher


def test_clean_xml_content_removes_control_chars():
    """XML 清洗函数能处理非法控制字符"""
    # 包含 0x00-0x08 控制字符的输入
    dirty = b"<?xml version=\"1.0\"?>\n<rss>\x00\x01\x02<item>\x03<title>Test</title></item></rss>"
    cleaned = clean_xml_content(dirty)
    text = cleaned.decode("utf-8")
    # 不应包含控制字符（除 \t \n \r）
    for ch in text:
        if ch not in ("\n", "\r", "\t"):
            assert ord(ch) >= 32, f"Found illegal char with code {ord(ch)} in cleaned XML"


def test_clean_xml_content_preserves_valid_xml():
    """XML 清洗后保留合法的 XML 结构"""
    valid = b"<?xml version=\"1.0\"?>\n<rss>\n  <item>\n    <title>Hello World</title>\n  </item>\n</rss>"
    cleaned = clean_xml_content(valid)
    text = cleaned.decode("utf-8")
    assert "<title>Hello World</title>" in text
    assert "<?xml" in text


def test_clean_xml_content_handles_utf8_errors():
    """处理无效 UTF-8 字节不崩溃"""
    invalid_utf8 = b"<rss><title>\xff\xfe\x00</title></rss>"
    cleaned = clean_xml_content(invalid_utf8)
    text = cleaned.decode("utf-8")
    # 应该有 <rss> 标签（非法字节被移除或替换）
    assert "<rss>" in text or "rss" in text


def test_is_xml_error_detects_not_well_formed():
    """能识别 'not well-formed' 错误"""
    assert _is_xml_error("not well-formed (invalid token)") is True


def test_is_xml_error_detects_mismatched_tag():
    """能识别 mismatched tag 错误"""
    assert _is_xml_error("mismatched tag") is True


def test_is_xml_error_detects_not_xml_media_type():
    """能识别 'not an XML media type' 错误"""
    assert _is_xml_error("text/html; charset=utf-8 is not an XML media type") is True


def test_is_xml_error_detects_invalid_token():
    """能识别 invalid token 错误"""
    assert _is_xml_error("invalid token") is True


def test_is_xml_error_detects_parse_error():
    """能识别 parse error"""
    assert _is_xml_error("parse error: unexpected character") is True


def test_is_xml_error_ignores_non_xml_errors():
    """不把非 XML 错误标记为 XML 错误"""
    assert _is_xml_error("connection timeout") is False
    assert _is_xml_error("HTTP 500") is False
    assert _is_xml_error("") is False


def test_rss_fetcher_initialization():
    """RSSFetcher 正确初始化"""
    sources = [
        {"name": "Test", "url": "https://example.com/rss", "category": "industry", "language": "en"},
    ]
    fetcher = RSSFetcher(sources, lookback_days=7)
    assert fetcher.lookback_days == 7
    assert len(fetcher.sources) == 1


def test_rss_fetcher_skips_disabled_sources():
    """RSSFetcher 跳过 disabled 的源"""
    sources = [
        {"name": "Test", "url": "https://example.com/rss", "category": "industry", "language": "en", "enabled": False},
    ]
    fetcher = RSSFetcher(sources, lookback_days=7)
    items = fetcher.fetch_all()
    assert len(items) == 0  # 不请求也不报错
