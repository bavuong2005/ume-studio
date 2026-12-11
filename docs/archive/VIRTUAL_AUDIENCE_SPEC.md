# Technical Specification: Twitch 3-Account AI Orchestrator (Virtual Audience)

> **Tài liệu lịch sử — lưu trữ ngày 11/12/2026.** Nội dung phản ánh thiết kế hoặc kiểm chứng tại thời điểm triển khai, không phải đặc tả hiện hành. Các yêu cầu giữ Hacker/Matrix và chuyển Hacker ↔ Pastel đã được thay thế bởi [đặc tả giao diện hiện hành](../UI_SPEC.md).

- **Phiên bản:** 2.0
- **Phạm vi:** Module mở rộng cho ứng dụng Local Chatbot (`local_app/`), dùng chung hạ tầng **Gemma 4 31B CRACK (GGUF)** trên **Modal.com GPU L4** (`min_containers=0`, `max_containers=1`, `scaledown_window=120`).
- **Mục tiêu:** Điều phối **3 tài khoản Twitch riêng biệt** (xác thực qua OAuth 2.0 + PKCE) tham gia vào một kênh stream mục tiêu, đọc ngữ cảnh khung chat thật qua EventSub WebSocket, tự bình luận và đối đáp qua lại một cách tự nhiên bằng chính tài khoản của từng bot.

---

## 1. Kiến trúc Xác thực & Giao tiếp Twitch (3 Accounts, 1 App)

### 1.1. Xác thực OAuth 2.0 + PKCE (Tuyệt đối không dùng Username/Password)
- Chỉ cần đăng ký **1 Twitch Application** duy nhất (`TWITCH_CLIENT_ID` trong `.env`, `TWITCH_CLIENT_SECRET` tùy chọn, redirect URI `http://localhost:8765/callback`).
- Hệ thống quản lý **3 Account Slots** (`slot_1`, `slot_2`, `slot_3`). Người dùng bấm nút **Kết nối OAuth** cho từng slot (đăng nhập từng tài khoản trên trình duyệt / tab ẩn danh và bấm *Authorize*).
- Quyền tối thiểu (Scopes): `user:read:chat` và `user:write:chat`.
- Lưu trữ token tách biệt, ghi atomic vào `.secrets/twitch_slot_{1,2,3}.json` (bắt buộc nằm trong `.gitignore`). Tự động `refresh_token` khi gần hết hạn và `validate` định kỳ mỗi giờ.
- **Ràng buộc an toàn:** Không bao giờ hiển thị form nhập mật khẩu, không lưu password, không in token ra UI/log.

### 1.2. Luồng đọc & gửi tin nhắn (EventSub + Helix)
- **Đọc ngữ cảnh (1 kết nối duy nhất):** Chọn 1 slot đã kết nối (ưu tiên `slot_1`) làm **Listener** mở 1 kết nối **Twitch EventSub WebSocket** đăng ký `channel.chat.message` (v1) cho `broadcaster_user_id` của kênh mục tiêu (phải subscribe trong vòng 10 giây sau `session_welcome`).
- **Nhận diện bối cảnh stream:** Gọi `GET /helix/channels?broadcaster_id=...` lúc khởi động và cập nhật mỗi 15 phút để lấy `game_name` và `title`.
- **Gửi tin nhắn bằng đúng tài khoản được chọn:** Khi Orchestrator chọn `slot_k` phát biểu, gọi `POST https://api.twitch.tv/helix/chat/messages` bằng **OAuth token của `slot_k`** với `broadcaster_id`, `sender_id = slot_k.user_id`, và tùy chọn `reply_parent_message_id` (khi trả lời trực tiếp tin nhắn của bot khác hoặc người xem).
- **Kiểm tra `is_sent`:** Bắt buộc đọc `data[0].is_sent` và `drop_reason` từ response của Helix; không retry mù quáng khi gặp timeout không rõ trạng thái.

---

## 2. Cơ chế Điều phối 3 Nhân vật (Orchestrator Engine)

### 2.1. Trí nhớ phòng chat & Tương tác
- **Shared Room Buffer:** Lưu trong RAM 15 tin nhắn gần nhất trên kênh (gồm tin nhắn của streamer, khán giả thật nếu có, và tin nhắn của cả 3 bot), tự hết hạn sau 10 phút.
- **Turn-Taking thông minh:**
  - Cấm 1 tài khoản nói 2 lượt liên tiếp (khi có $\ge 2$ slot đang bật).
  - Xác suất tương tác: ~55% phản hồi trực tiếp tin nhắn gần nhất của bot khác hoặc streamer (gắn `reply_parent_message_id`), ~45% tự bình luận về game/tiêu đề stream hoặc sự kiện streamer vừa gõ vào ô Quick Cue.
