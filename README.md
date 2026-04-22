# Feishu-Granola AI 助手

> 以用户零碎笔记为骨架，通过时间戳锚定飞书妙计原文，实现带溯源的动态补全。

---

## 核心流程

```
用户发 /开始记录
    ↓
持续发送关键词（带 msg_time 存入 SQLite）
    ↓
飞书妙计完成 → Webhook 触发
    ↓
拉取妙计全文（带 Speaker + Timestamp）
    ↓
时间戳对齐：每个关键词 → [T-3min, T+1min] 上下文
    ↓
Qwen-2.5-72B 生成带溯源摘要
    ↓
推送飞书交互卡片（支持重新生成）
```

---

## 项目结构

```
feishu-granola/
├── main.py                      # FastAPI 应用入口
├── requirements.txt
├── .env.example                 # 环境变量模板
├── app/
│   ├── api/
│   │   └── webhook.py           # 飞书 Webhook 路由（消息/妙计/卡片回调）
│   ├── core/
│   │   └── config.py            # 配置管理（pydantic-settings）
│   ├── models/
│   │   └── database.py          # SQLAlchemy 模型（Keyword / MeetingSession）
│   └── services/
│       ├── feishu_client.py     # 飞书 API 客户端（Token/消息/妙计）
│       ├── session_store.py     # Redis 会话状态管理
│       ├── aligner.py           # 时间戳对齐算法（核心）
│       ├── ai_service.py        # Qwen AI 摘要生成
│       ├── card_builder.py      # 飞书交互卡片构建
│       └── orchestrator.py      # 业务流程编排
├── scripts/
│   ├── test_local.py            # 本地测试（无需飞书）
│   └── simulate_webhook.py      # 模拟 Webhook 事件
└── docs/
    └── feishu_setup.md          # 飞书开放平台配置指南
```

---

## 快速开始

### 1. 安装依赖

```bash
cd feishu-granola
python3 -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### 2. 配置环境变量

```bash
cp .env.example .env
# 编辑 .env，填入飞书应用凭证和 SiliconFlow API Key
```

### 3. 启动 Redis

```bash
# macOS
brew install redis && brew services start redis

# Docker
docker run -d -p 6379:6379 redis:alpine
```

### 4. 启动服务

```bash
python main.py
# 或开发模式（热重载）
DEBUG=true python main.py
```

### 5. 暴露公网地址（开发阶段）

```bash
# 使用 ngrok
ngrok http 8000

# 或 cpolar
cpolar http 8000
```

将生成的 HTTPS 地址填入飞书开放平台的事件订阅 URL：
`https://your-domain.ngrok.io/webhook/feishu`

---

## 飞书开放平台配置

详见 [docs/feishu_setup.md](docs/feishu_setup.md)

**需要申请的权限：**
- `minutes:minutes:readonly` — 读取妙计内容
- `im:message:send_as_bot` — 发送消息
- `im:message.p2p_msg:readonly` — 接收私聊消息

**需要订阅的事件：**
- `im.message.receive_v1` — 接收消息
- `minutes.instance.status_changed` — 妙计状态变更
- `card.action.trigger` — 卡片按钮回调

---

## 本地测试（无需飞书）

```bash
# 测试时间戳对齐算法
python scripts/test_local.py

# 同时测试 AI 生成（需配置 .env 中的 SILICONFLOW_API_KEY）
python scripts/test_local.py --ai
```

---

## 环境变量说明

| 变量 | 说明 | 必填 |
|------|------|------|
| `FEISHU_APP_ID` | 飞书应用 App ID | ✅ |
| `FEISHU_APP_SECRET` | 飞书应用 App Secret | ✅ |
| `FEISHU_VERIFICATION_TOKEN` | 事件订阅验证 Token | ✅ |
| `SILICONFLOW_API_KEY` | SiliconFlow API Key | ✅ |
| `REDIS_URL` | Redis 连接地址 | 默认 localhost |
| `QWEN_MODEL` | 使用的模型 | 默认 Qwen2.5-72B |
| `ALIGN_WINDOW_BEFORE` | 时间窗口向前（秒） | 默认 180 |
| `ALIGN_WINDOW_AFTER` | 时间窗口向后（秒） | 默认 60 |

---

## 技术要点

### 时间戳对齐算法

```
用户消息时间（Unix ms） - 会议开始时间（Unix s × 1000）= 偏移量 T（ms）
截取妙计中 [T - 3min, T + 1min] 的句子作为上下文
```

### Prompt 设计原则

- 以用户关键词为骨架，不是逐字稿摘要
- 必须加粗用户原始关键词
- 必须标注发言人来源
- 自动识别板块（财务/技术/待办/决策）

### 妙计内容就绪轮询

妙计 API 在 `status_changed` 触发后可能延迟 1-3 分钟才有完整内容，
服务会每 30s 轮询一次，最多等待 5 分钟。

---

## 已知限制

1. **妙计权限**：`minutes:minutes:readonly` 需要企业管理员审批
2. **OAuth2.0**：MVP 阶段使用 `tenant_access_token`，可读取企业内所有妙计
3. **并发**：当前为单用户串行处理，高并发场景建议引入任务队列（Celery/ARQ）
