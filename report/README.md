# Báo cáo nộp bài

## Người nộp

- Họ tên và MSSV (hoặc tên nhóm): Nguyễn Gia Bảo — 2A202603647 (làm cá nhân)
- Lớp (L3A / L3B): L3A
- Domain đã chọn: Hỏi đáp thủ tục thẻ Căn cước (Luật Căn cước 26/2023/QH15, lệ phí theo Thông tư
  73/2024/TT-BTC và 64/2025/TT-BTC). Người dùng mục tiêu: người dân cần hỏi nhanh bằng giọng nói
  về làm thẻ, đổi thẻ, cấp lại và lệ phí.

## Video demo

Dài 1–2 phút, có đủ: một câu trả lời đúng, một câu ngoài phạm vi bị từ chối, một lần ngắt lời bot.
Đặt quyền *Bất kỳ ai có đường liên kết đều xem được*.

Link video: https://drive.google.com/file/d/1ZFbcIoQtqO3SSyY0uNQgELNOLKeXq-Jh/view?usp=sharing

## Khai báo sử dụng AI

| Công cụ | Dùng cho phần nào |
| --- | --- |
| Claude Code (Claude Opus) | Đọc đề, viết code bài nâng cao B/C/D và test, tóm tắt văn bản luật thành `knowledge/faq.md`, viết bộ câu hỏi eval, viết harness Playwright, soạn nháp `ARCHITECTURE.md` / `EVALUATION.md` từ số liệu đo thật |
| VieNeu-TTS (giọng "Hải Đăng", chạy local) | Đọc các câu hỏi tiếng Việt thành file WAV, phát vào micro giả của trình duyệt thay cho giọng người thật khi đánh giá và quay demo |
| Playwright (Chromium) | Tự động bấm Connect, phát câu hỏi, đo latency phía client, quay màn hình demo |
| OpenAI (`gpt-4o-transcribe`, `gpt-4o-mini`, `gpt-realtime-2.1-mini`) | STT / LLM / TTS của chính voice agent (thành phần của bài, không phải công cụ viết bài) |
| Codex CLI | Giám khảo độc lập: review và chấm thử bài theo `RUBRIC.md` trước khi nộp |

Số liệu latency, transcript và kết quả đánh giá đều lấy từ lần chạy thật (`logs/transcript-*.jsonl`,
lệnh `voice-agent latency`, file `session.json` của harness), không do AI tạo ra.
