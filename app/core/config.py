"""
应用配置管理
"""
from pydantic_settings import BaseSettings
from pydantic import Field


class Settings(BaseSettings):
    # 飞书应用
    feishu_app_id: str = Field(..., env="FEISHU_APP_ID")
    feishu_app_secret: str = Field(..., env="FEISHU_APP_SECRET")
    feishu_verification_token: str = Field(..., env="FEISHU_VERIFICATION_TOKEN")
    feishu_encrypt_key: str = Field("", env="FEISHU_ENCRYPT_KEY")

    # Redis
    redis_url: str = Field("redis://localhost:6379/0", env="REDIS_URL")
    session_ttl: int = Field(28800, env="SESSION_TTL")

    # 数据库
    database_url: str = Field(
        "sqlite+aiosqlite:///./data/granola.db", env="DATABASE_URL"
    )

    # AI
    siliconflow_api_key: str = Field(..., env="SILICONFLOW_API_KEY")
    siliconflow_base_url: str = Field(
        "https://api.siliconflow.cn/v1", env="SILICONFLOW_BASE_URL"
    )
    qwen_model: str = Field("Qwen/Qwen2.5-72B-Instruct", env="QWEN_MODEL")

    # 服务
    app_host: str = Field("0.0.0.0", env="APP_HOST")
    app_port: int = Field(8000, env="APP_PORT")
    debug: bool = Field(False, env="DEBUG")

    # 妙计轮询
    minutes_poll_interval: int = Field(30, env="MINUTES_POLL_INTERVAL")
    minutes_poll_max_retries: int = Field(10, env="MINUTES_POLL_MAX_RETRIES")

    # 时间戳对齐窗口（秒）
    align_window_before: int = Field(180, env="ALIGN_WINDOW_BEFORE")
    align_window_after: int = Field(60, env="ALIGN_WINDOW_AFTER")

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


settings = Settings()
