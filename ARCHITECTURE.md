# Voice Agent Architecture Record — Trợ lý Căn cước

Ghi quyết định kiểm chứng được: mọi số liệu dưới đây đo từ `logs/transcript-<session>.jsonl`
(lệnh `voice-agent latency`) và log terminal của bot. Mã session ghi kèm từng dòng để đối chiếu.
`logs/` không được commit (chỉ đưa trích đoạn vào [`docs/EVALUATION.md`](docs/EVALUATION.md)).

## 1. System overview

**Domain:** hỏi đáp thủ tục thẻ Căn cước (Luật Căn cước 26/2023/QH15, lệ phí theo Thông tư
73/2024/TT-BTC và Thông tư 64/2025/TT-BTC về giảm 50% lệ phí).
**Người dùng mục tiêu:** người dân hỏi nhanh bằng giọng nói trước khi đi làm thủ tục.
**Trong phạm vi:** ai phải làm thẻ, trẻ em, mốc tuổi đổi thẻ, lệ phí cấp đổi / cấp lại / chuyển
từ CCCD, CMND cũ, nơi làm, hồ sơ, thời gian, nhận qua bưu điện, sinh trắc học, VNeID, tích hợp
giấy tờ, giấy chứng nhận căn cước, và **tính năm phải đổi thẻ theo năm sinh** (tool thứ hai).
**Ngoài phạm vi:** thủ tục khác (hộ chiếu, kết hôn…), giá cả, thời tiết, tư vấn mua sắm → từ chối
lịch sự, gợi ý hỏi cơ quan Công an hoặc Cổng dịch vụ công.

```mermaid
flowchart LR
    U(["Người dùng"]) -->|giọng nói| T1["SmallWebRTC"]
    T1 --> VAD["Silero VAD<br/>stop 1.0s · conf 0.7"]
    VAD --> TURN["Smart Turn v3<br/>turn_stop_timeout 2.0s"]
    TURN --> STT["OpenAI STT<br/>gpt-4o-transcribe · vi<br/>+ STT_PROMPT từ vựng"]
    STT --> AGG["User aggregator<br/>(idle: USER_IDLE_SECS)"]
    AGG --> PRE["Prefetch processor<br/>KB_PREFETCH=true"]
    PRE <-->|search_knowledge| KB[("knowledge/faq.md<br/>20 mục")]
    PRE <-->|"check_card_renewal<br/>(câu có năm sinh / tuổi)"| RN
    PRE --> LLM["OpenAI LLM<br/>gpt-4o-mini · temp 0.3"]
    LLM <-->|search_knowledge| KB
    LLM <-->|check_card_renewal| RN["renewal.py<br/>mốc 14/25/40/60"]
    LLM --> TTS["OpenAI TTS<br/>gpt-realtime-2.1-mini · marin"]
    TTS --> T2["SmallWebRTC"] -->|giọng nói| U
    OBS["TurnLatencyObserver"] -.->|latency mỗi lượt| LOG[("logs/transcript-*.jsonl")]
    LLM -.->|lượt hội thoại, tool_call, tool_result| LOG
```

Luồng một lượt: Silero VAD báo ngừng nói sau 1.0 s im lặng, Smart Turn v3 xác nhận người dùng đã
nói xong (nếu nó cho là INCOMPLETE thì chờ tối đa `USER_TURN_STOP_TIMEOUT=2.0` s), STT trả văn
bản, **prefetch processor** (`src/voice_agent/prefetch.py`) tự gọi `search_knowledge` với đúng câu
người dùng nói và chèn cặp tool-call/tool-result vào context trước khi gọi LLM. Nếu câu hỏi về
đổi thẻ có năm sinh hoặc tuổi ("sinh năm 1999", "38 tuổi"), processor cũng tính luôn
`check_card_renewal` (`extract_renewal_args` trong `renewal.py`). LLM trả lời từ
kết quả đó (hoặc gọi lại tool / gọi `check_card_renewal`), TTS đọc câu trả lời.
`TurnLatencyObserver` (`src/voice_agent/latency_observer.py`) ghi latency mỗi lượt vào transcript.

## 2. Thành phần và cấu hình chốt

