# EXECUTION PLAN: Chuyển đổi Gemma Studio (Streamlit → FastAPI + Dual-Engine Web UI)

> **Tài liệu lịch sử — lưu trữ ngày 11/12/2026.** Nội dung phản ánh thiết kế hoặc kiểm chứng tại thời điểm triển khai, không phải đặc tả hiện hành. Các yêu cầu giữ Hacker/Matrix và chuyển Hacker ↔ Pastel đã được thay thế bởi [đặc tả giao diện hiện hành](../UI_SPEC.md).

> **Quy tắc bắt buộc cho Coding Agent:**
> - Đọc kỹ cả `MIGRATION_SPEC.md` và `MIGRATION_PLAN.md` trước khi hành động.
> - **Thực hiện tuần tự TỪNG PHASE MỘT.** Kết thúc mỗi Phase, **BẮT BUỘC DỪNG LẠI**, báo cáo đầy đủ kết quả kiểm tra theo **Stop & Verify Gate**, và chờ người dùng xác nhận mới được chuyển sang Phase tiếp theo.
> - Tuyệt đối không sửa đổi logic nghiệp vụ cốt lõi (Gemma/Modal API, Virtual Audience worker, Twitch V1 bot, `.secrets/`).
> - Tuyệt đối không viết lại hoặc chỉnh sửa nội dung các file `.js` của Sakuga VFX.

---

## PHASE 0: Khảo sát Codebase & Lập Bảng Kiểm kê (Audit Only — Không sửa code)

### Mục tiêu
Hiểu chính xác cấu trúc hiện tại của dự án để đảm bảo không bỏ sót bất kỳ tính năng, nút bấm, trường cấu hình hay trạng thái nào khi bỏ Streamlit.

### Công việc chi tiết
1. Quét toàn bộ thư mục dự án, xác định:
   - Entry file Streamlit hiện tại và các file UI con.
   - Các module backend/service đã có sẵn (Gemma/Modal client, Virtual Audience worker/store, Twitch V1 worker/OAuth, file config/log).
   - Các chỗ đang phụ thuộc trực tiếp vào `st.session_state`, `st.secrets`, hoặc `st.cache_resource`.
2. Đọc `https://sakuga-vfx.vercel.app/skills/sakuga-vfx/SKILL.md` (hoặc cài qua `npx skills add finktheartist/sakuga-vfx` nếu môi trường cho phép) để nắm chính xác tên biến CSS `--sk-*` và checklist *"Wire it in"* / *"Check it"*.
3. Tạo file báo cáo ngắn `docs/MIGRATION_AUDIT.md` liệt kê:
   - Cây thư mục hiện tại.
   - Danh sách toàn bộ widget/chức năng của Sidebar + 3 Workspace (kèm hàm Python tương ứng).
   - Danh sách các biến CSS `--sk-*` thực tế từ Sakuga VFX.
   - Danh sách các điểm rủi ro cần lưu ý khi tách khỏi Streamlit.

### Stop & Verify Gate 0
- [X] Đã tạo `docs/MIGRATION_AUDIT.md` đầy đủ 3 workspace + sidebar.
- [X] Chưa sửa bất kỳ file code chạy nào của dự án.
- **→ DỪNG LẠI và báo cáo cho người dùng duyệt trước khi vào Phase 1.**

---

## PHASE 1: Tách Lõi Python & Dựng FastAPI Backend

### Mục tiêu
Xây dựng `server.py` (FastAPI) bọc trọn vẹn toàn bộ nghiệp vụ hiện có và kiểm thử hoạt động độc lập trước khi viết giao diện.

### Files tạo mới / chỉnh sửa
- `server.py` (FastAPI app + REST endpoints + SSE streaming + mount `/static`).
- `backend_adapter.py` (hoặc điều chỉnh nhẹ các module hiện có nếu cần loại bỏ import `streamlit` khỏi tầng logic).
- Cập nhật `requirements.txt` / `pyproject.toml` (thêm `fastapi`, `uvicorn[standard]` nếu chưa có; giữ nguyên file Streamlit cũ cho tới Phase 5).

