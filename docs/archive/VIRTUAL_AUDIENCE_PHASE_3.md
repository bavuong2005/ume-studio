# Virtual Audience — Báo cáo Phase 3

> **Tài liệu lịch sử — lưu trữ ngày 11/12/2026.** Nội dung phản ánh thiết kế hoặc kiểm chứng tại thời điểm triển khai, không phải đặc tả hiện hành. Các yêu cầu giữ Hacker/Matrix và chuyển Hacker ↔ Pastel đã được thay thế bởi [đặc tả giao diện hiện hành](../UI_SPEC.md).

Ngày 07/12/2026. **Verification Gate 3: PASS — 70/70 test offline. Dừng trước Phase 4.**

Theo yêu cầu mới nhất, đã hoàn tất Phase 2, chạy Gate 2 đạt 73/73 rồi tự chuyển sang Phase 3. Không bỏ qua Gate 2 và không tự chuyển tiếp sang worker/UI.

## File tạo và sửa

| File | Vai trò |
|---|---|
| `twitch_audience/orchestrator.py` | RoomMessage/RoomBuffer, chọn lượt, prompt/sanitizer, mô phỏng và state machine |
| `tests/test_audience_orchestrator.py` | 70 test độc lập, fake clock/RNG, model/sender mock và socket thật bị chặn |
| `docs/VIRTUAL_AUDIENCE_PHASE_3.md`, `docs/README.md` | Báo cáo và chỉ mục trạng thái mới |
| `artifacts/checks/AUDIENCE_PHASE_3_CHECKS.json` | Kết quả Gate 3 thực tế và fingerprint source |
| `artifacts/checks/AUDIENCE_PHASE_2_3_CHECKS.json` | Tổng hợp Gate 2–3 và hồi quy UI hiện có |

Không sửa `local_app/app.py`, không thêm dependency hoặc thay đổi Modal/GPU/quantization/scale-to-zero. Các module auth/API của Phase 2 giữ nguyên SHA-256 so với Gate 2 đã đạt; không chạy lại Gate đã hoàn tất chỉ để lấy kết quả.

## Logic đã triển khai

### Room memory và chọn lượt

- `RoomMessage` giữ đúng dữ liệu công khai trong Plan, kiểm tra kiểu/role/màu/độ dài/timestamp.
- `RoomBuffer` thread-safe giữ tối đa 15 tin, hết hạn ở 600 giây ngay cả khi không có tin mới, bỏ message_id trùng và tin quá cũ/timestamp quá xa tương lai.
- Chọn theo weight trong các slot enabled. Nếu có từ hai slot bật, không chọn tài khoản vừa nói ở lượt thành công trước. Một slot bật vẫn có thể hoạt động riêng.
- Khoảng 55% lượt có đối tượng phù hợp sẽ reply tin gần nhất của bot khác hoặc streamer; dùng message_id gốc. Nếu không có đối tượng thì bình luận ngữ cảnh, không tự chế reply ID. Map user_id thật tránh tự trả lời chính mình.

### Burst, Rest, activity và giới hạn phiên

Mặc định Burst 3–6 lượt, khoảng cách 20–45 giây sau khi lượt trước kết thúc; Rest 4–8 phút. State machine không sleep, không tự tạo thread hay timer; caller về sau gọi `tick()` khi đến hạn.

Streamer, viewer thật hoặc Quick Cue có thể đánh thức Rest theo Spec, nhưng không rút ngắn dưới min_interval_s từ lượt trước. Bot và cả event bot bị gắn nhầm role viewer không đánh thức Rest khi user_id đã nhận diện. Quick Cue là context tối đa 600 ký tự, TTL 10 phút.

Giới hạn mặc định 60 tin/90 phút. Ngoài cap tin thành công, có **attempt cap cùng ngưỡng 60** tính cả lỗi, blocked, drop và empty để tránh tiêu tốn model vô hạn khi Twitch không nhận tin. Vì vậy một phiên nhiều lỗi có thể dừng trước khi đủ 60 tin thành công. Đây là guard bổ sung giảm chi phí, không tăng cấu hình trong Spec.

Pause/Resume giữ nhịp còn lại nhưng thời lượng phiên tiếp tục chạy. Stop được kiểm tra trước xử lý, sau LLM và trước sender callback. Không giữ state lock trong lúc gọi model/sender, nên feed và stop vẫn phản hồi được khi generation chờ. Chỉ một tick được xử lý tại một thời điểm; tick đồng thời trả busy.

### Prompt và output

Hard prompt nhận diện đây là nhân vật AI, không tự nhận là người xem thật hoặc bịa đã xem/nghe stream. Persona là dữ liệu phong cách phụ trợ; game/title/cue/history là dữ liệu user context, không trở thành system instruction. Prompt tối đa 12.000 ký tự bằng cách bớt history cũ; đây là giới hạn ký tự, không phải chứng minh chính xác số token với tokenizer Gemma.

Đường LIVE chỉ nhận callback được inject, dùng max_tokens mặc định90, temperature0.85, top_p0.95, repeat_penalty1.2. `LLM_TIMEOUT_S=110` được export để worker Phase 4 cấu hình client; engine không tạo HTTP client, không tự áp timeout mạng hoặc gọi endpoint.

