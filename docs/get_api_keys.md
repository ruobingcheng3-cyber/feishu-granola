# 获取 API 密钥指南

## 1️⃣ FEISHU_APP_ID / FEISHU_APP_SECRET

### 步骤 1：进入飞书开放平台

1. 访问 https://open.feishu.cn/app
2. 用你的飞书账号登录（需要企业管理员权限）

### 步骤 2：创建应用

1. 点击「创建企业自建应用」
2. 填写应用信息：
   - **应用名称**：Granola AI 助手
   - **应用描述**：以用户零碎笔记为骨架，通过时间戳锚定飞书妙计原文，实现带溯源的动态补全
   - **应用分类**：选择「效率工具」或「其他」

### 步骤 3：获取凭证

创建后，进入应用详情页面，在「凭证与基础信息」中找到：

```
App ID:     cli_xxxxxxxxxxxxxxxx
App Secret: xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
```

**复制这两个值到 .env：**
```
FEISHU_APP_ID=cli_xxxxxxxxxxxxxxxx
FEISHU_APP_SECRET=xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
```

---

## 2️⃣ FEISHU_VERIFICATION_TOKEN

### 步骤 1：配置事件订阅

1. 在应用详情页，找到「事件订阅」
2. 点击「创建事件订阅」
3. 飞书会自动生成一个 **Verification Token**

```
Verification Token: xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
```

**复制到 .env：**
```
FEISHU_VERIFICATION_TOKEN=xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
```

> ⚠️ 这个 Token 用于验证 Webhook 请求的真实性，**不要泄露**

---

## 3️⃣ SILICONFLOW_API_KEY

### 步骤 1：注册 SiliconFlow

1. 访问 https://cloud.siliconflow.cn/
2. 用邮箱或手机注册账号
3. 完成实名认证（需要身份证）

### 步骤 2：获取 API Key

1. 登录后，进入「API 密钥」或「账户设置」
2. 点击「创建新密钥」
3. 复制生成的 API Key

```
sk-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
```

**复制到 .env：**
```
SILICONFLOW_API_KEY=sk-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
```

### 步骤 3：充值（可选但推荐）

- SiliconFlow 提供免费额度（通常 10-20 元）
- 如果免费额度用完，需要充值才能继续使用
- 充值路径：账户 → 余额 → 充值

---

## 完整的 .env 文件示例

```bash
# 飞书应用配置
FEISHU_APP_ID=cli_xxxxxxxxxxxxxxxx
FEISHU_APP_SECRET=xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
FEISHU_VERIFICATION_TOKEN=xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx

# SiliconFlow API
SILICONFLOW_API_KEY=sk-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx

# Redis（本地开发可用默认值）
REDIS_URL=redis://localhost:6379/0

# 其他配置（可选，有默认值）
DEBUG=true
QWEN_MODEL=Qwen/Qwen2.5-72B-Instruct
```

---

## ⚠️ 安全提示

1. **不要提交 .env 到 Git**（已在 .gitignore 中）
2. **不要在代码中硬编码密钥**
3. **定期轮换 API Key**（尤其是泄露后）
4. **不要分享你的 .env 文件**

---

## 🔍 验证配置是否正确

启动服务后，查看日志：

```bash
python main.py
```

如果看到以下输出，说明配置正确：

```
2026-04-01 14:00:00 | INFO | app.core.config - 配置加载成功
2026-04-01 14:00:01 | INFO | app.models.database - 数据库初始化完成
2026-04-01 14:00:02 | INFO | app.services.feishu_client - tenant_access_token 已刷新
```

如果出现错误，检查：
- [ ] FEISHU_APP_ID 和 FEISHU_APP_SECRET 是否正确
- [ ] SILICONFLOW_API_KEY 是否正确
- [ ] Redis 是否运行中（`redis-cli ping` 应返回 PONG）