### Công việc chi tiết
1. Tách mọi state dùng chung (phiên chat hiện tại, cấu hình tham số, tham chiếu worker Virtual Audience & Twitch V1) ra khỏi `st.session_state` sang một lớp service Python chuẩn (thread-safe / async-safe).
2. Cài đặt đầy đủ các endpoint theo Section 2.2 của `MIGRATION_SPEC.md` và đối chiếu với `docs/MIGRATION_AUDIT.md`:
   - GPU status / wake (mở trang không tự đánh thức GPU).
   - Chat streaming qua **SSE (`StreamingResponse` với `text/event-stream`)** + cơ chế dừng (`stop`) an toàn.
   - Virtual Audience: state, feed realtime, start/pause/stop, gửi ngữ cảnh, lưu cấu hình, OAuth 3 slot.
   - Twitch V1: state, start/stop, OAuth prepare/revoke, và toàn bộ config liên quan.
3. Cấu hình CORS / static serving trỏ tới thư mục `web/` (sẽ tạo ở Phase 2).
4. Viết một script smoke test nhanh (hoặc chạy `curl`/Python `httpx`) để kiểm tra các endpoint đọc trạng thái (`GET /api/gpu/status`, `GET /api/va/state`, `GET /api/twitch/state`) trả JSON hợp lệ 200 OK mà không đánh thức GPU hay gọi Twitch.

### Tránh bẫy thường gặp
- Không chặn event loop của FastAPI bằng các lệnh gọi mạng đồng bộ (`requests.post` / `subprocess` chạy lâu) — bọc trong `asyncio.to_thread()` hoặc dùng async generator cho SSE.
- Đảm bảo đóng trình duyệt không tự kill worker nền của Virtual Audience / Twitch V1 (giữ đúng hành vi hiện tại).

### Stop & Verify Gate 1
- [X] Chạy `uvicorn server:app --reload` thành công không lỗi import.
- [X] Các endpoint trạng thái trả JSON chuẩn, không vô tình đánh thức GPU Modal.
- [X] Endpoint chat SSE và các endpoint điều khiển worker đã nối đúng vào module Python hiện có.
- **→ DỪNG LẠI, trình bày danh sách API & kết quả test cho người dùng duyệt trước khi vào Phase 2.**

---

## PHASE 2: Khung Frontend Thuần, `AppState` & Luồng Chức năng Đầu-Cuối

### Mục tiêu
Dựng bộ khung HTML/CSS/JS sạch sẽ cho toàn bộ Sidebar + 3 Workspace, nối đủ API thật và nút chuyển `data-theme`, đảm bảo **mọi tính năng chạy đúng 100%** trước khi phủ lớp mỹ thuật GSAP và Sakuga VFX.

### Files tạo mới
- `web/index.html` — Cấu trúc HTML semantic cho Sidebar, Topbar (nút Toggle Theme), và 3 Workspace; đặt script nhỏ trong `<head>` đọc `localStorage['ui_theme']` chống nháy FOUC.
- `web/css/base.css` — Reset CSS, layout Grid/Flexbox tổng thể (Sidebar thu gọn được + Main stage), utility `.hacker-only` và `.pastel-only`.
- `web/js/state.js` — `AppState` tập trung + `ThemeManager` + helper `bindDualControl()` để đồng bộ 2 chiều giữa `.ctrl-hacker` và `.ctrl-pastel`.
- `web/js/api.js` — Wrapper `fetch` & `EventSource`/SSE reader (có hỗ trợ `AbortController` cho nút Dừng streaming).
- `web/js/workspaces/chatbot.js`, `web/js/workspaces/virtual_audience.js`, `web/js/workspaces/twitch_v1.js` — Logic điều khiển UI cho từng workspace.
- `web/js/app.js` — Khởi tạo ứng dụng, điều phối chuyển workspace và đồng bộ state.

