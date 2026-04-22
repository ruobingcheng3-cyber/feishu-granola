"""
数据库模型定义
"""
from datetime import datetime
from sqlalchemy import Column, Integer, String, BigInteger, DateTime, Text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.core.config import settings

engine = create_async_engine(settings.database_url, echo=settings.debug)
AsyncSessionLocal = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


class Keyword(Base):
    """用户发送的关键词记录"""

    __tablename__ = "keywords"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(String(64), nullable=False, index=True)
    open_id = Column(String(64), nullable=False)
    content = Column(Text, nullable=False)
    # 消息发送时间（Unix 时间戳，毫秒）
    msg_time_ms = Column(BigInteger, nullable=False)
    # 关联的会议 session key（/开始记录 时写入）
    session_key = Column(String(128), nullable=True, index=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    def __repr__(self):
        return f"<Keyword id={self.id} user={self.user_id} content={self.content!r}>"


class MeetingSession(Base):
    """会议记录会话"""

    __tablename__ = "meeting_sessions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(String(64), nullable=False, index=True)
    open_id = Column(String(64), nullable=False)
    # 用户发送 /开始记录 的时间（Unix 时间戳，毫秒）
    start_time_ms = Column(BigInteger, nullable=False)
    # 飞书妙计 object_token
    minutes_token = Column(String(128), nullable=True)
    # 会议实际开始时间（从妙计 metadata 获取，Unix 时间戳，秒）
    meeting_start_unix = Column(BigInteger, nullable=True)
    status = Column(String(32), default="recording")  # recording / processing / done / error
    result_card_id = Column(String(128), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


async def init_db():
    """初始化数据库表"""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def get_db():
    """FastAPI 依赖注入：获取数据库会话"""
    async with AsyncSessionLocal() as session:
        yield session
