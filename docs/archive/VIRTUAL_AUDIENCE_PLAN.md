# Detailed Implementation Plan: Twitch 3-Account AI Orchestrator & UI/UX

> **Tài liệu lịch sử — lưu trữ ngày 11/12/2026.** Nội dung phản ánh thiết kế hoặc kiểm chứng tại thời điểm triển khai, không phải đặc tả hiện hành. Các yêu cầu giữ Hacker/Matrix và chuyển Hacker ↔ Pastel đã được thay thế bởi [đặc tả giao diện hiện hành](../UI_SPEC.md).

- **Tài liệu đối chiếu:** `VIRTUAL_AUDIENCE_SPEC.md`
- **Quy tắc thực thi:** Triển khai tuần tự từng Phase. Dừng lại tại mỗi **Verification Gate** để chạy test offline xác nhận pass trước khi sang Phase kế tiếp. Không dùng credential Twitch/Modal thật trong mọi bài test tự động.

---

## Cấu trúc thư mục triển khai

```text
gemma4-modal-chatbot/
├── config/
│   └── twitch_audience.example.json    # Mẫu cấu hình 3 nhân vật & nhịp Burst/Rest
├── twitch_audience/
│   ├── __init__.py
│   ├── config.py                       # Dataclass cấu hình + validate chặt
│   ├── auth.py                         # OAuth 2.0 PKCE cho 3 slot + token store/refresh
│   ├── api.py                          # Twitch EventSub WebSocket (1 listener) + Helix (3 senders)
│   ├── orchestrator.py                 # Pure logic: chọn lượt, Burst/Rest, prompt, sanitizer
│   ├── service.py                      # Worker độc lập: OS lock, stop.marker, status/log atomic
│   └── __main__.py                     # CLI: python -m twitch_audience run|status|stop
├── local_app/
│   ├── app.py                          # Sidebar điều hướng: AI Chatbot | Virtual Audience
│   └── audience_ui.py                  # Giao diện Twitch Dark Studio (2 cột + CSS riêng)
└── tests/
    ├── test_audience_config.py
    ├── test_audience_auth_api.py
    ├── test_audience_orchestrator.py
    └── test_audience_service_ui.py
```

---

## Phase 1: Config Schema & Dữ liệu mẫu (`twitch_audience/config.py`)

**Mục tiêu:** Xây dựng bộ cấu hình cho 3 slot nhân vật, kênh mục tiêu và các ngưỡng bảo vệ chi phí/spam.

1. Tạo package `twitch_audience/` và file `config/twitch_audience.example.json` chứa sẵn 3 nhân vật tiếng Việt có tính cách đối lập (thân thiện / cà khịa nhẹ / phân tích game) với 3 mã màu Twitch nổi bật (`#00E676`, `#FF6B6B`, `#38BDF8`).
2. Viết `twitch_audience/config.py`:
   - `BotSlotConfig`: `slot_id` (`slot_1 | slot_2 | slot_3`), `display_name`, `color_hex`, `personality`, `enabled`, `weight`.
   - `AudienceConfig`: `target_channel`, `game_name`, `stream_title`, `dry_run` (`True`), `live_confirmed` (`False`), `burst_min_msgs` (`3`), `burst_max_msgs` (`6`), `min_interval_s` (`20`), `max_interval_s` (`45`), `rest_min_minutes` (`4`), `rest_max_minutes` (`8`), `max_messages_per_session` (`60`), `max_duration_minutes` (`90`), `max_reply_chars` (`350`), `llm_max_tokens` (`90`), `blocked_terms` (`list[str]`), `slots` (`list[BotSlotConfig]`).
   - Validate chặt: `min_interval_s >= 15`, `rest_min_minutes >= 2`, `1 <= max_messages_per_session <= 200`, `max_reply_chars <= 450`.
