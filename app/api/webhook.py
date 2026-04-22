"""
飞书 Webhook 事件处理路由
接收飞书推送的消息事件和妙计状态变更事件
"""
import time
import asyncio
import hashlib
import hmac
import base64
from typing import Optional

from fastapi import APIRouter, Request, HTTPException, BackgroundTasks
from loguru import logger
from sqlalchemy import select

from app.core.config import settings
from app.models.database import Keyword, MeetingSession, AsyncSessionLocal
from app.services.feishu_client import feishu_client
from app.services.session_store import start_session, get_session
from app.services.orchestrator import handle_minutes_completed, handle_regenerate

router = APIRouter(prefix="/webhook", tags=["webhook"])


# ─────────────────────────────────────────
# 签名验证
# ─────────────────────────────────────────

def verify_feishu_signature(timestamp: str, nonce: str, body: bytes, signature: str) -> bool:
    """验证飞书 Webhook 签名"""
    if not settings.feishu_encrypt_key:
        return True  # 未配置加密则跳过验证

    content = timestamp + nonce + settings.feishu_encrypt_key + body.decode("utf-8")
    expected = hashlib.sha256(content.encode("utf-8")).hexdigest()
    return hmac.compare_digest(expected, signature)


# ─────────────────────────────────────────
# 主 Webhook 入口
# ─────────────────────────────────────────

@router.post("/feishu")
async def feishu_webhook(request: Request, background_tasks: BackgroundTasks):
    """
    飞书事件订阅 Webhook 入口
    处理：
    - URL 验证（challenge）
    - 消息事件（im.message.receive_v1）
    - 妙计状态变更（minutes.instance.status_changed）
    - 卡片回调（card.action.trigger）
    """
    body = await request.body()
    data = await request.json()

    # ── URL 验证 ──
    if "challenge" in data:
        logger.info("飞书 URL 验证请求")
        return {"challenge": data["challenge"]}

    # ── 签名验证 ──
    timestamp = request.headers.get("X-Lark-Request-Timestamp", "")
    nonce = request.headers.get("X-Lark-Request-Nonce", "")
    signature = request.headers.get("X-Lark-Signature", "")
    if signature and not verify_feishu_signature(timestamp, nonce, body, signature):
        raise HTTPException(status_code=401, detail="签名验证失败")

    # ── 事件路由 ──
    header = data.get("header", {})
    event_type = header.get("event_type", "")
    event = data.get("event", {})

    logger.info(f"收到飞书事件: {event_type}")

    if event_type == "im.message.receive_v1":
        background_tasks.add_task(_handle_message, event)

    elif event_type == "minutes.instance.status_changed":
        background_tasks.add_task(_handle_minutes_status_changed, event)

    elif event_type == "card.action.trigger":
        # 卡片按钮回调需要同步返回（飞书要求 3s 内响应）
        return await _handle_card_action(data)

    # 飞书要求所有事件返回 200
    return {"code": 0}


# ─────────────────────────────────────────
# 消息事件处理
# ─────────────────────────────────────────

async def _handle_message(event: dict):
    """处理用户发送的消息"""
    try:
        sender = event.get("sender", {})
        user_id = sender.get("sender_id", {}).get("user_id", "")
        open_id = sender.get("sender_id", {}).get("open_id", "")
        message = event.get("message", {})
        msg_type = message.get("message_type", "")
        msg_time_ms = int(message.get("create_time", str(int(time.time() * 1000))))

        if msg_type != "text":
            return

        import json
        content = json.loads(message.get("content", "{}"))
        text = content.get("text", "").strip()

        logger.info(f"收到消息: user={user_id} text={text!r}")

        # ── 命令处理 ──
        if text in ("/开始记录", "/start"):
            await _cmd_start_recording(user_id, open_id, msg_time_ms)

        elif text in ("/停止记录", "/stop"):
            await _cmd_stop_recording(user_id, open_id)

        elif text in ("/帮助", "/help"):
            await _cmd_help(open_id)

        else:
            # 普通消息 → 作为关键词存储
            await _save_keyword(user_id, open_id, text, msg_time_ms)

    except Exception as e:
        logger.exception(f"处理消息事件失败: {e}")


