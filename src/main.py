"""
AI Weekly News - 主入口
==============
聚合多个来源的 AI 资讯 → 去重排序 → 推送到飞书群。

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
from pathlib import Path

import yaml

from .fetchers import RSSFetcher, HackerNewsFetcher, ArxivFetcher
from .processor import NewsProcessor
from .notifier import FeishuNotifier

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


def main():
    """主流程：抓取 → 处理 → 推送"""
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
    rss_sources = config.get("rss_sources", [])
    if rss_sources:
        logger.info(f"--- RSS 源 ({len(rss_sources)} 个) ---")
        rss_fetcher = RSSFetcher(rss_sources, lookback_days=lookback_days)
        all_items.extend(rss_fetcher.fetch_all())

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
    # 第三步：推送到飞书
    # ═══════════════════════════════════════════
    logger.info(f"\n📤 第三步：推送到飞书...\n")

    feishu_config = config.get("feishu", {})
    notifier = FeishuNotifier(
        app_id=app_id,
        app_secret=app_secret,
        chat_id=chat_id,
        max_card_size_kb=feishu_config.get("max_card_size_kb", 28),
        show_summary=feishu_config.get("show_summary", True),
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
