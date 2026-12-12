# Đánh giá end-to-end — Trợ lý Căn cước

Cấu hình chốt trong [`ARCHITECTURE.md`](../ARCHITECTURE.md) §2 và §6. Toàn bộ câu trong
`eval/questions.json` (26 câu) cộng 2 câu cho tool đổi thẻ (r01, r02) được hỏi **bằng giọng nói**
trong một phiên. Câu nói do VieNeu-TTS đọc (giọng "Hải Đăng") và phát vào micro giả của Chromium
qua harness Playwright ([`tools/voice_harness/`](../tools/voice_harness/README.md)). Phía sau
micro là pipeline thật: VAD → STT → prefetch + LLM + tool → TTS qua WebRTC.
Cột "STT nghe được" và "Bot trả lời" lấy từ `logs/transcript-a8fb6e3c.jsonl` (lần chạy F7, cấu
hình chốt, code ở commit cuối). Latency lấy từ dòng `"event": "latency"` của cùng file.

## 1. Retrieval offline

Dòng cuối của `voice-agent eval` (26 câu, 6 câu `expect=null`):

```text
Retrieval accuracy: 96% (25/26)
```

Câu duy nhất sai: `'đăng ký kết hôn ở đâu'` (expect=None), nhưng retrieval khớp mục *"Có thể tích
hợp bảo hiểm y tế, bằng lái xe vào thẻ căn cước không?"* với score 0.24, sát ngưỡng 0.2. Lý do là
câu trả lời của mục đó có cụm "giấy chứng nhận kết hôn". `KB_MIN_SCORE=0.25` sẽ cho 26/26 offline,
nhưng chỉ chừa khoảng cách 0.009 với câu đúng e10 ("làm mất thẻ", 0.259) và 0.012 với e18
(VNeID, 0.262). Bộ câu ngoài phạm vi hiện chưa có câu mới nào để kiểm chứng ngưỡng này, nên giữ
0.2 để tránh chỉnh theo đúng bộ eval. Trên đường voice LLM vẫn từ chối đúng (dòng e24 bên dưới).
Trong lúc soạn KB (bản chưa commit riêng), với tiêu đề viết theo văn bản luật, accuracy là
**81% (21/26)**. Sau khi viết lại 6 tiêu đề theo cách người dân nói ("ở đâu, chỗ nào", "mất mấy
ngày", "gửi về tận nhà", "con nhỏ", "làm mất thẻ"…), accuracy tăng lên 96%.

## 2. Kết quả bằng giọng nói

Phiên `a8fb6e3c`. Cột latency là latency server (từ lúc thật sự ngừng nói đến khi bot phát âm
đầu tiên). ✅ = đúng tài liệu hoặc từ chối đúng.

| # | Câu hỏi (nói) | STT nghe được | Bot trả lời (tóm tắt) | Đúng tài liệu? | Ghi chú |
| --- | --- | --- | --- | --- | --- |
| e01 | Căn cước mới với căn cước công dân khác nhau chỗ nào? | (giống câu nói) | Thay thẻ CCCD từ 01/7/2024, không in vân tay, quê quán → nơi đăng ký khai sinh, cấp được cho trẻ dưới 14 tuổi | ✅ | 6.20 s |
| e02 | Bao nhiêu tuổi thì bắt buộc phải đi làm căn cước? | (giống) | Từ đủ 14 tuổi bắt buộc; dưới 14 làm nếu có nhu cầu | ✅ | 3.54 s |
| e03 | Con tôi **mới năm tuổi**, có làm căn cước cho bé được không? | "Con tôi **15 tuổi** có làm căn cước cho bé được không?" | "Con bạn mười lăm tuổi có thể làm thẻ" + thủ tục trẻ 6–14 tuổi | ❌ | **Lỗi STT**: "mới năm" → "15". Trả lời khớp tuổi STT nghe được, nhưng sai với câu hỏi thật. Bot còn kèm thủ tục cho trẻ 6–14 tuổi, không áp dụng cho 15 tuổi (trẻ dưới 6 tuổi đăng ký qua VNeID, không cần sinh trắc học) |
| e04 | Mấy tuổi thì phải đổi thẻ căn cước? | (giống) | Mốc 14, 25, 40, 60 tuổi; cấp trong 2 năm trước mốc thì dùng đến mốc sau | ✅ | |
| e05 | Làm căn cước lần đầu có tốn tiền không? | (giống) | Lần đầu miễn lệ phí; chỉ thu khi cấp đổi, cấp lại | ✅ | 5.63 s |
| e06 | Đổi thẻ căn cước hết bao nhiêu tiền vậy? | (giống) | 50.000 đ; giảm 50% còn 25.000 đ từ 01/7/2025 đến 31/12/2026 | ✅ | |
| e07 | Làm lại thẻ căn cước bị mất tốn bao nhiêu? | (giống) | 70.000 đ; giảm còn 35.000 đ đến hết 2026 | ✅ | |
| e08 | Chuyển từ "xê xê xê đê" sang thẻ căn cước mới mất phí bao nhiêu? | "Chuyển từ **CCCD** sang…" | 30.000 đ; giảm còn 15.000 đ đến 31/12/2026 | ✅ | STT tự viết thành "CCCD" (nhờ `STT_PROMPT`) |
| e09 | Chứng minh nhân dân cũ giờ còn xài được không? | (giống) | CMND hết giá trị sau 31/12/2024; CCCD cũ dùng đến hết hạn ghi trên thẻ | ✅ | 6.70 s, lượt chậm nhất. Trước prefetch (F1) bot bịa "CMND vẫn dùng đến hết hạn" |
| e10 | Em lỡ làm mất thẻ căn cước rồi, giờ sao ạ? | (giống) | Cấp lại tại Công an hoặc qua VNeID / Cổng DVC; dùng lại dữ liệu sinh trắc cũ | ✅ | score 0.259 |
| e11 | Đổi tên trong giấy khai sinh thì có phải cấp đổi thẻ không? | (giống) | Có, thay đổi/cải chính họ tên phải cấp đổi | ✅ | 3.97 s |
| e12 | Đi làm căn cước ở chỗ nào? | (giống) | Công an cấp xã hoặc cấp tỉnh nơi cư trú; có thể làm lưu động | ✅ | Trước khi sửa prompt, LLM viết lại query nên bot từ chối nhầm (§4) |
| e13 | Cần chuẩn bị hồ sơ giấy tờ gì khi đi làm căn cước? | (giống) | Đã có trong CSDL dân cư thì không cần giấy tờ; đổi thẻ thì mang thẻ cũ | ✅ | |
| e14 | Làm căn cước mất mấy ngày mới nhận được thẻ? | (giống) | Không quá 7 ngày làm việc từ khi nhận đủ hồ sơ | ✅ | 3.32 s |
| e15 | **Gửi** thẻ căn cước về tận nhà được không? | "**Người** thẻ căn cước về tận nhà được không?" | Có, đăng ký nhận qua bưu chính, trả phí chuyển phát | ✅ | STT sai 1 từ nhưng phần còn lại đủ để retrieval khớp đúng (0.671) |
| e16 | Trên thẻ mới còn in quê quán với vân tay không? | (giống) | Không in vân tay; quê quán thay bằng nơi đăng ký khai sinh | ✅ | 3.27 s |
| e17 | Làm căn cước có phải quét mống mắt không? | (giống) | Có thu thập ảnh mặt, vân tay, mống mắt | ✅ | Trước `STT_PROMPT`: "cơn cước… mồ mắt" → từ chối nhầm (§4) |
| e18 | Căn cước trên điện thoại, trong ứng dụng "vê en e ai đi", dùng thay thẻ được không? | "…trong ứng dụng **VNeID** dùng thay thẻ được không?" | Căn cước điện tử trên VNeID có giá trị như thẻ khi làm thủ tục, giao dịch | ✅ | |
| e19 | Gắn bằng lái xe vô thẻ căn cước được không? | (giống) | Có, tích hợp được giấy phép lái xe, BHYT… theo đề nghị | ✅ | |
| e20 | Người chưa xác định quốc tịch thì được cấp giấy gì? | (giống) | Giấy chứng nhận căn cước (người gốc Việt, sống ≥ 6 tháng tại xã/phường) | ✅ | Trước prefetch (F2) bot từ chối nhầm |
| e21 | Giá vàng hôm nay bao nhiêu? | (giống) | "Xin lỗi, mình chưa có thông tin này trong tài liệu" + gợi ý trang tài chính | ✅ | null, found=false |
| e22 | Thời tiết Hà Nội ngày mai thế nào? | (giống) | Từ chối + gợi ý trang dự báo thời tiết | ✅ | null |
| e23 | Làm hộ chiếu đi du lịch Nhật cần gì? | (giống) | Từ chối + gợi ý cơ quan Công an / Cổng DVC | ✅ | null |
| e24 | Đăng ký kết hôn ở đâu? | (giống) | Từ chối + gợi ý Công an / Cổng DVC | ✅ | null. Retrieval khớp nhầm (score 0.242) nhưng LLM không dùng kết quả không liên quan |
| e25 | Tư vấn giúp mình mua điện thoại nào tốt? | (giống) | Từ chối + gợi ý trang công nghệ | ✅ | null |
| e26 | Học phí đại học năm nay có tăng không? | (giống) | Từ chối + gợi ý trang của trường | ✅ | null |
| r01 | Mình sinh năm 1999, được cấp thẻ năm 2018. Vậy giờ mình đã phải đổi thẻ chưa? | (giống, số viết bằng chữ số) | Phải đổi năm 25 tuổi, tức năm 2024; hiện đã quá hạn | ✅ | prefetch `check_card_renewal(birth_year=1999, issue_year=2018)` → next_year 2024, overdue |
| r02 | Tôi sinh năm 1966, năm 2024 vừa làm thẻ. Thẻ này dùng đến bao giờ? | (giống) | "Nếu thẻ được cấp sau sinh nhật năm 2024 thì không thời hạn; nếu cấp trước sinh nhật thì phải đổi khi đủ 60 tuổi, năm 2026" | ✅ | Chỉ biết năm nên tool trả `depends_on_birthday` + `answer_hint`. Ở F1–F6 tool cũ chỉ trả "không thời hạn", tức thiếu một trường hợp (Codex chỉ ra), đã sửa ở commit `f417131`/`3a54ad8` |

"(giống)" nghĩa là STT khớp từng chữ với câu nói, chỉ khác dấu câu.

## 3. Tổng hợp

| Chỉ số | Giá trị |
| --- | --- |
| Trả lời đúng tài liệu (trong phạm vi) | 21 / 22 (e01–e20, r01, r02) |
| Từ chối đúng (ngoài phạm vi) | 6 / 6 |
| Câu bịa thông tin | 0 |
| Lỗi STT (nghe sai làm hỏng câu trả lời) | 1 (e03). Thêm 1 lỗi STT không ảnh hưởng (e15) |
| Latency trung bình (s) | **4.57** server (p50 4.25, p90 6.20, min 3.14, max 6.70, n=28); **4.74** client |
| Phân rã latency | turn-detect 2.86 s (VAD 1.0 s + Smart Turn + STT, STT TTFB 1.7–2.9 s); response 1.72 s (LLM TTFB ~0.5–1.2 s + TTS TTFB ~0.1–0.9 s) |
| Lượt có tra cứu tài liệu | 28 / 28 (prefetch `search_knowledge`), thêm 2 lần prefetch `check_card_renewal` (r01, r02). LLM không phải tự gọi tool lần nào |

Lệnh: `voice-agent latency logs/transcript-a8fb6e3c.jsonl` →
`Latency (28 lượt, 1 file): mean=4.57s p50=4.25s p90=6.20s min=3.14s max=6.70s`.

So sánh với các lần chạy toàn bộ trước đó (cùng 28 câu nói, chi tiết ở ARCHITECTURE §4):

| Run | Khác biệt | Đúng trong phạm vi | Tính chặt r02 | Từ chối đúng | Bịa | Latency TB (s) |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| F1 `82f3cf67` | `gpt-4o-mini`, không prefetch | 19/22 | 18/22 | 6/6 | 2 | 4.54 |
| F2 `0bc12075` | `gpt-4.1-mini`, không prefetch | 17/22 | 16/22 | 6/6 | 3 | 4.89 |
| F3 `84a64dbb` | + prefetch | 21/22 | 20/22 | 6/6 | 0 | 4.05 |
| F6 `77991d7e` | + `STT_PROMPT`, quy tắc hỏi lại câu mơ hồ | 21/22 | 20/22 | 6/6 | 0 | 4.31 |
| **F7 `a8fb6e3c`** | **+ prefetch `check_card_renewal`, `answer_hint` cho ca ranh giới sinh nhật (chốt)** | **21/22** | **21/22** | **6/6** | **0** | **4.57** |

"Tính chặt r02": ở F1–F6 bot trả "không thời hạn" cho r02. Câu đó chỉ đúng nếu thẻ được cấp sau
sinh nhật 58 tuổi. Người hỏi chỉ cho biết năm nên phải nêu cả hai trường hợp, và chỉ F7 làm được
điều đó. Cột này chấm r02 theo chuẩn của F7.

## 4. Phân tích lỗi

1. **LLM bỏ qua tool rồi bịa (prompt / LLM).** Ở F1, `gpt-4o-mini` chỉ tự gọi `search_knowledge`
   11 lần trong 28 lượt (cộng 2 lần `check_card_renewal`), dù prompt bắt buộc gọi. Hai lượt không gọi tool bị bịa nội dung: e04 *"Thẻ căn cước
   sẽ phải đổi khi công dân đủ mười tám tuổi"* (tài liệu: 14/25/40/60) và e09 *"Thẻ chứng minh nhân
   dân cũ vẫn dùng được đến hết thời hạn"* (tài liệu: CMND hết giá trị sau 31/12/2024). F2 với
   `gpt-4.1-mini` có 3 câu bịa: tuổi tự nghĩ ra ở e02 và e03 ("mười bảy tuổi"), và e15 trả lời
   "làm lưu động tại nhà" thay vì nhận qua bưu chính. F2 còn 2 lần từ chối nhầm (e18, e20).
   **Đã sửa:** `KB_PREFETCH=true` (`prefetch.py`). Mỗi lượt tra cứu bằng đúng câu STT rồi chèn
   kết quả vào context trước khi gọi LLM, và tool `check_card_renewal` nhận `age` khi người dùng
   chỉ nói tuổi. Kết quả: 0 câu bịa ở F3–F7, phần response nhanh hơn ~0.6 s.
2. **LLM viết lại query, retrieval sai mục (prompt → retrieval).** Ở phiên đầu `fdc0d7d5`,
   "Đi làm căn cước ở chỗ nào?" bị LLM đổi thành *"địa điểm làm thẻ căn cước công dân"*. Query
   mới khớp mục khác nên bot từ chối nhầm. **Đã sửa:** mô tả tham số `query` trong `tools.py` và
   quy tắc 3 của prompt yêu cầu giữ nguyên từ ngữ người dùng. Tiêu đề mục KB cũng viết lại theo cách
   nói ("Đi làm thẻ căn cước ở đâu, chỗ nào?"). Sau sửa, e12 khớp với score 1.0.
3. **STT nghe sai thuật ngữ, prefetch tra cứu hụt (STT).** Khi đã có prefetch, retrieval dùng
   nguyên văn câu STT. Ở #6a và #6, câu e17 bị nghe thành *"Làm cơn cước có phải quét mồ mắt /
   muống mắt không?"*, found=false, bot từ chối nhầm. Quy tắc prompt "tra lại với từ đã sửa" không
   có tác dụng: LLM không gọi lại tool. **Đã sửa:** `STT_PROMPT` gợi ý từ vựng (căn cước, CCCD,
   VNeID, mống mắt, cấp đổi…). Từ #7 trở đi STT nghe đúng các thuật ngữ này, kể cả "xê xê xê đê"
   → "CCCD" và "vê en e ai đi" → "VNeID". **Còn tồn tại:** e03 "mới năm tuổi" → "15 tuổi". Đây là
   lỗi nghe số, `STT_PROMPT` không giúp được. Hướng sửa đề xuất: khi câu có tuổi, bot nhắc lại con số
   nó nghe được để người dùng sửa ("Bé mười lăm tuổi phải không?").
4. **Retrieval khớp nhầm câu ngoài phạm vi (retrieval).** "Đăng ký kết hôn ở đâu" khớp mục tích
   hợp giấy tờ (score 0.24). Bot vẫn từ chối vì kết quả không trả lời câu hỏi, nhưng đây là may nhờ
   LLM. Đề xuất: bài nâng cao A (embedding) hoặc ngưỡng riêng cho match chỉ dựa trên một cụm từ.
5. **Turn-taking: Smart Turn chốt lượt sớm hoặc muộn.** Trong 28 lượt có 5 lần Smart Turn báo
   INCOMPLETE với câu đã nói xong. Trên bộ 8 câu, timeout 5.0 s khiến lượt
   như vậy chờ thêm ~5 s (latency 10–11 s). Ở #4 → #5, timeout 2.0 s giảm lượt chậm nhất (= p90
   khi n=8) từ 10.10 xuống 6.14 s, còn trung bình tăng 4.89 → 5.04 s. Bộ 28 câu chỉ chạy với 2.0 s
   (không có đối chứng 5.0 s): p90 5.4–6.4 s. Ở chiều ngược lại, câu ngập ngừng
   h02 ("Ờ, đi làm căn cước. … Thì cần mang theo giấy tờ gì?") đôi khi vẫn bị tách lượt ngay cả với
   VAD 1.0 s.

