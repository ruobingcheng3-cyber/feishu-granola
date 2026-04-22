"""
FastAPI 应用入口
"""
from contextlib import asynccontextmanager
from fastapi import FastAPI
from loguru import logger
import sys
import os

from app.core.config import settings
from app.models.database import init_db
from app.api.webhook import router as webhook_router

# ─────────────────────────────────────────
# 日志配置
# ─────────────────────────────────────────
logger.remove()
logger.add(
    sys.stdout,
    format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | <cyan>{name}</cyan>:<cyan>{line}</cyan> - <level>{message}</level>",
    level="DEBUG" if settings.debug else "INFO",
)
logger.add(
    "logs/app.log",
    rotation="10 MB",
    retention="7 days",
    encoding="utf-8",
    level="INFO",
)


# ─────────────────────────────────────────
# 应用生命周期
# ─────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("🚀 Feishu-Granola AI 助手启动中...")

    # 确保数据目录存在
    os.makedirs("data", exist_ok=True)
    os.makedirs("logs", exist_ok=True)

    # 初始化数据库
    await init_db()
    logger.info("✅ 数据库初始化完成")

    yield

    logger.info("👋 服务关闭")


# ─────────────────────────────────────────
# FastAPI 实例
# ─────────────────────────────────────────
app = FastAPI(
    title="Feishu-Granola AI 助手",
    description="以用户零碎笔记为骨架，通过时间戳锚定飞书妙计原文，实现带溯源的动态补全",
    version="1.0.0",
    lifespan=lifespan,
)

# 注册路由
app.include_router(webhook_router)


@app.get("/")
async def root():
    return {"status": "ok", "service": "Feishu-Granola AI 助手"}


@app.get("/health")
async def health():
    return {"status": "healthy"}


# ─────────────────────────────────────────
# 启动入口
# ─────────────────────────────────────────
if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "main:app",
        host=settings.app_host,
        port=settings.app_port,
        reload=settings.debug,
        log_level="debug" if settings.debug else "info",
    )
