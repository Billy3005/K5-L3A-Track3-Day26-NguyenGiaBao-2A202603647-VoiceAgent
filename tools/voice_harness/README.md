# Voice harness: hỏi bot bằng giọng nói, tự động và lặp lại được

Dùng để chạy cùng một bộ câu hỏi nói với nhiều cấu hình (tuning, eval) và để quay video demo.

1. `make_audio.py`: đọc `utterances.json` bằng VieNeu-TTS (chạy local, giọng "Hải Đăng") ra file
   WAV. Không commit WAV.
2. `run_session.mjs`: mở Pipecat Playground (`http://localhost:7860/client/`) bằng Playwright
   Chromium. Thay `getUserMedia` bằng micro giả (WebAudio) rồi bấm Connect. Sau đó chờ bot chào,
   phát lần lượt từng WAV theo `plans/*.json` và đo latency phía client (từ lúc WAV phát xong đến
   khi có âm thanh đầu tiên từ bot qua WebRTC). Có thể ngắt lời (`interrupt` + `after_ms`) và quay
   màn hình (`--record`). Kết quả ghi vào `session.json`.
3. `summarize.py`: ghép `logs/transcript-<id>.jsonl` với `session.json` thành bảng markdown
   (câu STT nghe được, tool, câu trả lời, latency server và client).

```bash
python tools/voice_harness/make_audio.py --out <wav_dir> --voice "Hải Đăng"   # cần: pip install vieneu
voice-agent run                                                              # terminal khác
node tools/voice_harness/run_session.mjs --plan tools/voice_harness/plans/full_eval.json \
     --audio <wav_dir> --out <run_dir>                                       # cần: playwright
python tools/voice_harness/summarize.py logs/transcript-<id>.jsonl --session <run_dir>/session.json
voice-agent latency logs/transcript-<id>.jsonl -v
```

| Plan | Nội dung |
| --- | --- |
| `tuning.json` | 8 câu dùng cho mọi cấu hình trong ARCHITECTURE §4 (có 2 câu ngập ngừng h01, h02) |
| `full_eval.json` | 26 câu của `eval/questions.json` + 2 câu cho tool đổi thẻ (r01, r02) |
| `renewal.json` | 4 câu tính năm đổi thẻ, so sánh `RENEWAL_TOOL=false/true` |
| `failure.json` | Câu mơ hồ "Cái đó bao nhiêu tiền vậy?" rồi một câu rõ ràng |
| `demo.json` | Kịch bản video demo: trả lời đúng, từ chối, ngắt lời, tool thứ hai |

Câu hỏi do VieNeu-TTS đọc, không phải người thật. Mọi thứ phía sau micro vẫn là pipeline thật:
VAD, STT, LLM, tool, TTS và WebRTC.