- **Định dạng đầu ra (Output Contract):**
  - Gỡ sạch thẻ `<think>...</think>` (kể cả thẻ chưa đóng).
  - Gộp thành 1 dòng duy nhất, độ dài mục tiêu **80–200 ký tự** (trần cứng 350 ký tự).
  - Chặn lệnh bắt đầu bằng `/` hoặc `.` ở đầu chuỗi, chặn `@everyone`/`@here`, cắt bỏ tiền tố `"Tên_Bot:"` nếu model tự thêm.
  - Áp dụng **Output Safety Filter** (blocklist từ khóa vi phạm Twitch ToS) trước khi gọi Helix API; nếu dính lọc thì hủy gửi và ghi log `blocked_output`.
- **Tham số gọi Modal LLM:** `max_tokens = 90`, `temperature = 0.85`, `top_p = 0.95`, `repeat_penalty = 1.2`, HTTP timeout `110s` (chạy trên async task/thread riêng để không làm rớt EventSub keepalive khi Modal cold start).

---

## 3. Kiểm soát Chi phí Modal ($30/tháng) & Chống Spam

Vì Modal L4 có `scaledown_window = 120s`, nếu 3 bot chat liên tục dưới 2 phút/tin thì GPU sẽ sáng liên tục (~$0.80/giờ). Hệ thống bắt buộc có **Chế độ Nhịp Sóng (Burst & Rest Pacing)**:
1. **Chế độ mặc định `dry_run = true`:** Vẫn cho phép kết nối xem thử hoặc chạy mô phỏng hoàn toàn offline (0 USD Modal, 0 tin nhắn bắn lên Twitch). Muốn bắn tin thật lên Twitch phải bật checkbox **Live Mode** rõ ràng.
2. **Burst & Rest Pacing:**
   - **Giai đoạn Nhộn nhịp (Burst):** 3 bot nói chuyện qua lại từ `3–6 tin nhắn`, cách nhau ngẫu nhiên `20–45 giây`.
   - **Giai đoạn Nghỉ (Rest):** Tự động nghỉ `4–8 phút` (đủ để Modal GPU scale về `0`, không đốt tiền) rồi mới vào đợt nói chuyện tiếp theo — hoặc tỉnh dậy sớm hơn nếu streamer/viewer thật vừa chat.
3. **Hard Session Caps:**
   - `max_messages_per_session`: Mặc định **60 tin nhắn**.
   - `max_duration_minutes`: Mặc định **90 phút**.
   - Chạm bất kỳ ngưỡng nào → Worker tự dừng sạch sẽ.
4. **Tách Worker độc lập (`twitch_audience/service.py`):** Chạy tiến trình riêng ngoài Streamlit, có OS file lock đa nền tảng (`msvcrt`/`fcntl`), `stop.marker`, ghi `artifacts/audience/status.json` (atomic có retry trên Windows) và `events.jsonl` xoay vòng tối đa 500 dòng.

---

## 4. Đặc tả Thiết kế UI/UX (Twitch Dark Studio Design System)

> **Yêu cầu bắt buộc đối với Coding Agent:** Không dùng bố cục mặc định rời rạc của Streamlit, không dump dict/JSON thô ra màn hình, không tạo hàng loạt hộp `st.info`/`st.success` xếp chồng. Phải áp dụng đúng Design System dưới đây thông qua 1 block CSS chuẩn trong `local_app/audience_ui.py`.

### 4.1. Bảng màu & Typography
- **Nền chính (App Canvas):** `#0E0E10` (Twitch Dark).
- **Nền thẻ / Khung (Surface Card):** `#18181B`, viền `1px solid #2A2A2E`, bo góc `12px`, padding `16px`.
- **Màu nhấn chính (Primary Accent):** `#9146FF` (Twitch Purple), hover `#772CE8`.
- **Màu trạng thái (Semantic Pills):**
  - `LIVE / CONNECTED`: Nền `rgba(0, 230, 118, 0.14)`, chữ `#00E676`.
  - `DRY-RUN / RESTING`: Nền `rgba(255, 179, 0, 0.14)`, chữ `#FFB300`.
  - `STOPPED / ERROR`: Nền `rgba(255, 75, 75, 0.14)`, chữ `#FF4B4B`.
- **Chữ:** Chính `#EFEFF1`, phụ/timestamp `#ADADB8`, font hệ thống `Inter, -apple-system, sans-serif`; bộ đếm thời gian và log dùng `JetBrains Mono, monospace`.

### 4.2. Bố cục 2 Cột Studio (`layout="wide"`)