3. Cập nhật `.gitignore` chặn `.secrets/`, `artifacts/audience/`, `config/twitch_audience.json`; cập nhật `.env.example` thêm `TWITCH_CLIENT_ID`, `TWITCH_CLIENT_SECRET`, `TWITCH_REDIRECT_URI=http://localhost:8765/callback`.

* **Verification Gate 1:** Chạy `tests/test_audience_config.py` kiểm tra load/save/fallback và từ chối giá trị vượt biên.

---

## Phase 2: Multi-Slot OAuth PKCE & Twitch Transport (`auth.py`, `api.py`)

**Mục tiêu:** Cho phép 3 tài khoản Twitch đăng nhập OAuth độc lập và giao tiếp chuẩn với EventSub + Helix.

1. Viết `twitch_audience/auth.py`:
   - `start_oauth_flow(slot_id)`: Sinh `state` + PKCE `code_verifier`/`code_challenge`, mở loopback server `localhost:8765` có timeout 180s để nhận callback.
   - Đổi `code` lấy token, gọi `/oauth2/validate` lấy `user_id` và `login`, lưu atomic vào `.secrets/twitch_{slot_id}.json`.
   - Cung cấp `load_slot_token(slot_id)`, `disconnect_slot(slot_id)`, `refresh_slot_token(slot_id)`, `validate_slot_token(slot_id)`.
2. Viết `twitch_audience/api.py`:
   - `HelixClient`: `get_user_by_login()`, `get_channel_info(broadcaster_id)`, `create_chat_subscription(session_id, broadcaster_id, listener_user_id)`, `send_chat_message(sender_token, broadcaster_id, sender_id, message, reply_parent_message_id=None)` — parse `is_sent` & `drop_reason`, **không retry** khi timeout mơ hồ.
   - `EventSubClient` (async): Xử lý `session_welcome` (subscribe trong 10s), `session_keepalive`, `notification` (`channel.chat.message`), `session_reconnect` (nối socket mới trước khi đóng socket cũ), `revocation`.

* **Verification Gate 2:** Chạy `tests/test_audience_auth_api.py` (mock toàn bộ HTTP/WebSocket) kiểm tra tách biệt 3 file token, state mismatch, refresh token, `session_reconnect` handover và xử lý `is_sent=false`.

---

## Phase 3: Orchestrator Engine & Burst-Rest Pacing (`orchestrator.py`)

**Mục tiêu:** Xây dựng bộ não điều phối 3 nhân vật thuần túy (pure Python, không gọi mạng trực tiếp).

1. Quản lý `RoomMessage` (`message_id`, `sender_id`, `sender_name`, `color_hex`, `content`, `role: bot|streamer|viewer`, `reply_to_name`, `timestamp`) trong ring buffer tối đa 15 tin nhắn.
2. Triển khai máy trạng thái **Burst & Rest**:
   - Đếm số tin trong đợt `burst_remaining`; hết đợt tự chuyển sang trạng thái `resting` trong khoảng `[rest_min_minutes, rest_max_minutes]` để GPU Modal ngủ.
   - Nếu có tin nhắn mới từ Streamer hoặc Quick Cue, cho phép đánh thức sớm để phản hồi tự nhiên.
3. Chọn lượt `select_next_slot(slots, last_bot_slot_id)` cấm lặp 2 lượt liên tiếp.
4. Dựng prompt tách biệt System Persona + Stream Context + Room History; hàm `clean_and_filter_reply()` xóa `<think>...</think>`, gộp 1 dòng, chặn `/` & `.` đầu dòng, cắt tiền tố tên bot, kiểm tra `blocked_terms`, cắt `<= max_reply_chars`.
5. Hàm `generate_dry_run_reply()` tạo hội thoại mẫu 3 nhân vật nói qua lại mà không gọi LLM.

* **Verification Gate 3:** Chạy `tests/test_audience_orchestrator.py` kiểm tra turn-taking, chu kỳ Burst → Rest → Burst, xóa `<think>`, chặn `.command`/`/command`, blocklist, và `dry_run` không gọi `llm_fn`.

