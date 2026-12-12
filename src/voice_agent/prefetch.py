"""Tra cứu tài liệu bắt buộc mỗi lượt (KB_PREFETCH=true).

Đo bằng giọng nói (docs/EVALUATION.md) cho thấy LLM tự quyết có gọi ``search_knowledge`` hay
không: chỉ 10–11/28 lượt nó gọi tool này (F1, F2). Ở các lượt còn lại có lần bịa ("đổi thẻ khi
đủ 18 tuổi") hoặc từ chối nhầm câu có trong tài liệu. Prefetch chạy chính tool đó với câu STT
nghe được, rồi chèn vào context một cặp tin nhắn *tool call + tool result* như thể LLM đã gọi.
Vậy LLM luôn có kết quả tra cứu trước khi trả lời, và bớt được một lượt gọi LLM (chọn tool) mỗi
câu hỏi.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

from .config import AgentConfig
from .knowledge import KnowledgeBase
from .renewal import CHECK_CARD_RENEWAL, check_card_renewal, extract_renewal_args
from .tools import SEARCH_KNOWLEDGE, search_knowledge


def last_user_text(messages: list[dict]) -> str | None:
    """Nội dung tin nhắn cuối nếu đó là lượt người dùng (chưa được trả lời)."""
    if not messages or messages[-1].get("role") != "user":
        return None
    content = messages[-1].get("content")
    if isinstance(content, str):
        return content.strip() or None
    if isinstance(content, list):  # dạng nhiều phần: lấy các phần text
        text = " ".join(p.get("text", "") for p in content if isinstance(p, dict))
        return text.strip() or None
    return None


def prefetch_messages(
    call_id: str,
    query: str,
    result: dict[str, Any],
    name: str = SEARCH_KNOWLEDGE,
    arguments: dict[str, Any] | None = None,
) -> list[dict]:
    """Cặp tin nhắn chuẩn OpenAI: assistant gọi tool, rồi kết quả của tool."""
    args = {"query": query} if arguments is None else arguments
    return [
        {
            "role": "assistant",
            "tool_calls": [
                {
                    "id": call_id,
                    "type": "function",
                    "function": {
                        "name": name,
                        "arguments": json.dumps(args, ensure_ascii=False),
                    },
                }
            ],
        },
        {
            "role": "tool",
            "tool_call_id": call_id,
            "content": json.dumps(result, ensure_ascii=False),
        },
    ]


class Prefetcher:
    """Logic thuần Python: thêm kết quả tra cứu sau lượt người dùng cuối, mỗi lượt một lần."""

    def __init__(
        self,
        kb: KnowledgeBase,
        cfg: AgentConfig,
        on_result: Callable[[dict], None] | None = None,
        today=None,
    ):
        self.kb = kb
        self.cfg = cfg
        self.on_result = on_result
        self.today = today
        self.count = 0
        self._last_query: str | None = None

    def apply(self, messages: list[dict]) -> list[dict]:
        """Trả về các tin nhắn cần thêm vào cuối ``messages`` (rỗng nếu không cần)."""
        query = last_user_text(messages)
        if query is None:
            return []
        self.count += 1
        result = search_knowledge(self.kb, self.cfg, query)
        # Một lượt có thể đi qua hai lần (speculative rồi lượt thật): chỉ ghi log một lần.
        first_time = query != self._last_query
        self._last_query = query
        if self.on_result is not None and first_time:
            top = result["results"][0] if result["results"] else None
            self.on_result(
                {
                    "event": "tool_result",
                    "name": SEARCH_KNOWLEDGE,
                    "prefetch": True,
                    "query": query,
                    "found": result["found"],
                    "top": top["question"] if top else None,
                    "score": top["score"] if top else None,
                }
            )
        extra = prefetch_messages(f"prefetch_{self.count}", query, result)
        # Câu hỏi đổi thẻ có năm sinh / tuổi: tính luôn bằng check_card_renewal, vì khi đã có kết
        # quả tra cứu mốc tuổi LLM hay trả lời chung chung thay vì gọi tool (session 84725156).
        renewal_args = extract_renewal_args(query) if self.cfg.renewal_tool else None
        if renewal_args:
            renewal = check_card_renewal(**renewal_args, today=self.today)
            if self.on_result is not None and first_time:
                self.on_result(
                    {"event": "tool_result", "name": CHECK_CARD_RENEWAL, "prefetch": True,
                     "args": renewal_args, **renewal}
                )
            extra += prefetch_messages(
                f"prefetch_{self.count}_renewal", query, renewal, CHECK_CARD_RENEWAL, renewal_args
            )
        return extra


def make_prefetch_processor(prefetcher: Prefetcher):
    """FrameProcessor đặt giữa user aggregator và LLM."""
    from pipecat.frames.frames import LLMContextFrame
    from pipecat.processors.frame_processor import FrameDirection, FrameProcessor

    class KnowledgePrefetchProcessor(FrameProcessor):
        async def process_frame(self, frame, direction: FrameDirection):
            await super().process_frame(frame, direction)
            if isinstance(frame, LLMContextFrame) and direction == FrameDirection.DOWNSTREAM:
                extra = prefetcher.apply(list(frame.context.messages))
                if extra:
                    frame.context.add_messages(extra)
            await self.push_frame(frame, direction)

    return KnowledgePrefetchProcessor()