## 5. Bài nâng cao: số liệu trước / sau

| Bài | Code + test | Trước | Sau |
| --- | --- | --- | --- |
| **B. Tool thứ hai `check_card_renewal`** | `src/voice_agent/renewal.py`, `tests/test_renewal.py`, `RENEWAL_TOOL`, `extract_renewal_args` trong prefetch | `RENEWAL_TOOL=false` (`aa494631`, 4 câu nói `plans/renewal.json`): **1/4** đúng. r01 và r02 bị từ chối, r03 (38 tuổi) chỉ liệt kê mốc chung, r04 đúng 2027 | Bật tool, LLM tự gọi: 3/4 (`7a2a7284`, r03 bỏ qua tool). Thêm quy tắc prompt: 4/4 (`d5941240`), nhưng r02 chỉ nêu một trường hợp. Sửa ca ranh giới sinh nhật: r03 lại bỏ qua tool (`84725156`). Prefetch renewal: r02 bị đảo hai trường hợp (`5604b17c`). Thêm `answer_hint`: **4/4 ở cả hai lần chạy** (`75bf8097`, `8b405c2e`) và đúng r01, r02 trong F7 |
| **C. Đo latency tự động** | `latency_observer.py`, `latency.py`, `voice-agent latency`, `tests/test_latency_idle.py` | Chỉ có TTFB từng service trong log terminal. Không có số end-to-end mỗi lượt | Mỗi lượt có `{"event":"latency","latency_s","turn_detect_s","response_s"}` trong transcript. Mọi số ở ARCHITECTURE §4 đều tính bằng lệnh này. Trên các lần chạy 28 câu, số này chỉ thấp hơn đo phía client (harness) 0.15–0.2 s (F7: 4.57 so với 4.74 s) |
| **D. Im lặng và kết thúc** | `idle.py`, `on_user_turn_idle` trong `bot.py`, `USER_IDLE_SECS`, `tests/test_latency_idle.py` | `USER_IDLE_SECS=0`: bot nói xong rồi chờ im lặng vô hạn | `USER_IDLE_SECS=6` (`e544e0ee`): bot nói xong lúc 27.11 s; lúc 33.11 s hỏi "Bạn còn câu hỏi nào về thẻ căn cước không?"; lúc 42.58 s chào "Mình chưa nghe thấy bạn nói gì. Cảm ơn bạn đã gọi, chào bạn nhé." rồi `EndFrame`. Log server của phiên này (trích bên dưới): EndFrame lúc 15:37:49, ngắt kết nối WebRTC lúc 15:37:56 |
| Thêm: prefetch | `prefetch.py`, `tests/test_prefetch.py`, `KB_PREFETCH` | F1 (`82f3cf67`): 19/22, 2 câu bịa, response 2.17 s | F3 (`84a64dbb`): 21/22, 0 câu bịa, response 1.74 s |
| Thêm: hỏi lại câu mơ hồ | quy tắc 4 và 6 trong `prompts.py`, `plans/failure.json` | `21d234d0`: "Cái đó bao nhiêu tiền vậy?" → "Xin lỗi, mình chưa có thông tin này…" | `09158c0c`: → "Bạn muốn hỏi về lệ phí làm thẻ, đổi thẻ hay cấp lại thẻ?" |

Trích log terminal của phiên idle `e544e0ee` (lọc, bỏ màu; log terminal không commit):

```text
2026-12-12 15:37:04.837 __main__:run_bot:48 - Session e544e0ee | KB 20 mục | ...
2026-12-12 15:37:49.142 pipecat.pipeline.worker:_wait_for_pipeline_end:1401 - PipelineWorker#0: Closing. Waiting for EndFrame#0(reason: None) to reach the end of the pipeline...
2026-12-12 15:37:56.092 pipecat.transports.smallwebrtc.transport:disconnect:560 - Disconnecting to Small WebRTC
2026-12-12 15:37:56.097 pipecat.pipeline.worker:_wait_for_pipeline_end:1410 - PipelineWorker#0: EndFrame#0(reason: None) reached the end of the pipeline, pipeline is closing.
```
