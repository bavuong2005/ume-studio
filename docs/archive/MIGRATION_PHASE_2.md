# MIGRATION — Phase 2 / Stop & Verify Gate 2

> **Tài liệu lịch sử — lưu trữ ngày 11/12/2026.** Nội dung phản ánh thiết kế hoặc kiểm chứng tại thời điểm triển khai, không phải đặc tả hiện hành. Các yêu cầu giữ Hacker/Matrix và chuyển Hacker ↔ Pastel đã được thay thế bởi [đặc tả giao diện hiện hành](../UI_SPEC.md).

Ngày: 2026-12-08. Frontend thuần đã nối FastAPI. **Dừng trước Phase 3.**

## Files

- `web/index.html`: Sidebar thu gọn, Topbar, 3 workspace semantic, script theme trong head chống FOUC.
- `web/css/base.css`: layout responsive, màu nền cơ bản để phân biệt theme, focus/hidden và utility hacker-only/pastel-only. Chưa phải thiết kế hacker/pastel hoàn thiện.
- `web/js/state.js`: window.AppState, State.get/set, bindDualControl đồng bộ properties không dispatch input giả, ThemeManager, helpers DOM an toàn.
- `web/js/api.js`: fetch cùng origin, lỗi API, POST SSE reader UTF-8 và AbortController.
- `web/js/workspaces/chatbot.js`: inference sliders/system prompt, GPU status/wake, reset/session, gợi ý editable, chat Enter/Shift+Enter, SSE/stop, markdown cơ bản và tô màu fenced code.
- `web/js/workspaces/virtual_audience.js`: 3 Control Deck tabs, 3 OAuth slots, cấu hình nhân vật/kênh/cost, giới hạn min/max, tiến trình, feed polling 1.5s, start/pause/resume/stop, quick cue/save.
- `web/js/workspaces/twitch_v1.js`: metrics/status, OAuth links/prepare/revoke, đầy đủ config, dry-run/live ack, start/stop, offline preview và stats/events.
- `web/js/app.js`: điều phối workspace, init và sidebar. DOM giữ nguyên khi đổi workspace/theme.
- `tests/migration_browser_app.py`, `tests/verify_migration_phase2.py`: fixture FastAPI cô lập và kiểm chứng Chromium. Không sửa lõi Python, config thật hoặc secrets. Không thêm GSAP/Sakuga/Matrix canvas, không bước sang Phase 3/4.

## Kiểm chứng

Chạy `.venv/Scripts/python.exe tests/verify_migration_phase2.py`: **PASS**, 7 nhóm kiểm tra:

1. Giữ chat draft, VA game draft, Twitch persona draft và Control Deck tab khi đổi workspace/theme.
2. Browser fetch → API FastAPI thật → client LLM giả → SSE token/done; đổi theme trong lúc stream vẫn hoàn tất; markdown bold/fenced Python hiển thị có highlight.
3. Stop/Abort không lưu response dở dang.
4. Feed local render an toàn bằng textContent (script trong tin nhắn không chạy); lưu VA draft, Start/Cue/Pause/Resume/Stop qua API thật.
5. Lưu Twitch config và preview offline qua API thật, dùng config trong thư mục tạm.
6. Theme toggle thay html[data-theme], F5 vẫn giữ lựa chọn localStorage ui_theme.
7. Sidebar thu gọn/mở; cả 3 workspace không cuộn ngang ở 1440px và 390px.

Không có pageerror hoặc console.error. Hồi quy `tests/test_migration_backend.py`: **7 PASS**; py_compile backend thành công.

Artifacts: `artifacts/migration-phase2/results.json`, `server.log`, `width-1440.png`, `width-390.png`. Đã mở ảnh desktop để kiểm tra layout. Browser test dùng cổng loopback trống; không cần chiếm cổng 8000. Server test đã dừng.

## Giới hạn / phần chưa kiểm chứng thật

- Test dùng Chromium thật và FastAPI thật, nhưng GPU/worker/Twitch được thay bằng fixture; không gửi chat Twitch, không đánh thức GPU, không thực hiện đăng nhập OAuth thật. OAuth UI đã nối endpoint và validate URL id.twitch.tv trước khi hiện link; dispatch backend được kiểm thử ở Phase 1.
- Markdown hỗ trợ headings, bullet text, bold, inline code, fenced code và highlight từ khóa/chuỗi/comment; không phải trình Markdown đầy đủ (ví dụ bảng/liên kết chưa parse). Không chèn HTML từ model/feed.
- Theme chỉ có palette/layout nền tảng. Hero replay/stop, Matrix toggle và preset giữ state; chuyển động GSAP/Matrix thuộc Phase 3. Sakuga và OS window chrome thuộc Phase 4. Các nút không giả gọi GPU cho preview.
- Form drafts/tab/workspace giữ trong AppState khi điều hướng hoặc đổi theme. F5 chỉ cam kết giữ theme, chat đã commit được lấy lại từ phiên backend; draft form chưa Save không lưu ra localStorage.
- Progress VA là dữ liệu thật của worker; GPU wake dùng trạng thái chờ và kết quả API, không tạo tiến độ phần trăm giả.
- Stop chat vẫn tuân theo giới hạn cooperative của Phase 1. Nếu reload trình duyệt giữa stream, UI chưa có cơ chế gắn lại luồng đang chạy.
- Live consent không persist và được reset khi rời workspace/Start/Save; theme switch không xóa form.

## Stop & Verify Gate 2

- [x] Trang được FastAPI phục vụ, không lỗi JS console trong kiểm thử browser.
- [x] Chuyển 3 workspace không mất dữ liệu đang nhập.
- [x] Chat SSE (client giả), VA và Twitch state/control hoạt động qua API.
- [x] Toggle đổi data-theme và F5 giữ lựa chọn.
- **DỪNG tại Gate 2, chờ người dùng duyệt trước Phase 3.**

Chạy bản thật:

```powershell
.\.venv\Scripts\python.exe -m uvicorn server:app --reload --host 127.0.0.1 --port 8000
```

Mở `http://localhost:8000` hoặc `http://127.0.0.1:8000` (dùng cùng hostname trong suốt phiên để giữ cookie).
