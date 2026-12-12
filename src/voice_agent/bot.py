"""Voice agent hỏi đáp — pipeline Pipecat.

    Mic ─► transport.input ─► STT ─► user aggregator ─► LLM (+tool search_knowledge)
         ─► TTS ─► transport.output ─► Loa
                                   └─► assistant aggregator (lưu lịch sử hội thoại)

Chạy:  voice-agent run      (hoặc: python -m voice_agent.bot)
Mở:    http://localhost:7860/client
"""

from __future__ import annotations

import os
import uuid

from loguru import logger
from pipecat.adapters.llm.schemas.tools_schema import ToolsSchema
from pipecat.frames.frames import EndFrame, LLMRunFrame, TTSSpeakFrame
from pipecat.pipeline.pipeline import Pipeline
from pipecat.pipeline.worker import PipelineParams, PipelineWorker
from pipecat.processors.aggregators.llm_context import LLMContext
from pipecat.processors.aggregators.llm_response_universal import (
    LLMContextAggregatorPair,
    LLMUserAggregatorParams,
)
from pipecat.runner.types import RunnerArguments
from pipecat.runner.utils import create_transport
from pipecat.transports.base_transport import BaseTransport, TransportParams
from pipecat.turns.user_mute.always_user_mute_strategy import AlwaysUserMuteStrategy
from pipecat.workers.runner import WorkerRunner

from .config import AgentConfig, load_config
from .idle import IdlePolicy
from .knowledge import KnowledgeBase
from .latency_observer import TurnLatencyObserver
from .prefetch import Prefetcher, make_prefetch_processor
from .prompts import build_system_prompt
from .renewal import CHECK_CARD_RENEWAL, make_renewal_handler, renewal_tool_schema
from .services import build_llm, build_stt, build_tts, build_vad
from .tools import SEARCH_KNOWLEDGE, knowledge_tool_schema, make_knowledge_handler
from .transcript import TranscriptLogger


async def run_bot(transport: BaseTransport, runner_args: RunnerArguments, cfg: AgentConfig):
    session_id = uuid.uuid4().hex[:8]
    transcript = TranscriptLogger(session_id)
    kb = KnowledgeBase.from_file(cfg.knowledge_path)
    logger.info("Session {} | KB {} mục | {}", session_id, len(kb), cfg.summary())

    stt = build_stt(cfg)
    llm = build_llm(cfg, build_system_prompt(cfg))
    tts = build_tts(cfg)
    llm.register_function(
        SEARCH_KNOWLEDGE, make_knowledge_handler(kb, cfg, on_result=transcript.write_event)
    )
    tool_schemas = [knowledge_tool_schema()]
    if cfg.renewal_tool:
        llm.register_function(
            CHECK_CARD_RENEWAL, make_renewal_handler(on_result=transcript.write_event)
        )
        tool_schemas.append(renewal_tool_schema())

    @llm.event_handler("on_function_calls_started")
    async def on_function_calls_started(service, function_calls):
        for call in function_calls:
            transcript.write_event(
                {"event": "tool_call", "name": call.function_name, "args": call.arguments}
            )

    context = LLMContext(tools=ToolsSchema(standard_tools=tool_schemas))
    user_aggregator, assistant_aggregator = LLMContextAggregatorPair(
        context,
        user_params=LLMUserAggregatorParams(
            vad_analyzer=build_vad(cfg),
            # Không cho chen ngang: tắt mic phía agent trong lúc bot đang nói.
            user_mute_strategies=[] if cfg.allow_interruptions else [AlwaysUserMuteStrategy()],
            # Bài nâng cao D: 0 = tắt nhắc khi người dùng im lặng.
            user_idle_timeout=cfg.user_idle_secs,
            user_turn_stop_timeout=cfg.user_turn_stop_timeout,
        ),
    )

    # KB_PREFETCH=true: tra cứu tài liệu bắt buộc mỗi lượt, trước khi LLM chạy.
    prefetch = (
        [make_prefetch_processor(Prefetcher(kb, cfg, on_result=transcript.write_event))]
        if cfg.kb_prefetch
        else []
    )
    pipeline = Pipeline(
        [
            transport.input(),
            stt,
            user_aggregator,
            *prefetch,
            llm,
            tts,
            transport.output(),
            assistant_aggregator,
        ]
    )

    worker = PipelineWorker(
        pipeline,
        # enable_metrics: log TTFB/processing time của STT, LLM, TTS -> dùng cho bảng latency.
        params=PipelineParams(enable_metrics=True, enable_usage_metrics=True),
        # Bài nâng cao C: ghi latency từng lượt vào transcript JSONL.
        observers=[TurnLatencyObserver(transcript.write_event)],
    )
    runner = WorkerRunner(handle_sigint=runner_args.handle_sigint)
    await runner.add_workers(worker)

    idle = IdlePolicy(cfg.language)

    @user_aggregator.event_handler("on_user_turn_started")
    async def on_user_turn_started(aggregator, strategy):
        idle.on_user_activity()

    @user_aggregator.event_handler("on_user_turn_stopped")
    async def on_user_turn_stopped(aggregator, strategy, message):
        transcript.write("user", message.content)

    @user_aggregator.event_handler("on_user_turn_idle")
    async def on_user_turn_idle(aggregator):
        action = idle.on_idle()
        context.add_message({"role": "assistant", "content": action.say})
        transcript.write("assistant", action.say, idle_prompt=idle.count)
        frames = [TTSSpeakFrame(action.say)]
        if action.end_call:
            frames.append(EndFrame())
        await worker.queue_frames(frames)

    @assistant_aggregator.event_handler("on_assistant_turn_stopped")
    async def on_assistant_turn_stopped(aggregator, message):
        transcript.write("assistant", message.content, interrupted=message.interrupted)

    @worker.rtvi.event_handler("on_client_ready")
    async def on_client_ready(rtvi):
        if cfg.greeting:
            context.add_message({"role": "assistant", "content": cfg.greeting})
            transcript.write("assistant", cfg.greeting, greeting=True)
            await worker.queue_frames([TTSSpeakFrame(cfg.greeting)])
        else:
            context.add_message(
                {"role": "developer", "content": "Hãy chào và giới thiệu bản thân trong một câu."}
            )
            await worker.queue_frames([LLMRunFrame()])

    @transport.event_handler("on_client_connected")
    async def on_client_connected(transport, client):
        logger.info("Client connected")

    @transport.event_handler("on_client_disconnected")
    async def on_client_disconnected(transport, client):
        logger.info("Client disconnected — transcript: {}", transcript.path)
        await runner.cancel()

    await runner.run()


async def bot(runner_args: RunnerArguments):
    """Entry point mà Pipecat runner gọi cho mỗi phiên kết nối."""
    cfg = load_config()
    cfg.validate()
    transport_params = {
        "webrtc": lambda: TransportParams(audio_in_enabled=True, audio_out_enabled=True),
    }
    transport = await create_transport(runner_args, transport_params)
    await run_bot(transport, runner_args, cfg)


if __name__ == "__main__":
    # Pipecat runner nạp .env với override=True khi import, làm mất biến đặt trên dòng lệnh
    # (vd: KNOWLEDGE_PATH=... voice-agent run). Khôi phục để biến shell luôn được ưu tiên.
    shell_env = dict(os.environ)
    from pipecat.runner.run import main

    os.environ.update(shell_env)
    main()