```text
+-----------------------------------------------------------------------------------+
| [TOP HEADER BAR]  🎭 Virtual Audience Studio   | #target_channel | [● DRY-RUN]    |
|                   [ ▶ Start ]  [ ⏸ Pause ]  [ ■ Stop ]           | 14/60 msgs     |
+---------------------------------------------------+-------------------------------+
|  LEFT COLUMN (65%) — LIVE CHAT MONITOR            | RIGHT COLUMN (35%) — DECK     |
|                                                   | [ Accounts | Personas | Cost ]|
|  +---------------------------------------------+  |                               |
|  | 16:42  [Minh_Chill]: Nay chơi game gì thế?  |  |  ● Slot 1: @minh_bot  [✓]     |
|  | 16:42  ↳ @Minh_Chill                        |  |    [ Đổi / Ngắt kết nối ]     |
|  |        [Khang_Troll]: Nhìn mặt là biết sắp  |  |                               |
|  |        chết ở boss rồi haha                 |  |  ● Slot 2: @khang_bot [✓]     |
|  | 16:43  [STREAMER]: Mới vào đã trù rồi       |  |    [ Đổi / Ngắt kết nối ]     |
|  |                                             |  |                               |
|  +---------------------------------------------+  |  ○ Slot 3: Chưa kết nối       |
|  [ Quick Cue / Nhắn cho 3 bot biết tình huống ]   |    [ 🔗 Kết nối OAuth ]       |
|  [ Nhập sự kiện (vd: vừa thắng)... ] [ Gửi ]      |                               |
+---------------------------------------------------+-------------------------------+
```

### 4.3. Chi tiết từng khu vực UI
1. **Top Header Bar (Gọn trong 1 hàng):**
   - Hiển thị tên kênh mục tiêu (`#username`), badge trạng thái dạng viên thuốc (`DRY-RUN`, `LIVE - BURST`, `LIVE - RESTING`, `STOPPED`), và cụm nút điều khiển **Start / Pause / Stop** cùng kích thước (`use_container_width=True`).
2. **Cột trái (65%) — Khung Chat kiểu Twitch thật:**
   - Container cố định chiều cao (`460px`), nền `#18181B`, tự cuộn (`overflow-y: auto`), hiển thị tin nhắn mới nhất ở dưới cùng.
   - Mỗi dòng tin nhắn gồm: `HH:MM` (màu mờ) + Tên tài khoản in đậm theo màu riêng của nhân vật + nội dung 1 dòng gọn gàng.
   - Nếu là tin nhắn trả lời (Reply), hiển thị dòng phụ nhỏ phía trên `↳ Trả lời @Tên_Người_Kia` màu `#ADADB8`.
   - Tin nhắn của Streamer có badge nhỏ màu tím `STREAMER`.
   - Ngay bên dưới khung chat là ô **Quick Cue** để streamer gõ nhanh tình huống trong game (bắn thẳng vào ngữ cảnh cho 3 bot phản ứng ở lượt kế tiếp).
3. **Cột phải (35%) — Control Deck chia 3 Tabs (`st.tabs`):**
   - **Tab 1 — `Tài khoản (3)`:** 3 card ngang gọn gàng cho Slot 1, 2, 3. Mỗi card chỉ hiện: chấm màu trạng thái, `@twitch_login` (hoặc *"Chưa kết nối"*), và đúng 1 nút hành động (`Kết nối OAuth` hoặc `Ngắt kết nối`).
   - **Tab 2 — `Nhân vật & Kênh`:** Ô nhập `Target Channel Username`, `Game / Title` (tự động điền từ Twitch nếu Live), và 3 `st.expander` gọn gàng để chỉnh tên hiển thị, màu nick (`st.color_picker`), tính cách và trọng số nói của từng bot.
   - **Tab 3 — `Nhịp & Chi phí`:** Thanh tiến độ (`st.progress`) cho **Số tin nhắn (X/60)** và **Thời lượng (Y/90 phút)**, thanh trượt chỉnh nhịp Burst/Rest, và khung cảnh báo viền vàng cho checkbox **Bật Live Mode (Gửi tin thật lên Twitch)**.
4. **Phản hồi người dùng tinh gọn:** Dùng `st.toast(...)` cho mọi thông báo lưu cấu hình/start/stop; không làm nhảy bố cục trang.

---

## 5. Tiêu chí Nghiệm thu (Acceptance Criteria)

- [ ] **AC1 (Auth):** Kết nối OAuth PKCE độc lập cho 3 slot, lưu token ở `.secrets/twitch_slot_{1,2,3}.json`, tuyệt đối không có ô nhập password.
- [ ] **AC2 (Dry-Run):** Mặc định `dry_run=true` chạy mô phỏng đủ 3 nhân vật đối đáp với **0 request tới Modal và 0 tin nhắn gửi lên Twitch**.
- [ ] **AC3 (Orchestrator & Safety):** Không lặp 1 bot nói 2 lần liên tiếp; xóa sạch `<think>`; chặn `/` và `.` ở đầu dòng; chặn từ khóa trong `blocked_terms`; thực thi đúng Burst & Rest + Session Caps.
- [ ] **AC4 (UI/UX):** Giao diện nền tối Twitch Dark (`#0E0E10` / `#18181B`), bố cục 2 cột (65/35), 3 tabs gọn gàng, không dump JSON thô, không gọi mạng khi mở trang.
- [ ] **AC5 (Isolation):** Tab Chatbot gốc trong `local_app/app.py` vẫn hoạt động bình thường, không bị ảnh hưởng.