async def _cmd_start_recording(user_id: str, open_id: str, msg_time_ms: int):
    """处理 /开始记录 命令"""
    existing = await get_session(user_id)
    if existing and existing.get("status") == "recording":
        await feishu_client.send_text(open_id, "⚠️ 你已经在记录中了！发送关键词即可，会议结束后自动生成摘要。")
        return

    # 创建数据库记录
    async with AsyncSessionLocal() as db:
        meeting_session = MeetingSession(
            user_id=user_id,
            open_id=open_id,
            start_time_ms=msg_time_ms,
            status="recording",
        )
        db.add(meeting_session)
        await db.commit()
        await db.refresh(meeting_session)
        db_session_id = meeting_session.id

    # 写入 Redis
    await start_session(user_id, open_id, msg_time_ms, db_session_id)

    await feishu_client.send_text(
        open_id,
        "✅ 开始记录！\n\n现在你可以随时发送关键词，我会帮你记录。\n会议结束后，飞书妙计完成转写时，我会自动生成带溯源的摘要。\n\n发送 /停止记录 可手动结束。",
    )


async def _cmd_stop_recording(user_id: str, open_id: str):
    """处理 /停止记录 命令"""
    from app.services.session_store import end_session

    session = await get_session(user_id)
    if not session:
        await feishu_client.send_text(open_id, "⚠️ 当前没有进行中的记录会话。")
        return

    await end_session(user_id)
    await feishu_client.send_text(open_id, "⏹ 已停止记录。如需生成摘要，请等待飞书妙计完成转写后重新触发。")


async def _cmd_help(open_id: str):
    """发送帮助信息"""
    help_text = (
        "📖 **Feishu-Granola AI 助手使用指南**\n\n"
        "**基本流程：**\n"
        "1. 会议开始前发送 `/开始记录`\n"
        "2. 会议中随时发送关键词（如：预算、API对接、张三负责）\n"
        "3. 会议结束后，妙计完成转写时自动生成摘要\n\n"
        "**命令列表：**\n"
        "• `/开始记录` 或 `/start` — 开始记录会话\n"
        "• `/停止记录` 或 `/stop` — 停止记录\n"
        "• `/帮助` 或 `/help` — 显示此帮助\n\n"
        "**提示：** 关键词越具体，摘要越准确！"
    )
    await feishu_client.send_text(open_id, help_text)


async def _save_keyword(user_id: str, open_id: str, text: str, msg_time_ms: int):
    """将用户消息作为关键词存储"""
    session = await get_session(user_id)
    if not session:
        # 未开始记录，提示用户
        await feishu_client.send_text(
            open_id,
            f"💡 收到关键词「{text}」，但你还没有开始记录会话。\n发送 /开始记录 后再试。",
        )
        return

    async with AsyncSessionLocal() as db:
        keyword = Keyword(
            user_id=user_id,
            open_id=open_id,
            content=text,
            msg_time_ms=msg_time_ms,
            session_key=str(session.get("db_session_id", "")),
        )
        db.add(keyword)
        await db.commit()

    logger.info(f"关键词已存储: user={user_id} content={text!r}")
    # 静默确认（不回复，避免打扰）


# ─────────────────────────────────────────
# 妙计状态变更事件
# ─────────────────────────────────────────

async def _handle_minutes_status_changed(event: dict):
    """
    处理妙计状态变更事件
    Status 4 = 转写完成
    """
    try:
        status = event.get("status")
        minutes_token = event.get("object_token", "")
        owner_id = event.get("owner_id", {})
        user_id = owner_id.get("user_id", "")
        open_id = owner_id.get("open_id", "")

        logger.info(f"妙计状态变更: status={status} token={minutes_token} user={user_id}")

        if str(status) != "4":
            logger.debug(f"妙计状态 {status} 不是完成状态，忽略")
            return

        if not user_id or not minutes_token:
            logger.warning("妙计事件缺少 user_id 或 minutes_token")
            return

        await handle_minutes_completed(
            minutes_token=minutes_token,
            user_id=user_id,
            open_id=open_id,
        )

    except Exception as e:
        logger.exception(f"处理妙计状态变更失败: {e}")


# ─────────────────────────────────────────
# 卡片按钮回调
# ─────────────────────────────────────────

async def _handle_card_action(data: dict) -> dict:
    """处理卡片按钮点击回调"""
    try:
        action = data.get("action", {})
        value = action.get("value", {})
        action_type = value.get("action", "")
        session_id = int(value.get("session_id", 0))

        operator = data.get("operator", {})
        open_id = operator.get("open_id", "")

        logger.info(f"卡片回调: action={action_type} session_id={session_id} user={open_id}")

        if action_type == "regenerate":
            # 异步处理，立即返回
            asyncio.create_task(handle_regenerate(session_id, open_id))
            return {
                "toast": {
                    "type": "info",
                    "content": "正在重新生成，请稍候...",
                }
            }

        elif action_type == "copy":
            # 复制功能由前端处理，这里只返回 toast
            return {
                "toast": {
                    "type": "success",
                    "content": "已复制到剪贴板",
                }
            }

    except Exception as e:
        logger.exception(f"处理卡片回调失败: {e}")

    return {"code": 0}