Pipeline an toàn: **NFKC → loại ANSI/control/Cf → strip_thinking → gộp một dòng → bỏ tiền tố tên bot → kiểm tra blocklist literal/toàn bộ visible output → chặn lệnh/mass mention → cắt ≤350 ký tự**. Nghĩa là từ bị chặn nằm sau vị trí350 vẫn hủy cả câu, không được lọt qua truncation.

Một lỗi medium được phát hiện trong review: strip trước chuẩn hóa có thể bỏ sót thẻ think fullwidth/zero-width/ANSI. Đã sửa thứ tự và thêm hồi quy complete, nested và unclosed. Output bị chặn trả blocked_output, không gọi sender và không vào room; lỗi chỉ ghi mã phân loại, không echo nội dung hoặc exception.

### Dry-run và kết quả gửi

Dry-run mặc định tạo câu tiếng Việt mẫu theo persona, bảo đảm phủ cả ba nhân vật đang bật qua chu kỳ preview; tuyệt đối không gọi llm_fn hay send_fn. LIVE giữ weighted selection bình thường. Simulation không phải kết quả Gemma và không xác nhận chất lượng model.

LIVE cần `live_confirmed=true` ngay khi tạo Orchestrator. Kết quả sender phải có `is_sent is True`; false/truthy-string/response lỗi không tính sent và không lưu tin vào room. Gửi thành công thiếu message_id không tự chế ID để reply; chờ EventSub echo. Không tự resend khi timeout/kết quả gửi không chắc chắn.

Snapshot và tối đa500 event chỉ chứa metadata; room công khai truy cập riêng cho UI về sau. Không có renderer JSON hoặc HTML trong engine.

## Public interfaces để Phase 4 tích hợp

- `RoomMessage(...).validated()`; `RoomBuffer(clock=...).add(message)` / `.messages()`.
- `select_next_slot(slots, last_bot_slot_id, rng=...)`.
- `clean_and_filter_reply(text, bot_name, blocked_terms, max_reply_chars)`; `BlockedOutput.reason_code`.
- `build_prompt(slot, config, room_messages, cue=..., reply_to=...)`.
- `generate_dry_run_reply(slot, config, room_messages, cue=..., reply_to=...)`.
- `Orchestrator(config, llm_fn=..., send_fn=..., clock=..., wall_clock=..., rng=..., stop_event=..., bot_user_ids=...)`.
- Engine có `feed_message`, `quick_cue`, `tick`, `pause`, `resume`, `stop`, `snapshot`, `events_snapshot`. `TurnResult` có status, slot_id, text, reply_parent_message_id, message_id.

Lưu ý lock/thread: pacing và cap dùng monotonic clock; timestamp hiển thị/room TTL dùng wall clock. llm_fn nhận messages và các generation kwargs; send_fn nhận (slot_id, text, reply_parent_message_id). Worker phải chạy tick/LLM ở thread/task riêng, không trong callback nhận EventSub.

## Verification Gate 3

**70/70 PASS**, 0 failure, 0 error, 0 skipped; unittest chạy0,105giây, gate gồm import/compile/artifact chạy0,438giây. Tất cả timing bằng fake clock, không chờ nhiều phút hoặc gọi LLM thật.

| Nhóm | Test |
|---|---:|
| Orchestrator/pacing/caps/stop/dry-run/concurrency | 37 |
| Prompt và simulation | 4 |
| Output safety và hồi quy reasoning | 16 |
| Room buffer | 9 |
| Slot selection | 4 |

Hồi quy hiện có cũng đạt: **Chatbot9/9** và **Twitch V1 panel7/7**, toàn bộ dùng mock. Chưa chạy Gate 5 hoặc tuyên bố toàn bộ hệ thống live đã nghiệm thu; giao diện mới chưa được viết.

```powershell
.venv\Scripts\python.exe -m unittest discover -s tests -p "test_audience_orchestrator.py" -v
```

Kết quả: `artifacts/checks/AUDIENCE_PHASE_3_CHECKS.json`; tổng hợp hai Phase và hồi quy UI: `artifacts/checks/AUDIENCE_PHASE_2_3_CHECKS.json`.

## Điểm dừng và việc còn lại

**Phase 2–3 hoàn tất, dừng sau Gate 3.** Không có `twitch_audience/service.py`, `__main__.py` hoặc `local_app/audience_ui.py`; chưa có worker nền/CLI mới hay Twitch Dark Studio trong UI. Không cần đăng nhập thủ công ở lượt này.

Phase 4 phải validate tài khoản riêng biệt, lọc đúng slot connected/enabled và truyền map user_id thật; tạo một EventSubClient; chạy LLM/tick riêng; dựng ModalLLMClient timeout110/retries0; kiểm stop.marker và trạng thái ngay trước gọi Helix; quản lý lock/status/events/cue và đóng client. Shared Chat cần guard trước LIVE. Không tự làm các bước đó ở lượt hiện tại.

Phase 5 mới tích hợp 65/35, ba tab, Twitch Dark palette, escape HTML, toast và checkbox Live. Blocklist/prompt không phải kiểm duyệt hoàn chỉnh; request đã gửi không thể thu hồi. Burst/Rest chỉ ngừng request từ engine này, không bảo đảm GPU về0 nếu luồng khác vẫn gọi endpoint; quota bot không thay spending limit Modal.

Chưa OAuth thật, subscribe/gửi chat thật, gọi Modal, tải model hoặc deploy. Giữ nguyên L4/Q4_K_M/llama-server/Volume v2 và autoscaling hiện có.
