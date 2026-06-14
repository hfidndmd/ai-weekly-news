# 🧠 AI Weekly News Bot

自动聚合 AI 领域资讯，每周定时推送到飞书群的机器人。基于 GitHub Actions 定时运行，零服务器成本。

## ✨ 功能特性

- 🔄 **多源聚合**：RSS 博客 + Hacker News 热帖 + arXiv 最新论文
- 🧹 **智能去重**：按标题相似度自动去重，避免重复推送
- 📂 **分类展示**：行业动态、前沿研究、开源项目、社区热议、媒体报道
- 📊 **热度排序**：根据时间和评分自动排列，重要内容优先展示
- 📱 **飞书卡片**：美观的交互式卡片消息，带链接和来源标签
- ⏰ **定时推送**：每周一 UTC 1:00（北京时间 9:00）自动运行
- 🔧 **灵活配置**：YAML 配置数据源，随时增删修改
- 🔐 **安全鉴权**：飞书自建应用 App ID + App Secret 方式，所有凭证存储在 GitHub Secrets

## 📡 数据来源

| 来源 | 类型 | 分类 | 说明 |
|------|------|------|------|
| OpenAI Blog | RSS | 行业动态 | 官方发布公告 |
| Google AI Blog | RSS | 行业动态 | Gemini、DeepMind |
| Anthropic Research | RSS | 行业动态 | Claude 相关研究 |
| Meta AI Blog | RSS | 行业动态 | Llama 等开源模型 |
| Microsoft AI Blog | RSS | 行业动态 | Copilot、Azure AI |
| NVIDIA AI Blog | RSS | 行业动态 | GPU、加速计算 |
| DeepMind Blog | RSS | 前沿研究 | 学术论文解读 |
| HuggingFace Blog | RSS | 开源项目 | 模型和工具发布 |
| 机器之心 | RSS | 媒体报道 | 中文 AI 资讯 |
| 量子位 | RSS | 媒体报道 | 中文 AI 资讯 |
| MIT Tech Review | RSS | 媒体报道 | 科技评论 |
| The Verge | RSS | 媒体报道 | 科技新闻 |
| Hacker News | API | 社区热议 | 技术讨论精选 |
| arXiv | API | 前沿研究 | cs.AI/LG/CL/CV 论文 |

## 🚀 快速开始

### 前置条件