### Công việc chi tiết
1. Xây dựng đầy đủ DOM cho cả 3 workspace theo đúng bảng kiểm kê ở Phase 0:
   - Sidebar thu gọn/mở rộng được (`<<`).
   - Tab 1 (`AI Chatbot`): Hero card, nút `Phát lại` / `Dừng`, preset pills, tham số suy luận, chỉ dẫn hệ thống, Kiểm tra/Đánh thức GPU, khung chat markdown + code highlight, 3 gợi ý mở đầu, thanh gửi tin + nút dừng stream.
   - Tab 2 (`Virtual Audience 3 AI`): Header điều khiển (`Start` / `Pause` / `Stop` + đếm tin nhắn), `LIVE CHAT MONITOR` cập nhật realtime, ô tiêm `Tình huống vừa xảy ra`, `CONTROL DECK` 3 tab (`Tài khoản (3)`, `Nhân vật & Kênh`, `Nhịp & Chi phí`) + 3 slot OAuth + `Cập nhật tài khoản` + `Lưu cấu hình`.
   - Tab 3 (`Twitch V1`): 3 thẻ metric (`Worker`, `Chế độ`, `Tài khoản`), banner trạng thái, nút `Cập nhật trạng thái` & `Dừng bot`, các section mở rộng (`1 / Kết nối tài khoản bot`, OAuth, cấu hình).
2. Cài đặt cơ chế chuyển đổi `data-theme="hacker"` ↔ `data-theme="pastel-os"` kèm lưu `localStorage`.
3. Kiểm tra toàn bộ luồng dữ liệu thật giữa trình duyệt và FastAPI (chưa cần VFX).

### Stop & Verify Gate 2
- [X] Mở `http://localhost:8000` không có lỗi JS console.
- [X] Chuyển qua lại giữa 3 workspace mượt, không mất dữ liệu đang nhập.
- [X] Chat streaming (hoặc mock/test endpoint), tải trạng thái Virtual Audience và Twitch V1 hoạt động đúng.
- [X] Bấm nút Toggle đổi được `data-theme` trên `<html>` và F5 vẫn giữ nguyên lựa chọn.
- **→ DỪNG LẠI, báo cáo kết quả cho người dùng duyệt trước khi vào Phase 3.**

---

## PHASE 3: Hoàn thiện Theme `hacker` + Hệ thống Chuyển động GSAP

### Mục tiêu
Tái hiện giao diện Hacker/Terminal sắc nét, mượt mà hơn hẳn bản Streamlit cũ và tích hợp trọn vẹn **GSAP** + **Mưa mã Matrix** chỉ hoạt động trong chế độ `hacker`.

### Files tạo mới / chỉnh sửa
- `web/vendor/gsap.min.js` (tải bản GSAP chuẩn về local hoặc dùng CDN kèm fallback).
- `web/css/theme-hacker.css` — Toàn bộ style phạm vi hóa dưới `[data-theme="hacker"]`.
- `web/js/motion-hacker-gsap.js` — `HackerMotion` (GSAP timelines + vòng đời Matrix Rain canvas).

### Công việc chi tiết
1. Hoàn thiện giao diện `hacker` cho Sidebar và cả 3 Workspace (nền tối sâu, viền mảnh xanh neon, chữ rõ tương phản, thanh cuộn gọn gàng, không vỡ layout).
2. Cài đặt `HackerMotion` với GSAP:
   - Hiệu ứng reveal stagger khi tải trang và khi đổi workspace.
   - Vòng tròn radar/terminal trong Hero Card (`GEMMA / TERMINAL STUDIO`) có thể dừng/chạy bằng 2 nút `Phát lại` / `Dừng`.
   - Hiệu ứng hiện tin nhắn chat mới mượt mà.
   - Micro-animation khi hover/click trên các control `.ctrl-hacker`.
3. Cài đặt `<canvas id="matrix-canvas">` chạy hiệu ứng Mưa mã Matrix khi bật toggle `Mưa mã Matrix` ở chế độ `hacker`.
4. Cài đặt `HackerMotion.pauseAll()` / `resumeAll()` gắn vào `ThemeManager`:
   - Khi chuyển sang `pastel-os`: dừng hoàn toàn `requestAnimationFrame` của Matrix Rain và kill các tween GSAP đang lặp.
   - Tôn trọng `window.matchMedia('(prefers-reduced-motion: reduce)')`.

