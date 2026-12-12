"""Tool (function calling) mà LLM được phép gọi.

Logic tool viết thuần Python (``search_knowledge``) để test offline; phần adapter
cho Pipecat (``knowledge_tool_schema`` + ``make_knowledge_handler``) chỉ là lớp mỏng.
"""

from __future__ import annotations

from typing import Any

from loguru import logger

from .config import AgentConfig
from .knowledge import KnowledgeBase

SEARCH_KNOWLEDGE = "search_knowledge"


def search_knowledge(kb: KnowledgeBase, cfg: AgentConfig, query: str) -> dict[str, Any]:
    """Kết quả trả cho LLM. Luôn có ``found``; khi found=false không có dữ liệu để bịa."""
    query = (query or "").strip()
    if not query:
        return {"found": False, "reason": "empty_query", "results": []}
    hits = kb.search(query, top_k=cfg.kb_top_k, min_score=cfg.kb_min_score)
    return {
        "found": bool(hits),
        "query": query,
        "results": [h.as_dict() for h in hits],
    }


def knowledge_tool_schema():
    from pipecat.adapters.llm.schemas.function_schema import FunctionSchema

    return FunctionSchema(
        name=SEARCH_KNOWLEDGE,
        description=(
            "Tìm câu trả lời trong tài liệu nội bộ. Gọi tool này cho mọi câu hỏi kiến thức "
            "trước khi trả lời."
        ),
        properties={
            "query": {
                "type": "string",
                "description": (
                    "Câu hỏi của người dùng, giữ nguyên từ ngữ họ đã nói (chỉ bỏ từ đệm như "
                    "ờ, à). Không tự thêm hay thay từ, ví dụ không đổi 'căn cước' thành "
                    "'căn cước công dân', không đổi 'ở chỗ nào' thành 'địa điểm'."
                ),
            }
        },
        required=["query"],
    )


def make_knowledge_handler(kb: KnowledgeBase, cfg: AgentConfig, on_result=None):
    """``on_result(dict)`` (tuỳ chọn) nhận bản tóm tắt kết quả, vd: để ghi vào transcript."""

    async def handler(params) -> None:
        query = str(params.arguments.get("query", ""))
        result = search_knowledge(kb, cfg, query)
        logger.info(
            "tool={} query={!r} found={} top_score={}",
            SEARCH_KNOWLEDGE,
            query,
            result["found"],
            result["results"][0]["score"] if result["results"] else None,
        )
        if on_result is not None:
            top = result["results"][0] if result["results"] else None
            on_result(
                {
                    "event": "tool_result",
                    "name": SEARCH_KNOWLEDGE,
                    "query": query,
                    "found": result["found"],
                    "top": top["question"] if top else None,
                    "score": top["score"] if top else None,
                }
            )
        await params.result_callback(result)

    return handler
