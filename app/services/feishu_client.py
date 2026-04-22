"""
飞书 API 客户端
封装 tenant_access_token 获取、消息发送、妙计拉取等核心接口
"""
import time
import asyncio
from typing import Optional
import httpx
from loguru import logger
from tenacity import retry, stop_after_attempt, wait_exponential

from app.core.config import settings

FEISHU_BASE = "https://open.feishu.cn/open-apis"


class FeishuClient:
    def __init__(self):
        self._token: Optional[str] = None
        self._token_expire: float = 0
        self._client = httpx.AsyncClient(timeout=30)

    # ─────────────────────────────────────────
    # Token 管理
    # ─────────────────────────────────────────

    async def get_tenant_token(self) -> str:
        """获取 tenant_access_token，自动缓存（有效期内复用）"""
        if self._token and time.time() < self._token_expire - 60:
            return self._token

        resp = await self._client.post(
            f"{FEISHU_BASE}/auth/v3/tenant_access_token/internal",
            json={
                "app_id": settings.feishu_app_id,
                "app_secret": settings.feishu_app_secret,
            },
        )
        data = resp.json()
        if data.get("code") != 0:
            raise RuntimeError(f"获取 tenant_token 失败: {data}")

        self._token = data["tenant_access_token"]
        self._token_expire = time.time() + data.get("expire", 7200)
        logger.debug("tenant_access_token 已刷新")
        return self._token

    def _auth_headers(self, token: str) -> dict:
        return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}

    # ─────────────────────────────────────────
    # 消息发送
    # ─────────────────────────────────────────

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(min=1, max=8))
    async def send_text(self, open_id: str, text: str) -> dict:
        """向用户发送纯文本消息"""
        token = await self.get_tenant_token()
        resp = await self._client.post(
            f"{FEISHU_BASE}/im/v1/messages?receive_id_type=open_id",
            headers=self._auth_headers(token),
            json={
                "receive_id": open_id,
                "msg_type": "text",
                "content": f'{{"text": "{text}"}}',
            },
        )
        data = resp.json()
        if data.get("code") != 0:
            logger.error(f"发送文本消息失败: {data}")
        return data

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(min=1, max=8))
    async def send_card(self, open_id: str, card: dict) -> dict:
        """向用户发送交互卡片"""
        import json

        token = await self.get_tenant_token()
        resp = await self._client.post(
            f"{FEISHU_BASE}/im/v1/messages?receive_id_type=open_id",
            headers=self._auth_headers(token),
            json={
                "receive_id": open_id,
                "msg_type": "interactive",
                "content": json.dumps(card),
            },
        )
        data = resp.json()
        if data.get("code") != 0:
            logger.error(f"发送卡片失败: {data}")
        return data

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(min=1, max=8))
    async def update_card(self, message_id: str, card: dict) -> dict:
        """更新已发送的交互卡片（用于"重新生成"）"""
        import json

        token = await self.get_tenant_token()
        resp = await self._client.patch(
            f"{FEISHU_BASE}/im/v1/messages/{message_id}",
            headers=self._auth_headers(token),
            json={"content": json.dumps(card)},
        )
        return resp.json()

    # ─────────────────────────────────────────
    # 妙计 API
    # ─────────────────────────────────────────

    async def get_minutes_list(self, user_access_token: Optional[str] = None) -> dict:
        """
        获取妙计列表
        优先使用 user_access_token（用户授权），降级使用 tenant_access_token
        """
        if user_access_token:
            headers = self._auth_headers(user_access_token)
        else:
            token = await self.get_tenant_token()
            headers = self._auth_headers(token)

        resp = await self._client.get(
            f"{FEISHU_BASE}/minutes/v1/minutes",
            headers=headers,
            params={"page_size": 20},
        )
        return resp.json()

    async def get_minutes_content(
        self, minutes_token: str, user_access_token: Optional[str] = None
    ) -> dict:
        """
        获取妙计全文（含 Speaker + Timestamp）
        返回结构：
        {
          "code": 0,
          "data": {
            "minutes": {
              "object_token": "...",
              "start_time": 1700000000,   # 会议开始 Unix 时间戳（秒）
              "sentences": [
                {
                  "speaker_id": "...",
                  "speaker_name": "张三",
                  "start_time": 5000,     # 相对会议开始的毫秒偏移
                  "stop_time": 8000,
                  "words": [{"word": "你好", ...}]
                }
              ]
            }
          }
        }
        """
        if user_access_token:
            headers = self._auth_headers(user_access_token)
        else:
            token = await self.get_tenant_token()
            headers = self._auth_headers(token)

        resp = await self._client.get(
            f"{FEISHU_BASE}/minutes/v1/minutes/{minutes_token}",
            headers=headers,
            params={"user_id_type": "open_id"},
        )
        return resp.json()

    async def poll_minutes_ready(
        self,
        minutes_token: str,
        user_access_token: Optional[str] = None,
        max_retries: int = None,
        interval: int = None,
    ) -> dict:
        """
        轮询妙计内容直到就绪（有 sentences 数据）
        """
        max_retries = max_retries or settings.minutes_poll_max_retries
        interval = interval or settings.minutes_poll_interval

        for attempt in range(max_retries):
            logger.info(f"轮询妙计内容 [{attempt + 1}/{max_retries}] token={minutes_token}")
            data = await self.get_minutes_content(minutes_token, user_access_token)

            if data.get("code") == 0:
                sentences = data.get("data", {}).get("minutes", {}).get("sentences", [])
                if sentences:
                    logger.info(f"妙计内容就绪，共 {len(sentences)} 条句子")
                    return data

            if attempt < max_retries - 1:
                await asyncio.sleep(interval)

        raise TimeoutError(f"妙计内容在 {max_retries * interval}s 内未就绪")

    # ─────────────────────────────────────────
    # 用户信息
    # ─────────────────────────────────────────

    async def get_user_info(self, open_id: str) -> dict:
        """获取用户基本信息"""
        token = await self.get_tenant_token()
        resp = await self._client.get(
            f"{FEISHU_BASE}/contact/v3/users/{open_id}",
            headers=self._auth_headers(token),
            params={"user_id_type": "open_id"},
        )
        return resp.json()


# 全局单例
feishu_client = FeishuClient()
