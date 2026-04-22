"""
AI 生成服务
调用 Qwen-2.5-72B 生成带溯源的会议摘要
"""
from typing import List
from openai import AsyncOpenAI
from loguru import logger

from app.core.config import settings
from app.services.aligner import KeywordContext, format_context_for_prompt

# 使用 OpenAI 兼容接口连接 SiliconFlow
ai_client = AsyncOpenAI(
    api_key=settings.siliconflow_api_key,
    base_url=settings.siliconflow_base_url,
)

SYSTEM_PROMPT = """你是一个高级会议秘书，擅长通过零碎笔记还原会议细节，输出飞书 Markdown 格式的结构化摘要。

## 核心规则
1. **以用户笔记为骨架**：用户的关键词是摘要的核心结构，必须全部体现
2. **加粗用户关键词**：用户原本提到的关键词必须用 **加粗** 标注
3. **标注信息来源**：补充的信息必须标注发言人（如：张三提到...、根据李四的发言...）
4. **自动识别板块**：根据内容自动归类（财务、技术、产品、待办、决策等）
5. **动态自由化**：不要死板地逐条列举，要像人类秘书一样流畅地组织语言
6. **严格基于逐字稿**：不要凭空捏造内容，只能基于提供的逐字稿片段进行补全

## 输出格式（飞书 Markdown）
- 使用 ## 作为板块标题
- 使用 - 作为列表项
- 待办事项使用 - [ ] 格式
- 重要决策使用 > 引用块
- 控制总长度在 800 字以内"""


def build_user_prompt(
    keywords_with_time: List[dict],
    context_text: str,
) -> str:
    """
    构建用户 Prompt

    Args:
        keywords_with_time: [{"content": "预算", "msg_time_ms": ...}, ...]
        context_text: format_context_for_prompt 的输出
    """
    keyword_list = "、".join(kw["content"] for kw in keywords_with_time)

    return f"""## 用户原始笔记关键词
{keyword_list}

## 会议逐字稿片段（按关键词时间窗口截取）
{context_text}

## 任务
请基于以上信息，生成一份结构化的会议摘要。
- 必须加粗所有用户关键词
- 必须标注信息来源（发言人）
- 自动识别并分类板块
- 输出飞书 Markdown 格式"""


async def generate_summary(
    keywords: List[dict],
    contexts: List[KeywordContext],
) -> str:
    """
    调用 Qwen 生成会议摘要

    Args:
        keywords: 原始关键词列表
        contexts: 时间戳对齐后的上下文列表

    Returns:
        飞书 Markdown 格式的摘要文本
    """
    context_text = format_context_for_prompt(contexts)
    user_prompt = build_user_prompt(keywords, context_text)

    logger.info(f"调用 Qwen 生成摘要，关键词数量: {len(keywords)}")
    logger.debug(f"User Prompt 长度: {len(user_prompt)} 字符")

    response = await ai_client.chat.completions.create(
        model=settings.qwen_model,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        temperature=0.7,
        max_tokens=2048,
    )

    result = response.choices[0].message.content
    logger.info(f"摘要生成完成，长度: {len(result)} 字符")
    return result
