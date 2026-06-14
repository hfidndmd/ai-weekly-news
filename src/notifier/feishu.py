"""
飞书机器人推送模块
通过飞书自建应用的 App ID + App Secret 获取 tenant_access_token，
然后调用消息 API 发送交互式卡片消息到指定群聊。

API 文档：
  - 获取 token: https://open.feishu.cn/document/ukTMukTMukTM/ukDNz4SO0MjL5QzM/auth-v3/auth/tenant_access_token_internal
  - 发送消息: https://open.feishu.cn/document/uAjLw4CM/ukTMukTMukTM/reference/im-v1/messages/create
"""

import json
import logging
import urllib.request
from datetime import datetime, timezone, timedelta

from ..fetchers.rss_fetcher import NewsItem

logger = logging.getLogger(__name__)

# 飞书 Open API 地址
FEISHU_AUTH_URL = "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal"
FEISHU_SEND_MSG_URL = "https://open.feishu.cn/open-apis/im/v1/messages?receive_id_type=chat_id"


class FeishuNotifier:
    """通过飞书自建应用推送资讯卡片消息到群聊"""

    def __init__(
        self,
        app_id: str,
        app_secret: str,
        chat_id: str,
        max_items_per_category: int = 8,
    ):
        """
        Args:
            app_id: 飞书自建应用的 App ID
            app_secret: 飞书自建应用的 App Secret
            chat_id: 目标群聊的 chat_id
            max_items_per_category: 每个分类最多展示多少条
        """
        self.app_id = app_id
        self.app_secret = app_secret
        self.chat_id = chat_id
        self.max_items_per_category = max_items_per_category

    # ───────────────────── 公开接口 ─────────────────────

    def send(self, grouped_news: dict[str, list[NewsItem]], stats: dict) -> bool:
        """
        发送资讯卡片到飞书群聊。

        流程：获取 tenant_access_token → 构建卡片 → 调用消息 API 发送

        Args:
            grouped_news: NewsProcessor 输出的分组资讯
            stats: 统计信息 {"total": int, "sources": int}

        Returns:
            是否发送成功
        """
        try:
            # ── 第一步：获取 tenant_access_token ──
            logger.info("  正在获取 tenant_access_token...")
            token = self._get_tenant_access_token()
            logger.info("  ✓ tenant_access_token 获取成功")

            # ── 第二步：构建卡片消息 ──
            card = self._build_card(grouped_news, stats)
            # 飞书消息 API 要求 content 字段是卡片的 JSON 字符串
            card_json = json.dumps(card, ensure_ascii=False)

            # ── 第三步：发送消息 ──
            self._send_message(token, card_json)
            logger.info("✓ 飞书消息推送成功")
            return True

        except Exception as e:
            logger.error(f"✗ 飞书消息推送失败: {e}")
            return False

    # ───────────────────── Token 管理 ─────────────────────

    def _get_tenant_access_token(self) -> str:
        """
        用 App ID + App Secret 换取 tenant_access_token。

        POST https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal
        Body: {"app_id": "...", "app_secret": "..."}
        """
        payload = json.dumps({
            "app_id": self.app_id,
            "app_secret": self.app_secret,
        }).encode("utf-8")

        req = urllib.request.Request(
            FEISHU_AUTH_URL,
            data=payload,
            headers={"Content-Type": "application/json; charset=utf-8"},
            method="POST",
        )

        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                result = json.loads(resp.read().decode("utf-8"))
        except Exception as e:
            raise Exception(f"获取 tenant_access_token 网络请求失败: {e}")

        # 飞书 API 返回 code 非 0 表示失败
        if result.get("code") != 0:
            raise Exception(
                f"获取 tenant_access_token 失败: "
                f"code={result.get('code')}, msg={result.get('msg')}"
            )

        token = result.get("tenant_access_token", "")
        if not token:
            raise Exception("获取 tenant_access_token 成功但 token 为空")

        return token

    # ───────────────────── 消息发送 ─────────────────────

    def _send_message(self, token: str, card_json: str):
        """
        调用飞书消息 API 发送卡片消息。

        POST https://open.feishu.cn/open-apis/im/v1/messages?receive_id_type=chat_id
        Headers: Authorization: Bearer {token}
        Body: {"receive_id": "{chat_id}", "msg_type": "interactive", "content": "{卡片JSON}"}
        """
        body = json.dumps({
            "receive_id": self.chat_id,
            "msg_type": "interactive",
            "content": card_json,
        }).encode("utf-8")

        req = urllib.request.Request(
            FEISHU_SEND_MSG_URL,
            data=body,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json; charset=utf-8",
            },
            method="POST",
        )

        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                result = json.loads(resp.read().decode("utf-8"))
        except Exception as e:
            raise Exception(f"发送消息网络请求失败: {e}")

        if result.get("code") != 0:
            raise Exception(
                f"发送消息失败: code={result.get('code')}, msg={result.get('msg')}"
            )

    # ───────────────────── 卡片构建 ─────────────────────
    # （此部分逻辑不变）

    def _build_card(
        self,
        grouped_news: dict[str, list[NewsItem]],
        stats: dict,
    ) -> dict:
        """
        构建飞书交互式卡片消息的 JSON 结构。

        卡片布局：
        ┌─────────────────────────────────┐
        │  🧠 AI 周报 | 2024年01月15日    │ ← header（蓝色模板）
        ├─────────────────────────────────┤
        │  📊 本周共聚合 20 条资讯         │
        │  ──────────────────────────      │ ← 分割线
        │  🏢 行业动态                     │
        │  🇨🇳 [标题](链接) `来源`          │
        │  ──────────────────────────      │
        │  📄 前沿研究                     │
        │  ...                             │
        │  ──────────────────────────      │
        │  🤖 由 AI Weekly News Bot 自动生成 │ ← 底部
        └─────────────────────────────────┘
        """
        # ── 北京时间 ──
        now = datetime.now(timezone(timedelta(hours=8)))
        date_str = now.strftime("%Y年%m月%d日")
        day_of_week = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"][now.weekday()]

        elements = []

        # ── 头部统计 ──
        total = stats.get("total", 0)
        sources = stats.get("sources", 0)
        elements.append({
            "tag": "markdown",
            "content": (
                f"📊 本周共聚合 **{total}** 条 AI 相关资讯，"
                f"来自 **{sources}** 个数据源\n"
                f"📅 统计周期：过去 7 天 | 生成时间：{date_str} {day_of_week}"
            ),
        })
        elements.append({"tag": "hr"})

        # ── 按分类逐组输出 ──
        for category_name, items in grouped_news.items():
            if not items:
                continue

            # 分类标题
            elements.append({
                "tag": "markdown",
                "content": f"**{category_name}**（{len(items)} 条）",
            })

            # 该分类下的条目（最多展示 max_items_per_category 条）
            display_items = items[:self.max_items_per_category]
            lines = []
            for item in display_items:
                # 语言标记
                lang_flag = "🇨🇳" if item.language == "zh" else "🌐"
                # 构建 markdown 行：带链接的标题 + 来源标签
                line = f"{lang_flag} [{item.title}]({item.url})  `{item.source}`"
                lines.append(line)

            elements.append({
                "tag": "markdown",
                "content": "\n".join(lines),
            })

            # 如果该分类还有更多内容，提示"还有 N 条"
            remaining = len(items) - self.max_items_per_category
            if remaining > 0:
                elements.append({
                    "tag": "markdown",
                    "content": f"  ⬇️ _还有 {remaining} 条未展示，完整内容请查看日志_",
                })

            elements.append({"tag": "hr"})

        # ── 底部信息 ──
        elements.append({
            "tag": "markdown",
            "content": (
                f"🤖 由 AI Weekly News Bot 自动生成\n"
                f"📮 [GitHub 仓库](https://github.com) | "
                f"🕐 {date_str} {day_of_week}"
            ),
        })

        # ── 组装完整卡片 ──
        card = {
            "header": {
                "title": {
                    "tag": "plain_text",
                    "content": f"🧠 AI 周报 | {date_str} {day_of_week}",
                },
                "template": "blue",  # 蓝色头部模板
            },
            "elements": elements,
        }

        return card
