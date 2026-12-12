"""KB_PREFETCH: tra cứu bắt buộc mỗi lượt, chèn cặp tool call + tool result vào context."""

from __future__ import annotations

import json

from pipecat.frames.frames import LLMContextFrame
from pipecat.processors.aggregators.llm_context import LLMContext
from pipecat.processors.frame_processor import FrameDirection

from voice_agent.config import load_config
from voice_agent.knowledge import KnowledgeBase, parse_markdown
from voice_agent.prefetch import (
    Prefetcher,
    last_user_text,
    make_prefetch_processor,
    prefetch_messages,
)

KB = KnowledgeBase(
    parse_markdown(
        "## Lệ phí cấp lại thẻ căn cước bị mất là bao nhiêu?\nBảy mươi nghìn đồng.\n\n"
        "## Làm căn cước ở đâu?\nCông an cấp xã.\n"
    )
)


def test_last_user_text_only_for_unanswered_user_turn():
    assert last_user_text([{"role": "user", "content": " lệ phí "}]) == "lệ phí"
    assert last_user_text([{"role": "user", "content": [{"type": "text", "text": "hi"}]}]) == "hi"
    answered = [{"role": "user", "content": "x"}, {"role": "assistant", "content": "y"}]
    assert last_user_text(answered) is None
    assert last_user_text([]) is None


def test_prefetch_messages_are_a_valid_tool_call_pair():
    call, result = prefetch_messages("p1", "lệ phí", {"found": True, "results": []})
    assert call["tool_calls"][0]["function"]["name"] == "search_knowledge"
    assert json.loads(call["tool_calls"][0]["function"]["arguments"]) == {"query": "lệ phí"}
    assert result["role"] == "tool" and result["tool_call_id"] == "p1"


def test_prefetcher_adds_result_once_per_turn_and_logs_once(base_env):
    logged: list[dict] = []
    pre = Prefetcher(KB, load_config(base_env), on_result=logged.append)
    msgs = [{"role": "user", "content": "mất thẻ căn cước làm lại tốn bao nhiêu"}]
    extra = pre.apply(msgs)
    payload = json.loads(extra[1]["content"])
    assert payload["found"] and payload["results"][0]["question"].startswith("Lệ phí cấp lại")
    assert pre.apply(msgs + extra) == []  # đã có kết quả: không thêm lần nữa
    pre.apply(list(msgs))  # cùng câu đi qua lần hai (speculative rồi lượt thật)
    assert len(logged) == 1 and logged[0]["prefetch"] is True


def test_prefetcher_out_of_scope_gives_found_false(base_env):
    pre = Prefetcher(KB, load_config(base_env))
    extra = pre.apply([{"role": "user", "content": "giá vàng hôm nay"}])
    assert json.loads(extra[1]["content"])["found"] is False


async def test_processor_appends_to_context_frame(base_env):
    proc = make_prefetch_processor(Prefetcher(KB, load_config(base_env)))
    pushed = []

    async def fake_push(frame, direction=FrameDirection.DOWNSTREAM):
        pushed.append(frame)

    proc.push_frame = fake_push
    context = LLMContext(messages=[{"role": "user", "content": "làm căn cước ở đâu"}])
    await proc.process_frame(LLMContextFrame(context=context), FrameDirection.DOWNSTREAM)
    roles = [m["role"] for m in context.messages]
    assert roles == ["user", "assistant", "tool"] and pushed


def test_kb_prefetch_flag(base_env):
    assert load_config(base_env).kb_prefetch is False
    assert load_config({**base_env, "KB_PREFETCH": "true"}).kb_prefetch is True


def test_renewal_question_with_numbers_is_prefetched_too():
    import datetime as dt

    from voice_agent.renewal import extract_renewal_args

    assert extract_renewal_args("Năm nay mình 38 tuổi, bao giờ thì phải đi đổi thẻ căn cước?") == {
        "age": 38
    }
    r02 = "Tôi sinh năm 1966, năm 2024 vừa làm thẻ. Thẻ này dùng đến bao giờ?"
    assert extract_renewal_args(r02) == {"birth_year": 1966, "issue_year": 2024}
    assert extract_renewal_args("Con tôi 15 tuổi có làm căn cước cho bé được không?") is None
    assert extract_renewal_args("Mấy tuổi thì phải đổi thẻ căn cước?") is None

    events: list[dict] = []
    cfg = load_config({"OPENAI_API_KEY": "sk-test-123456", "KB_PREFETCH": "true"})
    pre = Prefetcher(KB, cfg, on_result=events.append, today=dt.date(2026, 12, 12))
    extra = pre.apply([{"role": "user", "content": "Mình 38 tuổi, khi nào phải đổi thẻ?"}])
    names = [m["tool_calls"][0]["function"]["name"] for m in extra if m["role"] == "assistant"]
    assert names == ["search_knowledge", "check_card_renewal"]
    assert json.loads(extra[-1]["content"])["next_year"] == 2028
    assert [e["name"] for e in events] == ["search_knowledge", "check_card_renewal"]

    off = load_config({"OPENAI_API_KEY": "sk-test-123456", "RENEWAL_TOOL": "false"})
    turn = [{"role": "user", "content": "Mình 38 tuổi, khi nào đổi thẻ?"}]
    extra = Prefetcher(KB, off).apply(turn)
    assert len(extra) == 2
