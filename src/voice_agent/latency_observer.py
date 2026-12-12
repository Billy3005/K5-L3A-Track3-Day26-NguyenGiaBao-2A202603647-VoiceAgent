"""Observer Pipecat đo latency mỗi lượt và ghi vào transcript JSONL (bài nâng cao C).

Mốc thời gian (wall clock, giây):

- ``VADUserStoppedSpeakingFrame``: VAD xác nhận im lặng; người dùng thật sự ngừng nói từ
  ``timestamp - stop_secs`` trước đó.
- ``UserStoppedSpeakingFrame``: bộ phát hiện lượt (smart-turn) chốt người dùng đã nói xong.
- ``BotStartedSpeakingFrame``: âm thanh đầu tiên của bot ra transport.

``latency_s`` = bot bắt đầu nói − người dùng thật sự ngừng nói. Đây đúng định nghĩa latency
trong ARCHITECTURE.md mục 4 (chưa gồm jitter buffer phía trình duyệt).
"""

from __future__ import annotations

import time
from collections.abc import Awaitable, Callable

from pipecat.frames.frames import (
    BotStartedSpeakingFrame,
    UserStoppedSpeakingFrame,
    VADUserStartedSpeakingFrame,
    VADUserStoppedSpeakingFrame,
)
from pipecat.observers.base_observer import BaseObserver, FramePushed
from pipecat.processors.frame_processor import FrameDirection

from .latency import turn_latency

Callback = Callable[[dict], Awaitable[None] | None]


class TurnLatencyObserver(BaseObserver):
    """Ghi một bản ghi ``{"event": "latency", ...}`` cho mỗi lượt người dùng → bot."""

    def __init__(self, on_turn: Callback, clock: Callable[[], float] = time.time):
        super().__init__(observe_every_push=False)
        self._on_turn = on_turn
        self._clock = clock
        self._silence_at: float | None = None  # người dùng thật sự ngừng nói
        self._vad_stop_at: float | None = None
        self._stop_secs = 0.0
        self._turn_end_at: float | None = None  # smart-turn chốt lượt
        self._turn = 0
        self.latencies: list[float] = []

    async def on_push_frame(self, data: FramePushed):
        if data.direction != FrameDirection.DOWNSTREAM:
            return
        frame = data.frame
        if isinstance(frame, VADUserStartedSpeakingFrame):
            # Người dùng nói tiếp sau một quãng ngập ngừng: lượt chưa kết thúc.
            self._silence_at = self._vad_stop_at = self._turn_end_at = None
        elif isinstance(frame, VADUserStoppedSpeakingFrame):
            self._stop_secs = frame.stop_secs
            self._vad_stop_at = frame.timestamp
            self._silence_at = frame.timestamp - frame.stop_secs
        elif isinstance(frame, UserStoppedSpeakingFrame):
            if self._silence_at is not None:
                self._turn_end_at = self._clock()
        elif isinstance(frame, BotStartedSpeakingFrame) and self._silence_at is not None:
            bot_at = self._clock()
            self._turn += 1
            latency = turn_latency(self._vad_stop_at, bot_at, self._stop_secs)
            self.latencies.append(latency)
            record = {
                "event": "latency",
                "turn": self._turn,
                "latency_s": latency,
                "vad_stop_secs": self._stop_secs,
                # Từ lúc im lặng đến lúc chốt lượt (VAD stop_secs + smart-turn).
                "turn_detect_s": round(self._turn_end_at - self._silence_at, 3)
                if self._turn_end_at
                else None,
                # Từ lúc chốt lượt đến âm thanh đầu: STT + LLM (+tool) + TTS.
                "response_s": round(bot_at - self._turn_end_at, 3) if self._turn_end_at else None,
            }
            self._silence_at = self._vad_stop_at = self._turn_end_at = None
            result = self._on_turn(record)
            if result is not None:
                await result
