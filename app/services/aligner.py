"""
时间戳对齐算法
将用户关键词的消息时间与妙计逐字稿进行时间窗口匹配
"""
from dataclasses import dataclass
from typing import List, Optional
from loguru import logger

from app.core.config import settings


@dataclass
class Sentence:
    """妙计中的一条句子"""
    speaker_name: str
    start_time_ms: int   # 相对会议开始的毫秒偏移
    stop_time_ms: int
    text: str


@dataclass
class KeywordContext:
    """关键词 + 对齐到的上下文片段"""
    keyword: str
    msg_time_ms: int          # 用户发消息的 Unix 时间戳（毫秒）
    offset_ms: int            # 相对会议开始的偏移（毫秒）
    context_sentences: List[Sentence]  # 时间窗口内的句子


def parse_sentences(minutes_data: dict) -> List[Sentence]:
    """
    从妙计 API 响应中解析句子列表
    每条 sentence 的 words 拼接成完整文本
    """
    sentences = []
    raw_sentences = (
        minutes_data.get("data", {})
        .get("minutes", {})
        .get("sentences", [])
    )

    for s in raw_sentences:
        words = s.get("words", [])
        text = "".join(w.get("word", "") for w in words).strip()
        if not text:
            continue
        sentences.append(
            Sentence(
                speaker_name=s.get("speaker_name", "未知发言人"),
                start_time_ms=s.get("start_time", 0),
                stop_time_ms=s.get("stop_time", 0),
                text=text,
            )
        )

    logger.debug(f"解析妙计句子 {len(sentences)} 条")
    return sentences


def get_meeting_start_unix(minutes_data: dict) -> Optional[int]:
    """从妙计 metadata 获取会议开始的 Unix 时间戳（秒）"""
    return (
        minutes_data.get("data", {})
        .get("minutes", {})
        .get("start_time")
    )


def align_keyword(
    keyword: str,
    msg_time_ms: int,
    meeting_start_unix: int,
    sentences: List[Sentence],
    window_before_ms: Optional[int] = None,
    window_after_ms: Optional[int] = None,
) -> KeywordContext:
    """
    对单个关键词进行时间戳对齐

    Args:
        keyword: 关键词文本
        msg_time_ms: 用户发消息的 Unix 时间戳（毫秒）
        meeting_start_unix: 会议开始 Unix 时间戳（秒）
        sentences: 妙计句子列表
        window_before_ms: 向前查找窗口（毫秒），默认 3 分钟
        window_after_ms: 向后查找窗口（毫秒），默认 1 分钟

    Returns:
        KeywordContext 包含关键词和对齐的上下文句子
    """
    window_before_ms = window_before_ms or (settings.align_window_before * 1000)
    window_after_ms = window_after_ms or (settings.align_window_after * 1000)

    # 计算关键词相对会议开始的偏移（毫秒）
    offset_ms = msg_time_ms - (meeting_start_unix * 1000)

    # 处理边界情况：消息在会议开始前发送（可能是提前记录）
    if offset_ms < 0:
        logger.warning(
            f"关键词 '{keyword}' 发送时间早于会议开始 {abs(offset_ms)}ms，使用会议开头上下文"
        )
        offset_ms = 0

    # 时间窗口：[offset - before, offset + after]
    window_start = offset_ms - window_before_ms
    window_end = offset_ms + window_after_ms

    # 筛选窗口内的句子
    context_sentences = [
        s for s in sentences
        if s.start_time_ms <= window_end and s.stop_time_ms >= window_start
    ]

    logger.debug(
        f"关键词 '{keyword}' offset={offset_ms}ms "
        f"窗口=[{window_start}ms, {window_end}ms] "
        f"命中 {len(context_sentences)} 条句子"
    )

    return KeywordContext(
        keyword=keyword,
        msg_time_ms=msg_time_ms,
        offset_ms=offset_ms,
        context_sentences=context_sentences,
    )


def align_all_keywords(
    keywords: List[dict],
    meeting_start_unix: int,
    sentences: List[Sentence],
) -> List[KeywordContext]:
    """
    对所有关键词批量对齐

    Args:
        keywords: [{"content": "...", "msg_time_ms": 1700000000000}, ...]
        meeting_start_unix: 会议开始 Unix 时间戳（秒）
        sentences: 妙计句子列表

    Returns:
        List[KeywordContext]
    """
    results = []
    for kw in keywords:
        ctx = align_keyword(
            keyword=kw["content"],
            msg_time_ms=kw["msg_time_ms"],
            meeting_start_unix=meeting_start_unix,
            sentences=sentences,
        )
        results.append(ctx)

    return results


def format_context_for_prompt(contexts: List[KeywordContext]) -> str:
    """
    将对齐结果格式化为 Prompt 输入文本

    输出格式：
    === 关键词：预算 (会议第 5 分 30 秒) ===
    [00:03:20] 张三: 我们需要讨论一下 Q2 的预算分配...
    [00:05:10] 李四: 研发这边预计需要追加 20%...
    [00:06:45] 张三: 好的，我来整理一个方案...
    """
    lines = []
    for ctx in contexts:
        offset_sec = ctx.offset_ms // 1000
        minutes = offset_sec // 60
        seconds = offset_sec % 60
        lines.append(f"\n=== 关键词：{ctx.keyword} (会议第 {minutes} 分 {seconds} 秒) ===")

        if not ctx.context_sentences:
            lines.append("（该时间段无对应逐字稿内容）")
            continue

        for s in ctx.context_sentences:
            ts_sec = s.start_time_ms // 1000
            ts_min = ts_sec // 60
            ts_s = ts_sec % 60
            lines.append(f"[{ts_min:02d}:{ts_s:02d}] {s.speaker_name}: {s.text}")

    return "\n".join(lines)
