"""Thống kê latency từ transcript JSONL (bài nâng cao C).

Observer trong ``bot.py`` ghi mỗi lượt một dòng::

    {"role": "metrics", "event": "latency", "latency_s": 1.42, "turn": 3, ...}

``latency_s`` = thời điểm bot bắt đầu nói (``BotStartedSpeakingFrame``) trừ thời điểm người
dùng thực sự ngừng nói. Pipecat phát ``UserStoppedSpeakingFrame`` sau khi VAD chờ đủ
``VAD_STOP_SECS`` im lặng, nên điểm ngừng nói thật = lúc nhận frame − ``vad_stop_secs``.
Module này thuần Python để test offline; phần Pipecat nằm ở ``latency_observer.py``.
"""

from __future__ import annotations

import json
import math
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class LatencyStats:
    count: int
    mean: float
    p50: float
    p90: float
    min: float
    max: float


def percentile(values: list[float], q: float) -> float:
    """Percentile kiểu nearest-rank (q trong [0, 100]). Danh sách rỗng -> ValueError."""
    if not values:
        raise ValueError("cần ít nhất một giá trị")
    ordered = sorted(values)
    rank = max(1, math.ceil(q / 100 * len(ordered)))
    return ordered[rank - 1]


def summarize(values: list[float]) -> LatencyStats:
    if not values:
        raise ValueError("không có số đo latency")
    return LatencyStats(
        count=len(values),
        mean=sum(values) / len(values),
        p50=percentile(values, 50),
        p90=percentile(values, 90),
        min=min(values),
        max=max(values),
    )


def latency_records(paths: Iterable[Path]) -> list[dict]:
    """Mọi dòng latency trong các file transcript (bỏ qua dòng hỏng)."""
    rows: list[dict] = []
    for path in paths:
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            if row.get("event") == "latency" and isinstance(row.get("latency_s"), int | float):
                rows.append(row)
    return rows


def turn_latency(user_stopped_at: float, bot_started_at: float, vad_stop_secs: float) -> float:
    """Latency một lượt tính từ lúc người dùng thật sự ngừng nói."""
    return round(bot_started_at - (user_stopped_at - vad_stop_secs), 3)
