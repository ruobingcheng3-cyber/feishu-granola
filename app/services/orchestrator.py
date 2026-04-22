"""
核心业务流程编排
处理妙计完成事件：拉取内容 → 对齐 → 生成 → 推送
"""
import time
import asyncio
from typing import Optional
from loguru import logger
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.database import Keyword, MeetingSession, AsyncSessionLocal
from app.services.feishu_client import feishu_client
from app.services.aligner import parse_sentences, get_meeting_start_unix, align_all_keywords
from app.services.ai_service import generate_summary
from app.services.card_builder import build_summary_card, build_processing_card, build_error_card
from app.services.session_store import get_session, update_session_status, end_session


async def handle_minutes_completed(
    minutes_token: str,
    user_id: str,
    open_id: str,
    user_access_token: Optional[str] = None,
):
    """
    妙计完成事件的完整处理流程

    1. 查找用户当前会话
    2. 发送"处理中"卡片
    3. 拉取关键词
    4. 轮询妙计内容
    5. 时间戳对齐
    6. AI 生成摘要
    7. 推送结果卡片
    """
    logger.info(f"开始处理妙计完成事件: user={user_id} minutes_token={minutes_token}")

    # 1. 获取用户会话
    session_data = await get_session(user_id)
    if not session_data:
        logger.warning(f"用户 {user_id} 没有活跃的记录会话，忽略妙计事件")
        return

    db_session_id = session_data["db_session_id"]
    start_time_ms = session_data["start_time_ms"]

    # 2. 发送"处理中"卡片
    async with AsyncSessionLocal() as db:
        keywords = await _get_keywords(db, user_id, start_time_ms)

    if not keywords:
        await feishu_client.send_text(open_id, "⚠️ 未找到本次会议的关键词记录，请先发送 /开始记录 并记录关键词。")
        return

    processing_card = build_processing_card(len(keywords))
    card_resp = await feishu_client.send_card(open_id, processing_card)
    card_message_id = card_resp.get("data", {}).get("message_id")

    await update_session_status(user_id, "processing")

    try:
        # 3. 更新数据库中的 minutes_token
        async with AsyncSessionLocal() as db:
            stmt = select(MeetingSession).where(MeetingSession.id == db_session_id)
            result = await db.execute(stmt)
            meeting_session = result.scalar_one_or_none()
            if meeting_session:
                meeting_session.minutes_token = minutes_token
                meeting_session.status = "processing"
                await db.commit()

        # 4. 轮询妙计内容
        minutes_data = await feishu_client.poll_minutes_ready(
            minutes_token, user_access_token
        )

        # 5. 解析妙计
        sentences = parse_sentences(minutes_data)
        meeting_start_unix = get_meeting_start_unix(minutes_data)

        if not meeting_start_unix:
            raise ValueError("无法获取会议开始时间")

        # 计算会议时长
        if sentences:
            last_sentence = max(sentences, key=lambda s: s.stop_time_ms)
            duration_min = last_sentence.stop_time_ms // 1000 // 60
        else:
            duration_min = 0

        # 6. 时间戳对齐
        keyword_dicts = [
            {"content": kw.content, "msg_time_ms": kw.msg_time_ms}
            for kw in keywords
        ]
        contexts = align_all_keywords(keyword_dicts, meeting_start_unix, sentences)

        # 7. AI 生成摘要
        summary = await generate_summary(keyword_dicts, contexts)

        # 8. 构建并推送结果卡片
        result_card = build_summary_card(
            summary_markdown=summary,
            keyword_count=len(keywords),
            meeting_duration_min=duration_min,
            session_id=db_session_id,
        )

        if card_message_id:
            # 更新已发送的"处理中"卡片
            await feishu_client.update_card(card_message_id, result_card)
        else:
            await feishu_client.send_card(open_id, result_card)

        # 9. 更新数据库状态
        async with AsyncSessionLocal() as db:
            stmt = select(MeetingSession).where(MeetingSession.id == db_session_id)
            result = await db.execute(stmt)
            meeting_session = result.scalar_one_or_none()
            if meeting_session:
                meeting_session.status = "done"
                meeting_session.meeting_start_unix = meeting_start_unix
                if card_message_id:
                    meeting_session.result_card_id = card_message_id
                await db.commit()

        await end_session(user_id)
        logger.info(f"用户 {user_id} 摘要生成完成")

    except Exception as e:
        logger.exception(f"处理妙计事件失败: {e}")
        error_card = build_error_card(str(e))
        if card_message_id:
            await feishu_client.update_card(card_message_id, error_card)
        else:
            await feishu_client.send_card(open_id, error_card)

        await update_session_status(user_id, "error")

        async with AsyncSessionLocal() as db:
            stmt = select(MeetingSession).where(MeetingSession.id == db_session_id)
            result = await db.execute(stmt)
            meeting_session = result.scalar_one_or_none()
            if meeting_session:
                meeting_session.status = "error"
                await db.commit()


async def handle_regenerate(session_id: int, open_id: str):
    """处理"重新生成"按钮回调"""
    logger.info(f"重新生成请求: session_id={session_id}")

    async with AsyncSessionLocal() as db:
        stmt = select(MeetingSession).where(MeetingSession.id == session_id)
        result = await db.execute(stmt)
        meeting_session = result.scalar_one_or_none()

        if not meeting_session or not meeting_session.minutes_token:
            await feishu_client.send_text(open_id, "❌ 找不到对应的会议记录，无法重新生成。")
            return

        keywords = await _get_keywords(db, meeting_session.user_id, meeting_session.start_time_ms)

    if not keywords:
        await feishu_client.send_text(open_id, "❌ 找不到关键词记录。")
        return

    # 重新拉取妙计并生成
    await feishu_client.send_text(open_id, "🔄 正在重新生成摘要，请稍候...")

    try:
        minutes_data = await feishu_client.poll_minutes_ready(meeting_session.minutes_token)
        sentences = parse_sentences(minutes_data)
        meeting_start_unix = meeting_session.meeting_start_unix or get_meeting_start_unix(minutes_data)

        keyword_dicts = [
            {"content": kw.content, "msg_time_ms": kw.msg_time_ms}
            for kw in keywords
        ]
        contexts = align_all_keywords(keyword_dicts, meeting_start_unix, sentences)
        summary = await generate_summary(keyword_dicts, contexts)

        duration_min = max((s.stop_time_ms for s in sentences), default=0) // 1000 // 60
        result_card = build_summary_card(
            summary_markdown=summary,
            keyword_count=len(keywords),
            meeting_duration_min=duration_min,
            session_id=session_id,
        )
        await feishu_client.send_card(open_id, result_card)

    except Exception as e:
        logger.exception(f"重新生成失败: {e}")
        await feishu_client.send_text(open_id, f"❌ 重新生成失败：{e}")


async def _get_keywords(db: AsyncSession, user_id: str, start_time_ms: int):
    """查询用户在会议期间发送的所有关键词"""
    stmt = (
        select(Keyword)
        .where(
            Keyword.user_id == user_id,
            Keyword.msg_time_ms >= start_time_ms,
        )
        .order_by(Keyword.msg_time_ms)
    )
    result = await db.execute(stmt)
    return result.scalars().all()