| Thành phần | Provider / model | Tham số chính | Lý do chọn |
| --- | --- | --- | --- |
| STT | OpenAI `gpt-4o-transcribe` | `AGENT_LANGUAGE=vi`, `STT_PROMPT` (danh sách từ vựng căn cước) | `gpt-4o-mini-transcribe` không nhanh hơn (TTFB vẫn 1.5–2.0 s, thí nghiệm #3). `STT_PROMPT` sửa lỗi nghe "căn cước"→"cơn cước", "mống mắt"→"mồ mắt / muống mắt" (#6a, #6 → #7) |
| LLM | OpenAI `gpt-4o-mini` | `temperature=0.3`, `max_tokens=300` | Phần response nhanh hơn ~0.6 s so với `gpt-4.1-mini` (#2 → #4). Ở bộ 28 câu không prefetch, `gpt-4.1-mini` sai nhiều hơn (17/22 so với 19/22). `gpt-4.1-nano` trả 404 (model đã ngừng), không dùng được |
| Retrieval | `search_knowledge`, `KB_PREFETCH=true` | `KB_TOP_K=3`, `KB_MIN_SCORE=0.2` | Không prefetch thì LLM bỏ qua tool ~50% số lượt và bịa (đổi thẻ "mười tám tuổi"). Prefetch: 28/28 lượt có tra cứu, 0 câu bịa, response nhanh hơn ~0.7 s |
| Tool thứ hai | `check_card_renewal` (`renewal.py`), `RENEWAL_TOOL=true` | `birth_year` / `age`, `issue_year` | LLM tự tính thì chỉ đúng 1/4 câu đổi thẻ (`aa494631`), có tool + prefetch thì đúng 4/4 ở hai lần chạy (`75bf8097`, `8b405c2e`). Chỉ biết năm sinh và năm cấp: ca ranh giới trả cả hai trường hợp trước/sau sinh nhật. Tool Python tính mốc 14/25/40/60, gia hạn 2 năm, từ 58 tuổi không thời hạn |
| TTS | OpenAI `gpt-realtime-2.1-mini` | `voice=marin`, `speed=1.0`, `TTS_INSTRUCTIONS` tiếng Việt | Giọng Việt rõ, TTFB thường 0.1–0.9 s. Giữ mặc định |
| VAD / turn-taking | Silero + Smart Turn v3 | `VAD_STOP_SECS=1.0`, `VAD_CONFIDENCE=0.7`, `USER_TURN_STOP_TIMEOUT=2.0`, `ALLOW_INTERRUPTIONS=true` | 0.2 s (baseline) cắt câu ngập ngừng 2/8. 1.0 s không cắt lời ở #2. Timeout 2.0 s chặn được lượt chờ 5 s khi Smart Turn báo INCOMPLETE (p90 10.1 s → 6.1 s) |
| Im lặng | `on_user_turn_idle` + `IdlePolicy` (`idle.py`) | `USER_IDLE_SECS` (0 = tắt) | Lần 1 hỏi "Bạn còn câu hỏi nào…", lần 2 chào rồi `EndFrame` |
| Knowledge base | `knowledge/faq.md`: 20 mục, tóm tắt từ Luật Căn cước, TT 73/2024, TT 64/2025 | `KB_TOP_K=3`, `KB_MIN_SCORE=0.2` | Tiêu đề mục viết lại theo cách người dân nói ("ở đâu, chỗ nào", "mất mấy ngày"), giúp retrieval offline tăng từ 81% lên 96% |

## 3. Grounding và an toàn

```mermaid
flowchart TD
    Q["Câu STT"] --> P["Prefetch: search_knowledge(câu nguyên văn)"]
    P --> C{"Chào hỏi / cảm ơn?"}
    C -->|có| R1["Trả lời tự nhiên, bỏ qua kết quả tra cứu"]
    C -->|không| Y{"Có năm sinh / tuổi<br/>và hỏi đổi thẻ?"}
    Y -->|có| RN["check_card_renewal → đọc next_year / indefinite"]
    Y -->|không| F{"found?"}
    F -->|true| R2["Trả lời ≤ 3 câu, chỉ từ results"]
    F -->|false| M{"Câu mơ hồ?<br/>('cái đó', 'việc này')"}
    M -->|có| R4["Hỏi lại một câu ngắn"]
    M -->|không| R3["'Xin lỗi, mình chưa có thông tin này<br/>trong tài liệu' + gợi ý"]
```

- **Prompt** (`src/voice_agent/prompts.py`): bắt buộc tra cứu trước mọi câu hỏi kiến thức và chỉ
  dùng kết quả tool. Truyền câu hỏi *nguyên văn* vào tool, vì LLM từng đổi "ở chỗ nào" thành
  "địa điểm… căn cước công dân" làm retrieval trả sai mục (session `fdc0d7d5`). Prompt còn quy
  định: found=false thì từ chối bằng câu cố định, câu mơ hồ thì hỏi lại, không tự nhẩm tuổi hay
  năm, đọc số bằng chữ, không markdown hay emoji, tối đa 3 câu.
- **Prefetch** (`prefetch.py`): không trông vào việc LLM tự gọi tool. Mỗi lượt có kết quả
  tra cứu thật trong context. Kết quả ghi `tool_result` (`prefetch: true`) vào transcript để
  kiểm chứng.
- **Ngưỡng** `KB_MIN_SCORE=0.2`: câu ngoài phạm vi thường có found=false. Ngoại lệ "đăng ký kết hôn
  ở đâu" khớp nhầm mục tích hợp giấy tờ (score 0.24), nhưng LLM vẫn từ chối vì kết quả không trả
  lời câu hỏi (xem EVALUATION §4).
- **Persona** giới hạn phạm vi ở thủ tục căn cước. Thủ tục khác thì gợi ý cơ quan Công an hoặc
  Cổng dịch vụ công.
- **Log**: chỉ ghi văn bản từng lượt, tên tool, query, mục khớp, score, latency. Không ghi
  audio, không ghi API key (`config.summary()` chỉ in 4 ký tự đầu và cuối của key). `.env` nằm
  trong `.gitignore`.

## 4. Thí nghiệm tuning

**Cách đo.** Mỗi cấu hình chạy cùng 8 câu nói (`tools/voice_harness/plans/tuning.json`). Câu hỏi
được đọc bằng VieNeu-TTS (giọng "Hải Đăng") và phát vào micro giả của Chromium qua Playwright
(`tools/voice_harness/run_session.mjs`), nên các cấu hình nhận cùng một đoạn âm thanh. Trong 8 câu
có 2 câu ngập ngừng: h01 nghỉ 0.9 s, h02 nghỉ 1.3 s giữa hai vế.
**Latency (server)** = thời điểm `BotStartedSpeakingFrame` trừ thời điểm thật sự ngừng nói,
tức `VADUserStoppedSpeakingFrame` trừ `stop_secs`. Số này do `TurnLatencyObserver` ghi và
`voice-agent latency` tính. **Client** = từ lúc file WAV phát xong đến khi trình duyệt nhận
được âm thanh đầu tiên của bot. "Bị cắt lời" = câu ngập ngừng bị tách thành 2 lượt.

| # | Thay đổi so với baseline | Latency TB (s) | p50 / p90 (s) | Client TB (s) | Số lần bị cắt lời | Đúng / tổng | Nhận xét |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| 0 | Baseline (`.env.example`: `gpt-4.1-mini`, VAD 0.2, timeout 5.0) · `876b3319` | 4.65 | 4.03 / 10.55 | 5.65 | 2 | 8/8 | Cả h01 và h02 bị tách. Có 1 lượt Smart Turn báo INCOMPLETE nên chờ đủ 5 s, lên 10.55 s |
| 1 | `VAD_STOP_SECS=0.6` · `b12dbc9b` | 4.99 | 4.61 / 9.50 | 5.56 | 1 | 8/8 | h01 (nghỉ 0.9 s) vẫn bị tách, lần này h02 không bị tách. VAD 0.6 s chưa ổn định |
| 2 | `VAD_STOP_SECS=1.0` · `dc43a7aa` | 5.68 | 5.02 / 10.90 | 5.83 | 0 | 8/8 | Không còn cắt lời. Phần turn-detect tăng 1.61 → 2.74 s |
| 3 | #2 + `STT_MODEL=gpt-4o-mini-transcribe` · `02b58727` | 5.44 | 4.53 / 10.47 | 5.61 | 1 | 8/8 | STT TTFB không giảm (1.5–2.0 s), lại cắt h02. Bỏ |
| 4 | #2 + `LLM_MODEL=gpt-4o-mini` · `ce0ba3c0` | 4.89 | 4.25 / 10.10 | 5.04 | 1 | 8/8 | Phần response giảm 2.93 → 2.43 s |
| 5 | #4 + `USER_TURN_STOP_TIMEOUT=2.0` · `a5b4f362` | 5.04 | 5.20 / 6.14 | 5.21 | 1 | 8/8 | Lượt chậm nhất giảm 10.1 → 6.1 s. p50 nhích lên do lần này STT TTFB 2.4–2.7 s (mạng) |
| 6a | #5 + `KB_PREFETCH=true` · `a8975e9d` | 4.04 | 3.37 / 5.85 | 4.20 | 1 | 7/8 | Response giảm còn 1.74 s (LLM không phải tự gọi tool). e17: STT nghe "cơn cước… mồ mắt" → found=false → từ chối nhầm |
| 6 | #6a + quy tắc prompt "tra lại khi từ bị nghe nhầm" · `d6eed7fc` | 3.93 | 3.54 / 6.25 | 4.11 | 1 | 7/8 | LLM không tra lại, e17 ("muống mắt") vẫn bị từ chối |
| 7 | #6 + `STT_PROMPT` (từ vựng căn cước) · `4240f4ce` | 4.64 | 4.30 / 6.73 | 4.82 | 1 | 8/8 | STT nghe đúng mọi thuật ngữ, 8/8. STT TTFB lần này 1.7–2.9 s nên chậm hơn #6 |

Phần tách latency (trung bình mỗi lượt, `turn_detect_s` và `response_s` trong transcript):

| # | turn-detect (s) | response (s) | Ghi chú |
| --- | ---: | ---: | --- |
| 0 | 1.61 | 3.04 | VAD 0.2 s |
| 2 | 2.74 | 2.93 | VAD 1.0 s |
| 4 | 2.46 | 2.43 | `gpt-4o-mini` |
| 6a | 2.30 | 1.74 | prefetch |
| 7 | 2.82 | 1.82 | + `STT_PROMPT` |

**Kiểm chứng trên bộ 28 câu** (`plans/full_eval.json`: 26 câu eval + 2 câu renewal, VAD 1.0, timeout 2.0):

| Run | Cấu hình | Latency TB / p50 / p90 (s) | Client TB (s) | Đúng trong phạm vi | Từ chối đúng | Bịa | Số lần LLM tự gọi tool |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| F1 `82f3cf67` | `gpt-4o-mini`, không prefetch | 4.54 / 4.49 / 5.52 | 4.71 | 19/22 | 6/6 | 2 | 13 |
| F2 `0bc12075` | `gpt-4.1-mini`, không prefetch | 4.89 / 5.02 / 6.33 | 5.06 | 17/22 | 6/6 | 3 | 14 |
| F3 `84a64dbb` | F1 + prefetch | 4.05 / 3.74 / 5.38 | 4.22 | 21/22 | 6/6 | 0 | 2 (+28 prefetch) |
| F4 `e64d20b8` | F3 + `STT_PROMPT` | 4.59 / 4.34 / 6.20 | 4.77 | 21/22 | 6/6 | 0 | 2 (+28 prefetch) |
| F5 `29ef13d0` | F4 + quy tắc hỏi lại câu mơ hồ | 4.88 / 4.51 / 6.38 | 5.08 | 21/22 | 6/6 | 0 | 2 (+28 prefetch) |
| F6 `77991d7e` | F5 + "luôn gọi `check_card_renewal` kể cả khi đã có kết quả tra cứu" | 4.31 / 4.31 / 5.51 | 4.47 | 21/22 | 6/6 | 0 | 2 (+28 prefetch) |
| **F7 `a8fb6e3c`** | **F6 + prefetch `check_card_renewal`, `answer_hint` ranh giới sinh nhật (cấu hình chốt, code commit cuối)** | **4.57 / 4.25 / 6.20** | **4.74** | **21/22** | **6/6** | **0** | 0 (+28 search, +2 renewal prefetch) |

```mermaid
xychart-beta
    title "Latency server trung bình theo cấu hình, bộ 8 câu (s)"
    x-axis ["#0", "#1", "#2", "#3", "#4", "#5", "#6a", "#6", "#7"]
    y-axis "giây" 0 --> 7
    bar [4.65, 4.99, 5.68, 5.44, 4.89, 5.04, 4.04, 3.93, 4.64]
```

Ở F1–F6, r02 được chấm đúng dù chỉ nêu trường hợp thẻ cấp sau sinh nhật. Chấm theo chuẩn của F7
(nêu cả hai trường hợp) thì F1 18/22, F2 16/22, F3–F6 20/22 (xem EVALUATION §3).

**Kết luận và cấu hình chốt (#7 / F7).** Cấu hình chốt gồm `VAD_STOP_SECS=1.0`,
`USER_TURN_STOP_TIMEOUT=2.0`, `gpt-4o-mini`, `KB_PREFETCH=true` và `STT_PROMPT`. Lý do:

1. **Không cắt lời quan trọng hơn vài trăm ms.** VAD 0.2 s nhanh nhất ở phần turn-detect nhưng tách
   cả hai câu ngập ngừng. Câu bị tách thì nửa đầu ("Ờ, đi làm căn cước.") nhận một câu trả lời
   vô nghĩa. VAD 1.0 s cộng thêm ~1.1 s turn-detect nhưng ở #2 không cắt lần nào. Ở các lần sau
   h02 vẫn có lúc bị tách, vì Smart Turn đôi khi báo COMPLETE ngay sau vế đầu. Đây là trade-off
   còn lại.
2. **Timeout 2.0 s cắt đuôi phân phối.** Khi Smart Turn báo INCOMPLETE với câu đã xong, baseline
   chờ đủ 5 s nên latency lên 10–11 s. Với 2.0 s, lượt chậm nhất của bộ 8 câu giảm từ 10.1 xuống 6.1 s
   (#4 → #5). Với n=8, p90 nearest-rank chính là lượt chậm nhất. Bộ 28 câu chỉ chạy với 2.0 s
   (không có đối chứng 5.0 s): p90 5.4–6.4 s, không lượt nào quá 7.2 s, dù mỗi lần chạy có 5–6 lượt
   Smart Turn báo INCOMPLETE.
3. **Prefetch là thay đổi lớn nhất về cả tốc độ lẫn độ đúng.** Phần response giảm ~0.7 s vì LLM
   không phải tự gọi tool rồi chờ thêm một vòng. Quan trọng hơn, bỏ được lỗi LLM không gọi
   tool rồi bịa: F1 có 2 câu bịa, F3 đến F7 không có câu nào.
4. **`STT_PROMPT` đổi tốc độ lấy độ đúng.** Prefetch dùng nguyên văn câu STT, nên lỗi nghe sai
   thuật ngữ thành false refusal (#6a, #6). Gợi ý từ vựng sửa được lỗi này (#7: 8/8). Trên bộ 28
   câu, latency trung bình của F4 (4.59 s) và F5 (4.88 s) cao hơn F3 (4.05 s), chủ yếu ở phần
   turn-detect. Các lần chạy sau với cùng cấu hình đó (F6, F7) chỉ 4.31 s và 4.57 s. STT TTFB dao động 1.7–3.0 s
   giữa các lần chạy trên cùng mạng, nên phần chênh này chủ yếu là nhiễu mạng, không phải do
   prompt. Độ đúng thì ổn định ở 21/22 và 0 câu bịa.

**Giới hạn của phép đo:** mỗi cấu hình chỉ chạy 1 lần với 8 câu, và STT/LLM gọi API qua Internet
nên dao động giữa các lần chạy khoảng ±0.5 s. Chênh lệch dưới ~0.5 s (#1 so với #0, #7 so với #6)
không đủ để kết luận. Chênh lệch ở p90 (timeout) và ở phần response (prefetch) lớn hơn nhiều và lặp
lại trên bộ 28 câu: F1–F7 có p90 5.4–6.4 s, response 1.6–1.9 s với prefetch và 2.2–2.7 s khi không prefetch.

## 5. Failure policy

| Tình huống | Hành vi mong muốn | Đã kiểm tra? |
| --- | --- | --- |
| Câu hỏi ngoài tài liệu | Từ chối bằng câu cố định "Xin lỗi, mình chưa có thông tin này trong tài liệu" + gợi ý nơi hỏi | ✅ 6/6 câu null trong F7 (`a8fb6e3c`), kể cả "đăng ký kết hôn" bị retrieval khớp nhầm. Có trong video demo |
| STT nghe sai / câu mơ hồ | Câu mơ hồ: hỏi lại một câu ngắn. Sai thuật ngữ: giảm bằng `STT_PROMPT` | ✅ "Cái đó bao nhiêu tiền vậy?" → bot hỏi "Bạn muốn hỏi về lệ phí làm thẻ, đổi thẻ hay cấp lại thẻ?" (`09158c0c`; trước khi sửa prompt bot từ chối, `21d234d0`). ⚠️ STT nghe "năm tuổi" thành "15 tuổi" (e03) thì bot trả lời theo câu nghe được, không phát hiện được |
| Người dùng ngắt lời | `ALLOW_INTERRUPTIONS=true`: bot dừng nói khi người dùng nói chen, nghe câu mới và trả lời câu mới | ✅ Video demo (`14869e2f`): người dùng chen "Thôi, dừng lại…" lúc bot đang trả lời. Bot dừng trước khi người dùng nói xong, lượt bị ngắt ghi `interrupted: true`, sau đó trả lời câu mới. Harness dùng micro giả nên không có tiếng vọng. Nếu dùng loa ngoài nên đeo tai nghe |
| Provider lỗi 401/429/timeout | Kiểm tra key trước khi chạy bằng `voice-agent check --online` | ✅ Key sai → "✗ openai: key bị từ chối (HTTP 401)". ⚠️ `check --online` chỉ kiểm tra key, không kiểm tra model: `gpt-4.1-nano` trả 404 lúc chạy, LLM TTFB 13–18 s và bot không trả lời được (run bị loại). 429/timeout chưa gây lỗi trong các lần đo, dựa vào retry mặc định của OpenAI SDK |
| Người dùng im lặng lâu | `USER_IDLE_SECS=N`: sau N s hỏi "Bạn còn câu hỏi nào về thẻ căn cước không?", lần hai chào và kết thúc cuộc gọi | ✅ `USER_IDLE_SECS=6` (`e544e0ee`): bot nói xong lúc 27.11 s, hỏi lại lúc 33.11 s, chào lúc 42.58 s rồi `EndFrame`. Cấu hình chốt để 0 (tắt) cho buổi demo và eval |

## 6. Reproducibility

- Windows 11 Home (10.0.26300), Python 3.12.0, `pipecat-ai` 1.18.0, Node 22.17.1 + Playwright
  Chromium cho harness. Bot chạy local (`localhost:7860`), STT/LLM/TTS gọi OpenAI qua mạng
  Wi-Fi gia đình. Không có GPU cho pipeline (VieNeu-TTS chỉ dùng để tạo câu hỏi trước).
- Cài đặt và kiểm tra: `pip install -e ".[dev]"`, `ruff check . && pytest -q`,
  `voice-agent check --online`, `voice-agent eval`.
- Cấu hình chốt: `.env.example`, sửa các biến sau (key đặt trong `.env`, không commit):

```text
AGENT_NAME=Trợ lý Căn cước
AGENT_GREETING=Xin chào, mình là trợ lý căn cước. Bạn cần hỏi gì về làm thẻ, đổi thẻ hay lệ phí căn cước?
AGENT_PERSONA=Bạn là trợ lý thủ tục hành chính thân thiện, xưng mình, gọi người dùng là bạn, nói ngắn gọn và lịch sự. Bạn chỉ hỗ trợ thủ tục thẻ căn cước; câu hỏi về thủ tục khác như hộ chiếu hay đăng ký kết hôn thì nói chưa có thông tin và gợi ý hỏi cơ quan Công an hoặc Cổng dịch vụ công.
KB_PREFETCH=true
LLM_MODEL=gpt-4o-mini
STT_PROMPT=Hỏi đáp thủ tục thẻ căn cước: căn cước, căn cước công dân, CCCD, chứng minh nhân dân, VNeID, cấp đổi, cấp lại, lệ phí, mống mắt, vân tay, Công an, Cổng dịch vụ công.
VAD_STOP_SECS=1.0
USER_TURN_STOP_TIMEOUT=2.0
USER_IDLE_SECS=0
```

- Chạy: `voice-agent run`, mở `http://localhost:7860/client/`.
- Đo lại: tạo WAV bằng `python tools/voice_harness/make_audio.py --out <dir> --voice "Hải Đăng"`
  (cần `pip install vieneu`), rồi
  `node tools/voice_harness/run_session.mjs --plan tools/voice_harness/plans/full_eval.json --audio <dir> --out <dir>`
  khi bot đang chạy. Tính latency bằng `voice-agent latency logs/transcript-*.jsonl -v`.
  Lập bảng bằng `python tools/voice_harness/summarize.py logs/transcript-<id>.jsonl --session <dir>/session.json`.
