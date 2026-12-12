"""Tạo file WAV cho từng câu hỏi bằng VieNeu-TTS (chạy local, tiếng Việt).

Các file này được phát vào micro giả của trình duyệt (xem run_session.mjs), thay cho việc
người thật đọc to từng câu. Không commit file WAV (.gitignore đã chặn *.wav).

    python tools/voice_harness/make_audio.py --out <thư mục> [--voice "Hải Đăng"]

Đọc tools/voice_harness/utterances.json: [{"id": "q01", "text": "..."}, ...]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--voice", default=None)
    ap.add_argument("--only", nargs="*")
    args = ap.parse_args()

    from vieneu import Vieneu

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    items = json.loads((HERE / "utterances.json").read_text(encoding="utf-8"))
    import numpy as np

    tts = Vieneu()
    kwargs = {"voice": args.voice} if args.voice else {}
    for item in items:
        if args.only and item["id"] not in args.only:
            continue
        # "parts" + "gap_ms": câu có quãng ngập ngừng ở giữa, để thử VAD có cắt lời không.
        parts = item.get("parts") or [item["text"]]
        gap = np.zeros(int(tts.sample_rate * item.get("gap_ms", 0) / 1000), dtype=np.float32)
        chunks = []
        for i, text in enumerate(parts):
            if i:
                chunks.append(gap)
            chunks.append(np.asarray(tts.infer(text, **kwargs), dtype=np.float32).reshape(-1))
        audio = np.concatenate(chunks)
        path = out / f"{item['id']}.wav"
        tts.save(audio, str(path))
        print(f"{item['id']}: {len(audio) / tts.sample_rate:.1f}s  {' … '.join(parts)}")


if __name__ == "__main__":
    main()
