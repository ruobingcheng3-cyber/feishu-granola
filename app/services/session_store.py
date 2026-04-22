"""
Redis 会话管理
存储用户的 /开始记录 状态
"""
import json
from typing import Optional
import redis.asyncio as aioredis
from loguru import logger

from app.core.config import settings

_redis: Optional[aioredis.Redis] = None


async def get_redis() -> aioredis.Redis:
    global _redis
    if _redis is None:
        _redis = aioredis.from_url(settings.redis_url, decode_responses=True)
    return _redis


def _session_key(user_id: str) -> str:
    return f"granola:session:{user_id}"


async def start_session(user_id: str, open_id: str, start_time_ms: int, db_session_id: int):
    """
    用户发送 /开始记录 时，在 Redis 中记录会话状态

    存储结构：
    {
        "open_id": "...",
        "start_time_ms": 1700000000000,
        "db_session_id": 1,
        "status": "recording"
    }
    """
    r = await get_redis()
    data = {
        "open_id": open_id,
        "start_time_ms": start_time_ms,
        "db_session_id": db_session_id,
        "status": "recording",
    }
    await r.setex(
        _session_key(user_id),
        settings.session_ttl,
        json.dumps(data, ensure_ascii=False),
    )
    logger.info(f"用户 {user_id} 开始记录会话，db_session_id={db_session_id}")


async def get_session(user_id: str) -> Optional[dict]:
    """获取用户当前会话状态，不存在返回 None"""
    r = await get_redis()
    raw = await r.get(_session_key(user_id))
    if not raw:
        return None
    return json.loads(raw)


async def update_session_status(user_id: str, status: str):
    """更新会话状态（recording / processing / done / error）"""
    r = await get_redis()
    key = _session_key(user_id)
    raw = await r.get(key)
    if not raw:
        return
    data = json.loads(raw)
    data["status"] = status
    ttl = await r.ttl(key)
    await r.setex(key, max(ttl, 60), json.dumps(data, ensure_ascii=False))


async def end_session(user_id: str):
    """清除用户会话（完成或取消后调用）"""
    r = await get_redis()
    await r.delete(_session_key(user_id))
    logger.info(f"用户 {user_id} 会话已清除")
