"""
飞书交互卡片构建器
生成结构化的会议摘要卡片
"""
import time
from typing import List


def build_summary_card(
    summary_markdown: str,
    keyword_count: int,
    meeting_duration_min: int,
    session_id: int,
) -> dict:
    """
    构建会议摘要交互卡片

    Args:
        summary_markdown: AI 生成的飞书 Markdown 摘要
        keyword_count: 用户关键词数量
        meeting_duration_min: 会议时长（分钟）
        session_id: 数据库中的 MeetingSession.id（用于重新生成回调）

    Returns:
        飞书卡片 JSON 结构
    """
    now = time.strftime("%Y-%m-%d %H:%M", time.localtime())

    return {
        "config": {"wide_screen_mode": True},
        "header": {
            "title": {
                "tag": "plain_text",
                "content": f"📝 会议摘要 · {now}",
            },
            "template": "blue",
        },
        "elements": [
            # 元信息行
            {
                "tag": "div",
                "fields": [
                    {
                        "is_short": True,
                        "text": {
                            "tag": "lark_md",
                            "content": f"**📌 关键词数量**\n{keyword_count} 条",
                        },
                    },
                    {
                        "is_short": True,
                        "text": {
                            "tag": "lark_md",
                            "content": f"**⏱ 会议时长**\n约 {meeting_duration_min} 分钟",
                        },
                    },
                ],
            },
            {"tag": "hr"},
            # 摘要正文
            {
                "tag": "div",
                "text": {
                    "tag": "lark_md",
                    "content": summary_markdown,
                },
            },
            {"tag": "hr"},
            # 操作按钮
            {
                "tag": "action",
                "actions": [
                    {
                        "tag": "button",
                        "text": {"tag": "plain_text", "content": "🔄 重新生成"},
                        "type": "primary",
                        "value": {
                            "action": "regenerate",
                            "session_id": str(session_id),
                        },
                    },
                    {
                        "tag": "button",
                        "text": {"tag": "plain_text", "content": "📋 复制全文"},
                        "type": "default",
                        "value": {
                            "action": "copy",
                            "session_id": str(session_id),
                        },
                    },
                ],
            },
            # 底部提示
            {
                "tag": "note",
                "elements": [
                    {
                        "tag": "plain_text",
                        "content": "由 Feishu-Granola AI 助手生成 · 基于飞书妙计逐字稿",
                    }
                ],
            },
        ],
    }


def build_processing_card(keyword_count: int) -> dict:
    """构建"处理中"状态卡片"""
    return {
        "config": {"wide_screen_mode": True},
        "header": {
            "title": {"tag": "plain_text", "content": "⏳ 正在生成摘要..."},
            "template": "yellow",
        },
        "elements": [
            {
                "tag": "div",
                "text": {
                    "tag": "lark_md",
                    "content": f"已收集到 **{keyword_count}** 条关键词，正在拉取妙计内容并生成摘要，请稍候...",
                },
            }
        ],
    }


def build_error_card(error_msg: str) -> dict:
    """构建错误提示卡片"""
    return {
        "config": {"wide_screen_mode": True},
        "header": {
            "title": {"tag": "plain_text", "content": "❌ 生成失败"},
            "template": "red",
        },
        "elements": [
            {
                "tag": "div",
                "text": {
                    "tag": "lark_md",
                    "content": f"**错误信息：**\n{error_msg}\n\n请检查配置后重试，或联系管理员。",
                },
            }
        ],
    }
