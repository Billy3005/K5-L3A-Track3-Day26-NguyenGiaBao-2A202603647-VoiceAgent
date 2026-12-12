"""Bài nâng cao C (observer đo latency + lệnh voice-agent latency) và D (xử lý im lặng)."""

from __future__ import annotations

import json

import pytest
from pipecat.frames.frames import (
    BotStartedSpeakingFrame,
    UserStoppedSpeakingFrame,
    VADUserStartedSpeakingFrame,
    VADUserStoppedSpeakingFrame,
)
from pipecat.observers.base_observer import FramePushed
from pipecat.processors.frame_processor import FrameDirection

from voice_agent.cli import main
from voice_agent.config import ConfigError, load_config
from voice_agent.idle import IDLE_GOODBYE, IDLE_PROMPT, IdlePolicy
from voice_agent.latency import latency_records, percentile, summarize, turn_latency
from voice_agent.latency_observer import TurnLatencyObserver
from voice_agent.transcript import TranscriptLogger, read_transcript

# ----------------------------------------------------------------------- latency


def test_percentile_nearest_rank():
    values = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0]
    assert percentile(values, 50) == 5.0
    assert percentile(values, 90) == 9.0
    assert percentile([2.5], 90) == 2.5
    with pytest.raises(ValueError):
        percentile([], 90)


def test_summarize_stats():
    stats = summarize([1.0, 2.0, 3.0])
    assert stats.count == 3 and stats.mean == pytest.approx(2.0)
    assert (stats.min, stats.max, stats.p50) == (1.0, 3.0, 2.0)


def test_turn_latency_subtracts_vad_wait():
    # VAD xác nhận ở t=10.6 sau 0.6s im lặng -> người dùng ngừng nói lúc 10.0.
    assert turn_latency(user_stopped_at=10.6, bot_started_at=11.8, vad_stop_secs=0.6) == 1.8


def _push(frame):
    return FramePushed(
        source=None,
        destination=None,
        frame=frame,
        direction=FrameDirection.DOWNSTREAM,
        timestamp=0,
    )


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


async def test_observer_records_one_turn_and_skips_greeting():
    records: list[dict] = []
    clock = FakeClock()
    obs = TurnLatencyObserver(records.append, clock=clock)

    await obs.on_push_frame(_push(BotStartedSpeakingFrame()))  # lời chào: không có lượt user
    assert records == []

    await obs.on_push_frame(_push(VADUserStartedSpeakingFrame()))
    await obs.on_push_frame(_push(VADUserStoppedSpeakingFrame(stop_secs=0.6, timestamp=100.6)))
    clock.now = 100.9
    await obs.on_push_frame(_push(UserStoppedSpeakingFrame()))
    clock.now = 102.1
    await obs.on_push_frame(_push(BotStartedSpeakingFrame()))
    await obs.on_push_frame(_push(BotStartedSpeakingFrame()))  # lặp lại: không đếm 2 lần

    assert len(records) == 1
    r = records[0]
    assert r["event"] == "latency" and r["turn"] == 1
    assert r["latency_s"] == pytest.approx(2.1)  # 102.1 - 100.0
    assert r["turn_detect_s"] == pytest.approx(0.9) and r["response_s"] == pytest.approx(1.2)


async def test_observer_resets_when_user_resumes_after_pause():
    records: list[dict] = []
    clock = FakeClock()
    obs = TurnLatencyObserver(records.append, clock=clock)
    await obs.on_push_frame(_push(VADUserStoppedSpeakingFrame(stop_secs=0.2, timestamp=5.2)))
    await obs.on_push_frame(_push(VADUserStartedSpeakingFrame()))  # nói tiếp sau khi ngập ngừng
    await obs.on_push_frame(_push(VADUserStoppedSpeakingFrame(stop_secs=0.2, timestamp=8.2)))
    clock.now = 9.0
    await obs.on_push_frame(_push(BotStartedSpeakingFrame()))
    assert records[0]["latency_s"] == pytest.approx(1.0)  # tính từ lần ngừng cuối (8.0)


async def test_observer_ignores_upstream_frames():
    records: list[dict] = []
    obs = TurnLatencyObserver(records.append)
    up = FramePushed(
        source=None,
        destination=None,
        frame=VADUserStoppedSpeakingFrame(stop_secs=0.2, timestamp=1.0),
        direction=FrameDirection.UPSTREAM,
        timestamp=0,
    )
    await obs.on_push_frame(up)
    await obs.on_push_frame(_push(BotStartedSpeakingFrame()))
    assert records == []


def test_transcript_event_and_latency_cli(tmp_path, capsys):
    log = TranscriptLogger("s1", log_dir=tmp_path)
    log.write("user", "lệ phí đổi thẻ")
    for turn, value in enumerate([1.2, 1.8, 2.4], start=1):
        log.write_event({"event": "latency", "turn": turn, "latency_s": value})
    (tmp_path / "broken.jsonl").write_text("not json\n", encoding="utf-8")

    rows = read_transcript(log.path)
    assert rows[1]["role"] == "metrics" and rows[1]["session"] == "s1"
    assert len(latency_records([log.path, tmp_path / "broken.jsonl"])) == 3

    assert main(["latency", str(tmp_path / "*.jsonl")]) == 0
    out = capsys.readouterr().out
    assert "3 lượt" in out and "mean=1.80s" in out and "p90=2.40s" in out


def test_latency_cli_fails_without_records(tmp_path):
    path = tmp_path / "t.jsonl"
    path.write_text(json.dumps({"role": "user", "text": "x"}) + "\n", encoding="utf-8")
    assert main(["latency", str(path)]) == 1
    assert main(["latency", str(tmp_path / "missing.jsonl")]) == 1


# -------------------------------------------------------------------------- idle


def test_idle_policy_prompts_then_ends_call():
    policy = IdlePolicy("vi")
    first, second = policy.on_idle(), policy.on_idle()
    assert first.say == IDLE_PROMPT["vi"] and not first.end_call
    assert second.say == IDLE_GOODBYE["vi"] and second.end_call


def test_idle_policy_resets_on_user_activity():
    policy = IdlePolicy("vi")
    policy.on_idle()
    policy.on_user_activity()
    assert policy.on_idle().end_call is False


def test_idle_policy_unknown_language_falls_back_to_english():
    assert IdlePolicy("fr").on_idle().say == IDLE_PROMPT["en"]


def test_user_idle_secs_config(base_env):
    assert load_config(base_env).user_idle_secs == 0.0
    assert load_config({**base_env, "USER_IDLE_SECS": "8"}).user_idle_secs == 8.0
    with pytest.raises(ConfigError, match="USER_IDLE_SECS"):
        load_config({**base_env, "USER_IDLE_SECS": "500"}).validate()


async def test_knowledge_handler_reports_result(base_env):
    from voice_agent.knowledge import KnowledgeBase
    from voice_agent.tools import make_knowledge_handler

    cfg = load_config(base_env)
    kb = KnowledgeBase.from_file(cfg.knowledge_path)
    seen: list[dict] = []

    class Params:
        arguments = {"query": "câu hỏi"}

        @staticmethod
        async def result_callback(result):
            pass

    await make_knowledge_handler(kb, cfg, on_result=seen.append)(Params())
    assert seen[0]["event"] == "tool_result" and seen[0]["found"] is True
    assert seen[0]["top"] == "Câu hỏi?"
