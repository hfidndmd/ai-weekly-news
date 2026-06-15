"""
AI Weekly News - 主入口
==============
聚合多个来源的 AI 资讯 → 去重排序 → 导出 JSON → 推送到飞书群。

用法：
    python -m src.main

环境变量（全部必填）：
    FEISHU_APP_ID       - 飞书自建应用的 App ID
    FEISHU_APP_SECRET   - 飞书自建应用的 App Secret
    FEISHU_CHAT_ID      - 目标群聊的 chat_id
"""

import os
import sys
import logging
from datetime import datetime
from pathlib import Path

import yaml

from .fetchers import RSSFetcher, HackerNewsFetcher, ArxivFetcher
from .fetchers.html_fetcher import HTMLFetcher
from .processor import NewsProcessor
from .notifier import FeishuNotifier
from .exporters.ai_json import export_ai_json

# ── 日志配置 ──
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)


def load_config() -> dict:
    """加载 config.yaml 配置文件"""
    # config.yaml 在项目根目录（src 的上一级）
    config_path = Path(__file__).resolve().parent.parent / "config.yaml"

    if not config_path.exists():
        logger.error(f"❌ 配置文件不存在: {config_path}")
        logger.error("   请确保项目根目录存在 config.yaml")
        sys.exit(1)

    with open(config_path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def _get_rss_sources(config: dict) -> list[dict]:
    """
    获取 RSS/Atom 源列表，兼容新旧两种配置格式。

    新格式 (sources.rss):
        sources:
          rss:
            - name: "OpenAI Blog"
              type: "rss"
              ...

    旧格式 (rss_sources):
        rss_sources:
          - name: "OpenAI Blog"
            ...
    """
    # 新格式优先
    sources_section = config.get("sources", {})
    if sources_section and "rss" in sources_section:
        return list(sources_section["rss"])

    # 旧格式向后兼容
    old_sources = config.get("rss_sources", [])
    if old_sources:
        logger.info("  (使用旧版 rss_sources 配置格式，建议升级到 sources.rss)")
        return list(old_sources)

    return []


def _get_html_sources(config: dict) -> list[dict]:
    """获取 HTML 抓取源列表（仅新格式支持）"""
    sources_section = config.get("sources", {})
    if sources_section and "html" in sources_section:
        return list(sources_section["html"])

    # 从旧格式 rss_sources 中检查 type="html" 的项
    old_sources = config.get("rss_sources", [])
    html_from_old = [s for s in old_sources if s.get("type") == "html"]
    return html_from_old


def _check_feishu_env() -> tuple[str, str, str]:
    """
    检查飞书相关的环境变量是否全部设置。
    缺少任何一个则打印明确提示并退出。

    Returns:
        (app_id, app_secret, chat_id)
    """
    required_vars = {
        "FEISHU_APP_ID": "飞书自建应用的 App ID",
        "FEISHU_APP_SECRET": "飞书自建应用的 App Secret",
        "FEISHU_CHAT_ID": "目标群聊的 chat_id",
    }

    missing = []
    values = {}

    for var_name, description in required_vars.items():
        value = os.environ.get(var_name, "").strip()
        if not value:
            missing.append(f"  - {var_name}: {description}")
        values[var_name] = value

    if missing:
        logger.error("❌ 缺少必要的飞书环境变量：")
        for line in missing:
            logger.error(line)
        logger.error("")
        logger.error("请在 GitHub Actions Secrets 或本地环境中配置以下变量：")
        for var_name, description in required_vars.items():
            logger.error(f"  export {var_name}=\"您的{description}\"")
        logger.error("")
        logger.error("详细说明请参考 README.md")
        sys.exit(1)

    return values["FEISHU_APP_ID"], values["FEISHU_APP_SECRET"], values["FEISHU_CHAT_ID"]


def _fetch_rss_sources(
    rss_configs: list[dict],
    lookback_days: int,
) -> tuple[list, set[str]]:
    """
    抓取 RSS/Atom 源。
    如果源配置了 fallback_enabled=True 且 RSS 抓取失败，
    则自动尝试 HTML fallback。

    Returns:
        (items, failed_source_names)
    """
    all_items = []
    failed_names: set[str] = set()

    if not rss_configs:
        return all_items, failed_names

    enabled_sources = [s for s in rss_configs if s.get("enabled", True)]
    logger.info(f"--- RSS 源 ({len(enabled_sources)} 个) ---")

    for source in enabled_sources:
        name = source.get("name", source.get("url", "Unknown"))
        rss_fetcher = RSSFetcher([source], lookback_days=lookback_days)

        try:
            items = rss_fetcher.fetch_all()
            all_items.extend(items)
            logger.info(f"  ✓ RSS [{name}]: 获取到 {len(items)} 条")
        except Exception as e:
            logger.warning(f"  ✗ RSS [{name}] parse failed: {e}")

            # 尝试 fallback
            if source.get("fallback_enabled", False):
                logger.warning(f"  ⚠ RSS [{name}] 失败，尝试 HTML fallback...")
                html_items = _try_html_fallback(source, lookback_days)
                if html_items:
                    all_items.extend(html_items)
                else:
                    failed_names.add(name)
            else:
                failed_names.add(name)

    return all_items, failed_names


def _fetch_html_sources(
    html_configs: list[dict],
    lookback_days: int,
) -> list:
    """抓取 HTML 类型的数据源"""
    all_items = []

    if not html_configs:
        return all_items

    enabled_sources = [s for s in html_configs if s.get("enabled", True)]
    logger.info(f"--- HTML 源 ({len(enabled_sources)} 个) ---")

    html_fetcher = HTMLFetcher(lookback_days=lookback_days)
    for source in enabled_sources:
        name = source.get("name", source.get("url", "Unknown"))
        try:
            items = html_fetcher.fetch(source)
            all_items.extend(items)
            logger.info(f"  ✓ HTML [{name}]: 获取到 {len(items)} 条")
        except Exception as e:
            logger.warning(f"  ✗ HTML [{name}]: 抓取失败 - {e}")

    return all_items


def _try_html_fallback(source: dict, lookback_days: int) -> list:
    """
    对 RSS 失败的源尝试 HTML fallback。

    优先使用 fallback_urls 中的首个可用链接，
    否则使用原始 url 尝试 HTML 抓取。
    """
    html_fetcher = HTMLFetcher(lookback_days=lookback_days)
    name = source.get("name", source.get("url", "Unknown"))

    # 检查备用 URL
    fallback_urls = source.get("fallback_urls", [])
    if fallback_urls:
        for fb_url in fallback_urls:
            fb_source = {**source, "url": fb_url}
            try:
                items = html_fetcher.fetch(fb_source)
                if items:
                    logger.info(f"  ✓ HTML fallback [{name}]: 获取到 {len(items)} 条（备用 URL）")
                    return items
            except Exception:
                continue

    # 使用原始 URL 尝试 HTML 抓取
    try:
        items = html_fetcher.fetch(source)
        if items:
            logger.info(f"  ✓ HTML fallback [{name}]: 获取到 {len(items)} 条")
            return items
    except Exception as e:
        logger.warning(f"  ✗ HTML fallback [{name}]: 失败 - {e}")

    return []


def main():
    """主流程：抓取 → 处理 → 导出 JSON → 推送"""
    logger.info("=" * 60)
    logger.info("🚀 AI Weekly News Bot 启动")
    logger.info("=" * 60)

    # ── 0. 加载配置与环境变量 ──
    config = load_config()
    settings = config.get("settings", {})
    lookback_days = settings.get("lookback_days", 7)

    # 检查飞书自建应用的凭证
    app_id, app_secret, chat_id = _check_feishu_env()

    # ═══════════════════════════════════════════
    # 第一步：抓取
    # ═══════════════════════════════════════════
    logger.info(f"\n📡 第一步：开始抓取资讯（回看 {lookback_days} 天）...\n")
    all_items = []

    # RSS 源
    rss_sources = _get_rss_sources(config)
    rss_items, _ = _fetch_rss_sources(rss_sources, lookback_days)
    all_items.extend(rss_items)

    # HTML 源
    html_sources = _get_html_sources(config)
    html_items = _fetch_html_sources(html_sources, lookback_days)
    all_items.extend(html_items)

    # Hacker News
    hn_config = config.get("hackernews", {})
    if hn_config.get("enabled", False):
        logger.info("--- Hacker News ---")
        hn_fetcher = HackerNewsFetcher(hn_config, lookback_days=lookback_days)
        all_items.extend(hn_fetcher.fetch_all())

    # arXiv
    arxiv_config = config.get("arxiv", {})
    if arxiv_config.get("enabled", False):
        logger.info("--- arXiv ---")
        arxiv_fetcher = ArxivFetcher(arxiv_config, lookback_days=lookback_days)
        all_items.extend(arxiv_fetcher.fetch_all())

    logger.info(f"\n📦 合计抓取到 {len(all_items)} 条原始资讯")

    if not all_items:
        logger.warning("⚠️ 未抓取到任何资讯，跳过后续步骤")
        return

    # ═══════════════════════════════════════════
    # 第二步：处理
    # ═══════════════════════════════════════════
    logger.info(f"\n🔧 第二步：处理资讯...\n")
    processor = NewsProcessor(dedup_by=settings.get("dedup_by", "title"))
    grouped_news = processor.process(all_items)

    total_processed = sum(len(items) for items in grouped_news.values())
    if total_processed == 0:
        logger.warning("⚠️ 处理后无有效资讯，跳过推送")
        return

    # ═══════════════════════════════════════════
    # 第三步：导出 AI 可读 JSON
    # ═══════════════════════════════════════════
    logger.info(f"\n📄 第三步：导出 AI 可读 JSON...\n")

    current_week = datetime.now().strftime("%Y-W%W")
    json_path = export_ai_json(
        grouped_items=grouped_news,
        output_path="dist/ai_weekly_news.json",
        week=current_week,
        period=f"过去 {lookback_days} 天",
    )
    logger.info(f"  ✓ AI-readable JSON exported to: {json_path}")

    # ═══════════════════════════════════════════
    # 第四步：推送到飞书
    # ═══════════════════════════════════════════
    logger.info(f"\n📤 第四步：推送到飞书...\n")

    feishu_config = config.get("feishu", {})
    notifier = FeishuNotifier(
        app_id=app_id,
        app_secret=app_secret,
        chat_id=chat_id,
        max_card_size_kb=feishu_config.get("max_card_size_kb", 28),
        show_summary=feishu_config.get("show_summary", True),
        show_explicit_url=feishu_config.get("show_explicit_url", True),
    )

    # 统计有多少个不同的数据源贡献了内容
    source_names: set[str] = set()
    for items in grouped_news.values():
        for item in items:
            source_names.add(item.source)

    stats = {
        "total": total_processed,
        "sources": len(source_names),
    }
    logger.info(f"   有效资讯: {stats['total']} 条, 来源: {stats['sources']} 个")

    success = notifier.send(grouped_news, stats)

    # ═══════════════════════════════════════════
    # 结果
    # ═══════════════════════════════════════════
    if success:
        logger.info("\n" + "=" * 60)
        logger.info("✅ 全部完成！AI 资讯已成功推送到飞书群")
        logger.info("=" * 60)
    else:
        logger.error("\n" + "=" * 60)
        logger.error("❌ 推送失败，请检查飞书应用凭证和 chat_id 是否正确")
        logger.error("=" * 60)
        sys.exit(1)


if __name__ == "__main__":
    main()