### Stop & Verify Gate 3
- [X] Chế độ `hacker` hiển thị sắc nét trên cả 3 workspace và Sidebar.
- [X] Các chuyển động GSAP mượt, không giật hay reset DOM khi kéo slider / gửi chat.
- [X] Toggle `Mưa mã Matrix` bật/tắt tức thì; chuyển sang `pastel-os` sẽ dừng hẳn canvas Matrix.
- **→ DỪNG LẠI, báo cáo kết quả cho người dùng duyệt trước khi vào Phase 4.**

---

## PHASE 4: Hoàn thiện Theme `pastel-os` + Tích hợp Sakuga VFX

### Mục tiêu
Xây dựng giao diện **Retro OS / Y2K Pastel** chuẩn ảnh mẫu trên cả 3 tab & Sidebar, đồng thời tích hợp đúng chuẩn bộ **Sakuga VFX** (nguyên bản `.js`, fixed canvas tự do, đồng bộ biến `--sk-*`).

### Files tạo mới / chỉnh sửa
- `web/vendor/sakuga/` — Tải nguyên bản các file `.js` cần dùng từ `https://sakuga-vfx.vercel.app/`:
  - `button.js`, `radio.js`, `slider.js`, `tabs.js`, `input.js`, `toggle.js`, `progress.js`, `toast.js`, `tooltip.js` (và `checkbox.js` chỉ khi có checkbox trong UI).
- `web/index.html` — Nhúng các file trên bằng thẻ `<script src="/static/vendor/sakuga/....js"></script>` (KHÔNG `type="module"`).
- `web/css/theme-pastel.css` — Toàn bộ style phạm vi hóa dưới `[data-theme="pastel-os"]`, bao gồm ghi đè biến `--sk-*` của Sakuga.
- `web/js/ui-pastel-sakuga.js` — Gắn listener, đồng bộ 2 chiều với `AppState`, gọi `el.done()` cho button khi thành công, điều khiển `<sakuga-progress>` và `<sakuga-toast>`.

### Công việc chi tiết
1. **Tải & xác minh Sakuga VFX:** Tải nguyên file `.js` vào `web/vendor/sakuga/`, không chỉnh sửa nội dung file. Đọc lại danh sách biến `--sk-*` thực tế trong file để map màu Pastel OS (`#3B235A`, `#FAF6EB`, `#B892FF`, `#C7A8FF`, `#F2A2C6`, `#9EC5FE`).
2. **Xây dựng OS Window Chrome (`.os-window` & `.os-titlebar`):**
   - Titlebar dùng Flexbox (`justify-content: space-between`), tên cửa sổ bên trái, `- □ ×` sát góc phải. **Không dùng `position: absolute`**, không để đè nút `Phát lại`/`Dừng`.
   - Accordion/Expander style trực tiếp header thành titlebar `#C7A8FF`, **không vẽ 2 thanh tím chồng nhau**.
   - Nền canvas lưới tím `#B892FF`, họa tiết trang trí SVG nhẹ (`pointer-events: none; z-index: 0`), thanh 5 trái tim (`♥ ♥ ♥ ♥ ♡`) gắn ở góc dưới trái bên ngoài cửa sổ `CHAT`.
   - Vẽ lại đồ họa Hero Card ở chế độ `pastel-os` bằng nét line-art `#3B235A` gọn gàng, không mảng xám đen, không đè chữ `PREVIEW / KHÔNG GỌI GPU`.
3. **Gắn control Sakuga VFX vào lớp `.ctrl-pastel` theo Section 5.3 của `MIGRATION_SPEC.md`:**
   - Chừa tối thiểu `30px` khoảng trống phía trên `<sakuga-slider>` và `70px` trên / `110px` dưới cho `<sakuga-progress>`.
   - Không đặt `overflow: hidden` cắt ngang vùng hiệu ứng của Sakuga; đảm bảo fixed canvas của Sakuga nằm trên cùng (`pointer-events: none`).
   - Gắn `el.done()` cho `<sakuga-button>` **chỉ khi request API trả thành công** (không gọi khi lỗi).
   - Bỏ hoàn toàn thuộc tính `demo` trên `<sakuga-progress>`.
   - Gắn `<sakuga-toast>` ở góc màn hình (`position: fixed; right: 24px; bottom: 24px;`) để thông báo trạng thái thay cho alert/banner rườm rà.
   - Gắn `<sakuga-tooltip>` cho các tham số suy luận và chú thích kỹ thuật.
