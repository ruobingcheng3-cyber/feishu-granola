"""
本地测试脚本
模拟飞书妙计完成事件，验证完整流程
"""
import asyncio
import json
import time
import sys
import os

# 添加项目根目录到 Python 路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.services.aligner import (
    parse_sentences,
    align_all_keywords,
    format_context_for_prompt,
)
from app.services.ai_service import generate_summary


# ─────────────────────────────────────────
# 模拟数据
# ─────────────────────────────────────────

MOCK_MINUTES_DATA = {
    "code": 0,
    "data": {
        "minutes": {
            "object_token": "mock_token_001",
            "start_time": 1700000000,  # 会议开始 Unix 时间戳（秒）
            "sentences": [
                {
                    "speaker_name": "张三",
                    "start_time": 10000,   # 10s
                    "stop_time": 25000,
                    "words": [{"word": "今天我们主要讨论Q2的预算分配问题"}],
                },
                {
                    "speaker_name": "李四",
                    "start_time": 30000,   # 30s
                    "stop_time": 55000,
                    "words": [{"word": "研发这边预计需要追加20%的投入，主要用于新功能开发"}],
                },
                {
                    "speaker_name": "张三",
                    "start_time": 60000,   # 1min
                    "stop_time": 90000,
                    "words": [{"word": "好的，我来整理一个预算方案，下周五前给大家"}],
                },
                {
                    "speaker_name": "王五",
                    "start_time": 120000,  # 2min
                    "stop_time": 160000,
                    "words": [{"word": "API对接这块，我们和第三方的接口文档已经拿到了"}],
                },
                {
                    "speaker_name": "李四",
                    "start_time": 165000,  # 2min 45s
                    "stop_time": 200000,
                    "words": [{"word": "API对接预计需要两周时间，我来负责这块"}],
                },
                {
                    "speaker_name": "张三",
                    "start_time": 210000,  # 3min 30s
                    "stop_time": 240000,
                    "words": [{"word": "好，那API对接就由李四负责，下周一给个进度更新"}],
                },
            ],
        }
    },
}

# 模拟用户关键词（msg_time_ms = 会议开始时间 + 偏移）
MEETING_START_UNIX = 1700000000
MOCK_KEYWORDS = [
    {
        "content": "预算",
        "msg_time_ms": (MEETING_START_UNIX + 45) * 1000,  # 会议第 45s 发送
    },
    {
        "content": "API对接",
        "msg_time_ms": (MEETING_START_UNIX + 150) * 1000,  # 会议第 2min 30s 发送
    },
]


# ─────────────────────────────────────────
# 测试函数
# ─────────────────────────────────────────

def test_aligner():
    """测试时间戳对齐算法"""
    print("\n" + "=" * 60)
    print("测试：时间戳对齐算法")
    print("=" * 60)

    sentences = parse_sentences(MOCK_MINUTES_DATA)
    print(f"解析到 {len(sentences)} 条句子")

    contexts = align_all_keywords(MOCK_KEYWORDS, MEETING_START_UNIX, sentences)

    for ctx in contexts:
        print(f"\n关键词：{ctx.keyword}")
        print(f"  消息偏移：{ctx.offset_ms / 1000:.1f}s")
        print(f"  命中句子：{len(ctx.context_sentences)} 条")
        for s in ctx.context_sentences:
            print(f"    [{s.start_time_ms/1000:.1f}s] {s.speaker_name}: {s.text}")

    context_text = format_context_for_prompt(contexts)
    print("\n格式化后的 Prompt 输入：")
    print(context_text)

    return contexts


async def test_ai_generation(contexts):
    """测试 AI 生成（需要配置 .env）"""
    print("\n" + "=" * 60)
    print("测试：AI 摘要生成")
    print("=" * 60)

    try:
        summary = await generate_summary(MOCK_KEYWORDS, contexts)
        print("生成的摘要：")
        print(summary)
    except Exception as e:
        print(f"AI 生成失败（可能未配置 API Key）: {e}")


async def main():
    # 1. 测试对齐算法（不需要 API Key）
    contexts = test_aligner()

    # 2. 测试 AI 生成（需要 .env 配置）
    if "--ai" in sys.argv:
        await test_ai_generation(contexts)
    else:
        print("\n💡 提示：运行 `python scripts/test_local.py --ai` 可测试 AI 生成（需配置 .env）")


if __name__ == "__main__":
    asyncio.run(main())