---

## Phase 4: Local Worker Service & CLI (`service.py`, `__main__.py`)

**Mục tiêu:** Chạy tiến trình nền ổn định ngoài Streamlit để không bị rớt kết nối khi UI rerun.

1. Viết `twitch_audience/service.py`:
   - OS file lock đa nền tảng (`msvcrt` trên Windows / `fcntl` trên Linux/macOS) tại `artifacts/audience/worker.lock`.
   - Đọc `artifacts/audience/stop.marker` và `artifacts/audience/cue.jsonl` (nhận Quick Cue từ UI mà không cần restart worker).
   - Tách bất đồng bộ: 1 async task giữ EventSub WebSocket luôn thông suốt, 1 task riêng chạy vòng lặp Orchestrator + gọi lazy `ModalLLMClient` (timeout `110s`, `max_tokens=90`).
   - Ghi `artifacts/audience/status.json` atomic (có retry ngắn chống `PermissionError` trên Windows) và `artifacts/audience/events.jsonl` (xoay vòng tối đa 500 dòng, không lưu token).
2. Viết `twitch_audience/__main__.py` hỗ trợ `python -m twitch_audience run | status | stop`.

* **Verification Gate 4:** Chạy test trong `tests/test_audience_service_ui.py` xác nhận singleton lock chặn instance thứ 2, stop marker dừng sạch và hủy tin đang chờ, `status.json` không chứa token hay raw stacktrace.

---

## Phase 5: Giao diện Twitch Dark Studio (`local_app/audience_ui.py` & `local_app/app.py`)

**Mục tiêu:** Xây dựng giao diện đẹp, hiện đại, dễ thao tác đúng chuẩn UI/UX trong `VIRTUAL_AUDIENCE_SPEC.md` (Mục 4).

1. Cập nhật `local_app/app.py`:
   - Đặt `st.set_page_config(..., layout="wide")`.
   - Thêm điều hướng gọn ở đầu Sidebar: `💬 AI Chatbot` (mặc định) và `🎭 Virtual Audience (3 AI)` với lazy-import `local_app/audience_ui.py`.
2. Viết `local_app/audience_ui.py`:
   - Inject 1 block `<style>` duy nhất áp dụng bảng màu Twitch Dark (`#0E0E10` canvas, `#18181B` cards, `#9146FF` accent, `#2A2A2E` borders, status pills bo tròn).
   - **Top Header Bar:** Tên kênh `#target_channel`, badge trạng thái (`DRY-RUN`, `LIVE - BURST`, `LIVE - RESTING`, `STOPPED`), cụm nút **Start / Pause / Stop** và bộ đếm `X/60 msgs`.
   - **Cột trái (65%):** Khung chat dark-mode cuộn cố định (`460px`) render HTML sạch (escape XSS bằng `html.escape`) hiển thị timestamp, tên màu từng bot, dòng phụ `↳ Trả lời @...`, badge `STREAMER`, kèm ô nhập **Quick Cue** ngay bên dưới.
   - **Cột phải (35%):** 3 Tabs (`Tài khoản (3)`, `Nhân vật & Kênh`, `Nhịp & Chi phí`) với 3 card slot OAuth gọn gàng, 3 expander chỉnh persona + `st.color_picker`, 2 thanh `st.progress` theo dõi ngân sách phiên, và checkbox bật Live Mode có cảnh báo rõ ràng.
   - Dùng `st.fragment(run_every=2)` chỉ để đọc file `status.json` & feed chat cục bộ khi worker đang chạy — **tuyệt đối không gọi mạng khi mở trang**. Dùng `st.toast` cho thông báo thao tác.

* **Verification Gate 5:** Chạy Streamlit `AppTest` kiểm tra cả 2 tab (`AI Chatbot` và `Virtual Audience`) render không lỗi, 0 external network call khi mở trang, và toàn bộ test suite (`tests/`) pass 100%.