4. **Rà soát sạch sẽ màu lỗi:** Quét toàn bộ `theme-pastel.css` và kiểm tra cả 3 tab đảm bảo:
   - **0 hộp màu đen** (đặc biệt kiểm tra: thanh input chat, 3 thẻ OAuth trong `CONTROL DECK`, banner trạng thái dưới 3 ô metric ở `Twitch V1`).
   - **0 chi tiết màu xanh lá neon** (radio, toggle, slider, tab underline, icon).
   - **Đủ padding** cho 3 ô `Worker / Chế độ / Tài khoản` và không bị cắt chữ ở đáy Sidebar / Control Deck.
   - Font tiếng Việt sắc nét, không vỡ dấu.

### Stop & Verify Gate 4
- [X] Liệt kê chính xác vị trí đặt từng component Sakuga VFX và event listener gắn vào nó (theo đúng yêu cầu của `SKILL.md`).
- [X] Hiệu ứng Sakuga bay vượt ra khỏi viền control trên fixed canvas toàn trang, không bị cắt, màu sắc đồng bộ Pastel OS qua `--sk-*`.
- [X] Cả 3 workspace và Sidebar ở chế độ `pastel-os` không còn lỗi nền đen, xanh neon, đè nút hay 2 thanh tiêu đề chồng nhau.
- [X] Chuyển ngược về `hacker` xác nhận không bị rò rỉ bất kỳ control hay hiệu ứng Sakuga nào.
- **→ DỪNG LẠI, báo cáo chi tiết cho người dùng kiểm tra trực tiếp trước khi vào Phase 5.**

---

## PHASE 5: Kiểm thử Hồi quy Toàn diện & Dọn dẹp Streamlit

### Mục tiêu
Xác nhận toàn bộ hệ thống chạy ổn định lâu dài, tối ưu trải nghiệm và rút Streamlit ra khỏi đường chạy chính.

### Công việc chi tiết
1. **Chạy trọn bộ Checklist nghiệm thu:**
   - Test chuyển đổi `hacker` ↔ `pastel-os` giữa lúc đang có hội thoại chat, đã kéo slider `Temperature`, đang ở tab `Nhân vật & Kênh` → xác nhận mọi giá trị được giữ nguyên 100%.
   - Test F5 tải lại trang ở cả 2 theme → không nháy FOUC, giữ đúng theme.
   - Test bật `prefers-reduced-motion: reduce` trong DevTools → cả GSAP lẫn Sakuga VFX đều tự tắt chuyển động.
   - Test responsive trên các kích thước cửa sổ phổ biến (`1920x1080`, `1440x900`, `1280x720`) → không phát sinh thanh cuộn ngang, không cắt chữ ở đáy sidebar.
2. **Dọn dẹp Streamlit an toàn:**
   - Di chuyển các file chỉ phục vụ Streamlit cũ vào thư mục `legacy_streamlit/` (không xóa vĩnh viễn ngay để người dùng dễ đối chiếu nếu cần) hoặc gỡ khỏi entry point chính.
   - Cập nhật script khởi chạy (vd `run.bat` / `README.md`) dùng `uvicorn server:app --host 127.0.0.1 --port 8000`.

### Stop & Verify Gate 5 (Final Sign-off)
- [ ] 5/5 Master Verification Gates trong `MIGRATION_SPEC.md` đạt chuẩn.
- [ ] Không có lỗi trong Console trình duyệt và log terminal FastAPI.
- [ ] Người dùng có lệnh khởi chạy mới duy nhất, sạch sẽ, không còn phụ thuộc Streamlit.