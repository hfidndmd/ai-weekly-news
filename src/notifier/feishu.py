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
        max_card_size_kb: int = 28,
        show_summary: bool = True,
        show_explicit_url: bool = True,
    ):
        """
        Args:
            app_id: 飞书自建应用的 App ID
            app_secret: 飞书自建应用的 App Secret
            chat_id: 目标群聊的 chat_id
            max_card_size_kb: 单张卡片最大 KB，超出则拆分为多条消息
            show_summary: 是否显示摘要（预留）
            show_explicit_url: 是否在卡片中显式展示 URL
        """
        self.app_id = app_id
        self.app_secret = app_secret
        self.chat_id = chat_id
        self.max_card_size_kb = max_card_size_kb
        self.show_summary = show_summary
        self.show_explicit_url = show_explicit_url

    # ───────────────────── 公开接口 ─────────────────────

    def send(self, grouped_news: dict[str, list[NewsItem]], stats: dict) -> bool:
        """
        发送资讯卡片到飞书群聊。全部内容完整展示，不做截断。
        若单张卡片超出大小限制，则自动拆分为多条消息依次发送。

        流程：获取 tenant_access_token → 构建卡片（可能多张）→ 依次发送

        Args:
            grouped_news: NewsProcessor 输出的分组资讯
            stats: 统计信息 {"total": int, "sources": int}

        Returns:
            是否全部发送成功
        """
        try:
            # ── 第一步：获取 tenant_access_token ──
            logger.info("  正在获取 tenant_access_token...")
            token = self._get_tenant_access_token()
            logger.info("  ✓ tenant_access_token 获取成功")

            # ── 第二步：构建卡片消息（可能拆分多张）──
            cards = self._build_cards(grouped_news, stats)
            total_cards = len(cards)
            logger.info(f"  共构建 {total_cards} 张卡片")

            # ── 第三步：逐张发送 ──
            for i, card in enumerate(cards):
                card_json = json.dumps(card, ensure_ascii=False)
                card_size_kb = len(card_json.encode("utf-8")) / 1024
                logger.info(
                    f"  发送第 {i + 1}/{total_cards} 张卡片（{card_size_kb:.1f} KB）..."
                )
                self._send_message(token, card_json)
                logger.info(f"  ✓ 第 {i + 1}/{total_cards} 张卡片发送成功")

            logger.info("✓ 飞书消息推送成功（全部 %d 张卡片）", total_cards)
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

    # ═══════════════════════════════════════════════════════════════
    #  卡片构建 & 拆分
    # ═══════════════════════════════════════════════════════════════

    def _build_cards(
        self,
        grouped_news: dict[str, list[NewsItem]],
        stats: dict,
    ) -> list[dict]:
        """
        将分组资讯构建为一到多张卡片，确保每张不超过 max_card_size_kb。

        拆分策略：
        1. 先尝试将所有内容放入一张卡片
        2. 若超限，按分类贪心打包——每张卡片尽量多放分类
        3. 若单个分类本身就超过限制，则该分类内部再拆分条目

        Returns:
            卡片 JSON 列表，每张可直接序列化后发送
        """
        # ── 北京时间 ──
        now = datetime.now(timezone(timedelta(hours=8)))
        date_str = now.strftime("%Y年%m月%d日")
        day_of_week = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"][now.weekday()]

        max_bytes = self.max_card_size_kb * 1024

        # ── 收集所有非空分类 ──
        cat_entries: list[tuple[str, list[NewsItem]]] = []
        for cat_name, items in grouped_news.items():
            if not items:
                continue
            cat_entries.append((cat_name, list(items)))

        if not cat_entries:
            # 极端情况：无任何资讯，仍发一张摘要卡片
            return [self._assemble_card(date_str, day_of_week, stats, [], True, 1, 1)]

        # ── 先尝试单卡片 ──
        single_card = self._assemble_card(date_str, day_of_week, stats, cat_entries, True, 1, 1)
        single_json = json.dumps(single_card, ensure_ascii=False)
        if len(single_json.encode("utf-8")) <= max_bytes:
            logger.info("  内容未超限，使用单张卡片")
            return [single_card]

        logger.info("  内容超过 %d KB，按分类拆分为多张卡片", self.max_card_size_kb)

        # ── 贪心打包分类到多张卡片 ──
        card_groups: list[list[tuple[str, list[NewsItem]]]] = []  # 每项是一张卡片的分类列表
        current_group: list[tuple[str, list[NewsItem]]] = []

        for cat_name, items in cat_entries:
            # 尝试将当前分类加入当前卡片组
            test_group = current_group + [(cat_name, items)]
            card_num = len(card_groups) + 1
            test_card = self._assemble_card(
                date_str, day_of_week, stats, test_group,
                is_first=(len(card_groups) == 0),
                idx=card_num, total=999,  # 占位 total
            )
            test_json = json.dumps(test_card, ensure_ascii=False)

            if len(test_json.encode("utf-8")) <= max_bytes:
                # 放得下，加入当前卡片
                current_group.append((cat_name, items))
            else:
                if not current_group:
                    # 当前组为空，说明单个分类就超限了——分类内部拆分
                    logger.info(
                        "  分类「%s」（%d 条）单组已超 %d KB，内部拆分",
                        cat_name, len(items), self.max_card_size_kb,
                    )
                    sub_groups = self._split_category_items(
                        cat_name, items, max_bytes, date_str, day_of_week,
                    )
                    for sg in sub_groups:
                        card_groups.append([(cat_name, sg)])
                    continue
                else:
                    # 当前组已满，先归档，再以新组重新尝试当前分类
                    card_groups.append(current_group)
                    current_group = []

                    # 重试当前分类（单独作为新组起点）
                    retry_card = self._assemble_card(
                        date_str, day_of_week, stats, [(cat_name, items)],
                        is_first=False, idx=len(card_groups) + 1, total=999,
                    )
                    retry_json = json.dumps(retry_card, ensure_ascii=False)

                    if len(retry_json.encode("utf-8")) <= max_bytes:
                        current_group = [(cat_name, items)]
                    else:
                        # 单个分类仍然超限，内部拆分
                        logger.info(
                            "  分类「%s」（%d 条）单组已超 %d KB，内部拆分",
                            cat_name, len(items), self.max_card_size_kb,
                        )
                        sub_groups = self._split_category_items(
                            cat_name, items, max_bytes, date_str, day_of_week,
                        )
                        for sg in sub_groups:
                            card_groups.append([(cat_name, sg)])

        # 别忘了最后剩余的
        if current_group:
            card_groups.append(current_group)

        # ── 用正确的 total 重新组装最终卡片 ──
        total = len(card_groups)
        cards: list[dict] = []
        for i, group in enumerate(card_groups):
            is_first = (i == 0)
            card = self._assemble_card(
                date_str, day_of_week, stats, group,
                is_first=is_first, idx=i + 1, total=total,
            )
            cards.append(card)

        return cards

    def _split_category_items(
        self,
        cat_name: str,
        items: list[NewsItem],
        max_bytes: int,
        date_str: str,
        day_of_week: str,
    ) -> list[list[NewsItem]]:
        """
        将单个超限分类的条目拆分为多个子列表，每个子列表可放入一张续卡。

        使用贪心策略：逐条尝试加入当前子列表，超限则新开一组。
        """
        chunks: list[list[NewsItem]] = []
        current_chunk: list[NewsItem] = []

        for item in items:
            test_chunk = current_chunk + [item]
            # 续卡不带统计信息（is_first=False）
            test_card = self._assemble_card(
                date_str, day_of_week, {}, [(cat_name, test_chunk)],
                is_first=False, idx=1, total=999,
            )
            test_json = json.dumps(test_card, ensure_ascii=False)

            if len(test_json.encode("utf-8")) <= max_bytes:
                current_chunk.append(item)
            else:
                if current_chunk:
                    chunks.append(current_chunk)
                current_chunk = [item]

        if current_chunk:
            chunks.append(current_chunk)

        return chunks

    def _assemble_card(
        self,
        date_str: str,
        day_of_week: str,
        stats: dict,
        category_blocks: list[tuple[str, list[NewsItem]]],
        is_first: bool,
        idx: int,
        total: int,
    ) -> dict:
        """
        组装一张完整的飞书卡片 JSON。

        卡片布局：
        ┌─────────────────────────────────┐
        │  🧠 AI 周报 | 2024年01月15日    │ ← header（蓝色模板）
        ├─────────────────────────────────┤
        │  📊 本周共聚合 20 条资讯         │  ← 仅首张卡片显示
        │  ──────────────────────────      │
        │  🏢 行业动态                     │
        │  🌐 [标题](链接)  `来源`          │
        │  ──────────────────────────      │
        │  📄 前沿研究                     │
        │  ...                             │
        │  ──────────────────────────      │
        │  🤖 由 AI Weekly News Bot 自动生成 │ ← 底部
        └─────────────────────────────────┘

        Args:
            date_str: 日期字符串，如 "2026年06月15日"
            day_of_week: 星期，如 "周一"
            stats: 统计信息（仅首张卡片使用）
            category_blocks: [(分类名, [条目, ...]), ...]
            is_first: 是否是第一张卡片
            idx: 当前卡片序号（从 1 开始）
            total: 卡片总数
        """
        elements: list[dict] = []

        # ── 头部统计（仅首张）──
        if is_first:
            total_items = stats.get("total", 0)
            sources = stats.get("sources", 0)
            elements.append({
                "tag": "markdown",
                "content": (
                    f"📊 本周共聚合 **{total_items}** 条 AI 相关资讯，"
                    f"来自 **{sources}** 个数据源\n"
                    f"📅 统计周期：过去 7 天 | 生成时间：{date_str} {day_of_week}"
                ),
            })
            elements.append({"tag": "hr"})

        # ── 分类内容 ──
        for cat_name, items in category_blocks:
            if not items:
                continue
            elements.extend(self._build_category_elements(cat_name, items))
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

        # ── 标题 ──
        if total == 1:
            title = f"🧠 AI 周报 | {date_str} {day_of_week}"
        elif is_first:
            title = f"🧠 AI 周报 | {date_str} {day_of_week}（{idx}/{total}）"
        else:
            title = f"🧠 AI 周报（续 {idx}/{total}）"

        return {
            "header": {
                "title": {
                    "tag": "plain_text",
                    "content": title,
                },
                "template": "blue",
            },
            "elements": elements,
        }

    def _build_category_elements(
        self,
        category_name: str,
        items: list[NewsItem],
    ) -> list[dict]:
        """
        构建单个分类的元素列表（分类标题 + 全部条目的 markdown）。

        Args:
            category_name: 分类显示名称
            items: 该分类下的条目列表（全部展示，不截断）

        Returns:
            [分类标题元素, 条目列表元素]
        """
        elements: list[dict] = []

        # 分类标题
        elements.append({
            "tag": "markdown",
            "content": f"**{category_name}**（{len(items)} 条）",
        })

        # 该分类下所有条目
        lines: list[str] = []
        for item in items:
            lang_flag = "🇨🇳" if item.language == "zh" else "🌐"
            line = f"{lang_flag} [{item.title}]({item.url})  `{item.source}`"
            # 显式显示 URL，确保 AI 可复制
            if self.show_explicit_url:
                line += f"\n🔗 {item.url}"
            lines.append(line)

        elements.append({
            "tag": "markdown",
            "content": "\n".join(lines),
        })

        return elements