- 一个 [GitHub](https://github.com) 账号
- 一个 [飞书](https://www.feishu.cn) 账号（需要能创建企业自建应用的权限）
- 飞书管理员权限，或能联系管理员审批应用权限

### 第一步：在飞书开放平台创建自建应用

1. 打开 [飞书开放平台](https://open.feishu.cn)，登录你的飞书账号
2. 进入 **开发者后台** → 点击 **创建应用** → 选择 **企业自建应用**
3. 填写应用名称（例如「AI 周报助手」）和应用描述，点击创建
4. 创建完成后，进入应用详情页：
   - 左侧菜单 → **凭证与基础信息** → 复制 **App ID** 和 **App Secret**（妥善保存！）

### 第二步：开启机器人能力并配置权限

1. 在应用详情页，左侧菜单 → **应用功能** → **机器人**
2. 点击 **启用**，根据需要填写机器人信息
3. 左侧菜单 → **权限管理** → 搜索并添加以下权限：
   - `im:message:send_as_bot`（以机器人身份发送消息）
   - 如果还需要获取群列表，可以加 `im:chat:readonly`（读取群聊信息）
4. 点击右上角 **创建版本** → 填写版本信息 → **保存并发布**
5. ⚠️ **必须由管理员审核通过**，应用才能正式生效

### 第三步：把机器人添加到目标群聊

1. 在飞书客户端，打开你想接收 AI 资讯的目标群聊
2. 点击群设置 → **群机器人** → **添加机器人**
3. 搜索你刚才创建的应用名称，点击添加
4. 添加成功后，机器人会出现在群成员列表中

### 第四步：获取群的 chat_id

有几种方式可以获取 chat_id：

**方式一：通过飞书 API 调试台（推荐）**

1. 打开 [飞书 API 调试台](https://open.feishu.cn/api-explorer/)
2. 左侧菜单找到 **消息** → **消息与群组** → **获取用户或机器人所在的群列表**
3. 点击页面上方的 **切换到 tenant_access_token** 标签
4. 如果尚未获取 token，点击 **获取 token**
5. 点击 **发起调用**，右侧响应中会列出所有群聊
6. 找到目标群聊，复制其 `chat_id`

**方式二：通过飞书消息 API**

```bash
# 获取当前机器人所在的群聊列表
curl -X GET "https://open.feishu.cn/open-apis/im/v1/chats" \
  -H "Authorization: Bearer {your_tenant_access_token}"
```

### 第五步：Fork 本仓库

1. 点击 GitHub 页面右上角的 **Fork** 按钮，将仓库 fork 到你的账号下
2. Fork 后，你拥有完整的控制权，可以修改配置和代码

### 第六步：配置 GitHub Secrets

1. 进入你 fork 后的仓库 → **Settings** → **Secrets and variables** → **Actions**
2. 点击 **New repository secret**，依次添加以下三个密钥：

| Secret 名称 | 说明 | 从哪里获取 |
|-------------|------|-----------|
| `FEISHU_APP_ID` | 飞书自建应用的 App ID | 第一步中飞书开放平台「凭证与基础信息」页 |
| `FEISHU_APP_SECRET` | 飞书自建应用的 App Secret | 第一步中飞书开放平台「凭证与基础信息」页 |
| `FEISHU_CHAT_ID` | 目标群聊的 chat_id | 第四步中通过 API 获取 |

> 🔐 **安全保证**：所有敏感信息仅存储在 GitHub Secrets 中，通过加密环境变量传入程序。源代码和配置文件中不会出现任何真实的 ID、密钥或群组 ID。

3. 三个 Secret 全部添加完成后，点击 **Add secret** 保存

### 第七步：手动触发测试

1. 进入仓库的 **Actions** 标签页
2. 左侧找到 **AI Weekly News** 工作流
3. 点击 **Run workflow** 下拉按钮
4. 可以选择修改回看天数（默认 7 天），然后点击 **Run workflow**
5. 等待约 1-2 分钟，检查飞书群是否收到卡片消息

> 💡 **提示**：如果你是 Fork 的仓库，GitHub Actions 默认是启用的。如果没有看到 Actions 标签，去 Settings → Actions → General 中开启。

## ⚙️ 自定义配置

### 增删数据源

编辑 `config.yaml` 中的 `rss_sources` 列表：

```yaml
rss_sources:
  - name: "我的博客"
    url: "https://example.com/rss.xml"
    category: "media"        # industry / research / opensource / community / media
    language: "zh"           # en / zh
```

### 修改推送频率

编辑 `.github/workflows/weekly_news.yml` 中的 `cron` 表达式：

```yaml
schedule:
  # 每周一至周五，北京时间 9:00
  - cron: "0 1 * * 1-5"
  # 每天早上 9:00
  - cron: "0 1 * * *"
```

常用 cron 示例：

| 频率 | cron 表达式 | 说明 |
|------|-----------|------|
| 每周一 9:00 | `0 1 * * 1` | 默认配置 |
| 每周一至周五 9:00 | `0 1 * * 1-5` | 工作日日报 |
| 每天早上 9:00 | `0 1 * * *` | 每日推送 |
| 每月 1 号 9:00 | `0 1 1 * *` | 月报 |
| 每周一 18:00 | `0 10 * * 1` | UTC 10:00 = 北京 18:00 |

> ⚠️ GitHub Actions 的 cron 时间是 **UTC 时间**，北京时间 = UTC + 8 小时。

### 调整过滤参数

在 `config.yaml` 中修改：

```yaml
hackernews:
  min_score: 100      # 提高最低分数 → 只要高质量帖子
  max_items: 20       # 获取更多但低分内容减少

arxiv:
  max_results: 15     # 每个分类多获取几篇

settings:
  lookback_days: 3    # 只看最近 3 天的内容
```

## 🏠 本地运行

```bash
# 1. 克隆仓库
git clone https://github.com/你的用户名/ai-weekly-news.git
cd ai-weekly-news

# 2. 创建虚拟环境
python3.11 -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate

# 3. 安装依赖
pip install -r requirements.txt

# 4. 设置环境变量（替换为你的真实凭证）
export FEISHU_APP_ID="your_app_id"
export FEISHU_APP_SECRET="your_app_secret"
export FEISHU_CHAT_ID="your_chat_id"

# 5. 运行
python -m src.main
```

> ⚠️ 不要在终端历史记录中保留敏感的凭证信息。推荐使用 `.env` 文件（已加入 `.gitignore`）配合工具加载，或每次手动 export 后立即运行。

## 📁 项目结构

```
ai-weekly-news/
├── .github/
│   └── workflows/
│       └── weekly_news.yml       # GitHub Actions 定时任务
├── src/
│   ├── __init__.py               # 包入口
│   ├── fetchers/                 # 数据抓取模块
│   │   ├── __init__.py
│   │   ├── rss_fetcher.py        # RSS 源抓取器
│   │   ├── hackernews_fetcher.py # Hacker News API 抓取器
│   │   └── arxiv_fetcher.py      # arXiv 论文抓取器
│   ├── notifier/                 # 消息推送模块
│   │   ├── __init__.py
│   │   └── feishu.py             # 飞书自建应用推送
│   ├── processor.py              # 去重/过滤/排序处理器
│   └── main.py                   # 主入口
├── config.yaml                   # 数据源和参数配置
├── requirements.txt              # Python 依赖
├── .gitignore                    # Git 忽略规则
└── README.md                     # 本文件
```

## 🔍 工作流程

```
config.yaml → Fetchers → Processor → Notifier → 飞书群
    │              │           │           │
    │              │           │           └─ 获取 token → 构建卡片 → 调用消息 API
    │              │           └─ 去重 → 过滤 → 分组 → 排序
    │              └─ RSS / HackerNews / arXiv
    └─ 数据源配置 + 参数
```

## 🔐 鉴权方式说明

本项目使用飞书**自建应用**方式（非自定义机器人 Webhook）推送消息：

1. 程序启动时检查 `FEISHU_APP_ID`、`FEISHU_APP_SECRET`、`FEISHU_CHAT_ID` 三个环境变量，缺少任何一个则报错退出并给出明确提示
2. 用 `App ID + App Secret` 调用飞书鉴权 API 获取 `tenant_access_token`（有效期 2 小时，每次推送时实时获取）
3. 用 `tenant_access_token` 调用飞书消息 API 发送卡片消息到指定 chat_id
4. 所有敏感凭证仅存储在 GitHub Secrets 中，代码和配置文件中不包含任何真实 ID 或密钥

## ❓ 常见问题

### Q: 为什么我没有收到消息？

1. 检查 GitHub Actions 运行日志，确认是否有报错
2. 确认 `FEISHU_APP_ID`、`FEISHU_APP_SECRET`、`FEISHU_CHAT_ID` 三个 Secret 全部配置正确
3. 确认飞书自建应用已通过管理员审核并发布
4. 确认机器人权限 `im:message:send_as_bot` 已添加并生效
5. 确认机器人已成功加入目标群聊
6. 确认 `FEISHU_CHAT_ID` 是目标群的 chat_id（不是 user_id 或 open_id）

### Q: 获取 tenant_access_token 失败？

可能原因：
- `FEISHU_APP_ID` 或 `FEISHU_APP_SECRET` 填写错误
- 应用未通过管理员审核
- 飞书开放平台对该应用有频率限制

在 GitHub Actions 日志中可以看到具体的飞书 API 错误码和错误信息。

### Q: 发送消息返回"无权限"？

检查机器人是否获取了 `im:message:send_as_bot` 权限，且应用版本已发布。如果是新添加的权限，需要在权限管理页面重新创建版本并发布。

### Q: 如何获取 chat_id？

推荐使用飞书 API 调试台：
1. 打开 https://open.feishu.cn/api-explorer/
2. 找到「获取用户或机器人所在的群列表」接口（`GET /im/v1/chats`）
3. 切换到 tenant_access_token 标签，获取 token 后发起调用
4. 从响应中找到目标群的 `chat_id`

### Q: 环境变量配置后运行提示"缺失"？

确认环境变量的 key 名称完全一致（区分大小写）：
- `FEISHU_APP_ID`（不是 `FEISHU_APPID`）
- `FEISHU_APP_SECRET`（不是 `FEISHU_APP_KEY`）
- `FEISHU_CHAT_ID`（不是 `FEISHU_CHATID`）

### Q: 如何调试抓取结果？

在 GitHub Actions 的运行日志中可以查看详细信息：
- 每个源的抓取结果（✓ 成功 / ✗ 失败）
- 去重前后的数据量变化
- 每个分类的条目数量
- tenant_access_token 获取状态

### Q: arXiv 抓取失败怎么办？

arXiv API 有时会限流，临时失败不会影响其他源。如果经常失败，可以在 `config.yaml` 中将 `arxiv.enabled` 设为 `false`。

### Q: 如何贡献新的数据源？

欢迎 PR！只需在 `config.yaml` 中添加 RSS 源配置即可。如果是 API 类型的源，可以新建一个 Fetcher 类放在 `src/fetchers/` 目录下。

## 📄 许可

MIT License - 自由使用、修改和分发。

---

🤖 由 AI Weekly News Bot 自动生成 | 有问题欢迎提 Issue
