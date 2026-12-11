# MIGRATION SPECIFICATION: Gemma Studio (Drop Streamlit → FastAPI + Native Web UI)

> **Tài liệu lịch sử — lưu trữ ngày 11/12/2026.** Nội dung phản ánh thiết kế hoặc kiểm chứng tại thời điểm triển khai, không phải đặc tả hiện hành. Các yêu cầu giữ Hacker/Matrix và chuyển Hacker ↔ Pastel đã được thay thế bởi [đặc tả giao diện hiện hành](../UI_SPEC.md).

## 1. Mục tiêu & Quyết định kiến trúc

Chuyển đổi toàn bộ tầng giao diện của **Gemma Studio** (gồm 3 không gian làm việc: `AI Chatbot`, `Virtual Audience (3 AI)`, `Twitch V1 · 1 tài khoản`) từ **Streamlit** sang kiến trúc **FastAPI + Vanilla HTML/CSS/JS** nhằm loại bỏ triệt để cơ chế rerun, giới hạn `iframe` và xung đột CSS của Streamlit.

### Kiến trúc đích (Target Stack)
- **Backend:** **FastAPI** (Python) + `uvicorn`, bọc trực tiếp trên toàn bộ logic Python sẵn có (Gemma/Modal client, Virtual Audience 3-AI worker, Twitch V1 bot, OAuth `.secrets/`, lưu cấu hình & lịch sử).
- **Frontend:** **HTML5 / CSS3 / Vanilla JavaScript** (phục vụ tĩnh trực tiếp qua FastAPI `StaticFiles`, không cần build step Node/Vite/React).
  - Lý do chọn Vanilla Web: tương thích 100% với thẻ `<script>` thường (không `type="module"`) của **Sakuga VFX**, toàn quyền điều khiển DOM thật cho **GSAP**, và cho phép `<canvas>` phủ toàn viewport không bị cắt bởi `iframe`.
- **Dual-Theme & Dual-Motion Engine:**
  - Chế độ **`hacker`**: Phong cách Terminal/Cyber hiện tại + hệ thống chuyển động **GSAP** + hiệu ứng **Mưa mã Matrix**.
  - Chế độ **`pastel-os`**: Phong cách Retro OS / Y2K Pastel (theo ảnh mẫu) + hệ thống control tương tác **Sakuga VFX** (Web Components thuần JS).

### Nguyên tắc bất di bất dịch (Hard Constraints)
1. **Không đập bỏ lõi nghiệp vụ Python:** Tái sử dụng toàn bộ module kết nối Gemma trên Modal, worker chạy ngầm của Virtual Audience (3 AI) và Twitch V1, định dạng file cấu hình và thư mục `.secrets/`. Chỉ tách bỏ phần phụ thuộc vào `st.session_state` hoặc `st.*`.
2. **Bảo toàn 100% chức năng hiện tại:** Mọi nút, tham số suy luận, prompt gợi ý, luồng streaming token, quản lý 3 tài khoản OAuth, tiêm ngữ cảnh (`Tình huống vừa xảy ra`), và điều khiển bot Twitch đều phải hoạt động tương đương hoặc mượt hơn bản Streamlit.
3. **Đổi Theme không mất trạng thái (Stateless Switch):** Bấm nút chuyển giữa `hacker` ↔ `pastel-os` diễn ra tức thì trên trình duyệt, không reload trang, không mất lịch sử chat, không mất text đang gõ, không reset giá trị slider hay ngắt luồng streaming/worker.
4. **Không sửa mã nguồn Sakuga VFX:** Các file `.js` tải từ `sakuga-vfx.vercel.app` phải được giữ nguyên vẹn từng dòng, không viết lại, không gộp, không chia nhỏ.

---

## 2. Kiến trúc Backend (FastAPI Wrapper)

Tách hoàn toàn logic nghiệp vụ khỏi Streamlit vào tầng `services/` (hoặc tái sử dụng trực tiếp các module hiện có nếu đã tách sẵn) và tạo file `server.py` (FastAPI) cung cấp:

### 2.1. Static Serving
- `GET /` → trả về `web/index.html`.
- Mount `/static` → phục vụ `web/` (CSS, JS, vendor GSAP, vendor Sakuga VFX).

### 2.2. Nhóm API bắt buộc (Ánh xạ theo các chức năng hiện có trong codebase)
Agent phải đối chiếu với codebase thực tế ở Phase 0 để đảm bảo không sót endpoint nào:

1. **System & Modal GPU (`AI Chatbot`)**
   - `GET /api/gpu/status` — Kiểm tra trạng thái GPU Modal (không tự động đánh thức khi mới mở trang).
   - `POST /api/gpu/wake` — Chủ động kiểm tra / đánh thức GPU Modal, trả tiến độ hoặc trạng thái sẵn sàng.
2. **AI Chatbot (`Gemma 4 31B`)**
   - `GET /api/chat/sessions` & `POST /api/chat/reset` — Quản lý phiên chat local / tạo cuộc trò chuyện mới.
   - `POST /api/chat/stream` (**SSE - Server-Sent Events**) — Nhận `message`, `history`, `system_prompt`, `params` (`temperature`, `top_p`, `repeat_penalty`, `max_tokens`) và stream từng token phản hồi về client theo thời gian thực.
   - `POST /api/chat/stop` — Ngắt luồng sinh chữ đang chạy (hoặc hỗ trợ `AbortController` từ client kết hợp hủy phía server).
3. **Virtual Audience Studio (`3 AI`)**
   - `GET /api/va/state` — Trả trạng thái worker (`stopped`/`running`/`paused`), số tin nhắn (`x/60`), danh sách 3 slot OAuth, cấu hình nhân vật/kênh/nhịp/chi phí, và local feed mới nhất.
   - `GET /api/va/feed/stream` (SSE hoặc polling nhẹ `1.5s`) — Cập nhật `LIVE CHAT MONITOR` theo thời gian thực không giật UI.
   - `POST /api/va/start`, `POST /api/va/pause`, `POST /api/va/stop` — Điều khiển worker độc lập.
   - `POST /api/va/context` — Gửi `Tình huống vừa xảy ra` (`NGỮ CẢNH CHO LƯỢT KẾ TIẾP`).
   - `POST /api/va/config` — Lưu bản nháp / cấu hình nhân vật, kênh, nhịp & chi phí.
   - `POST /api/va/oauth/connect/{slot}` & `POST /api/va/oauth/refresh` — Kết nối và cập nhật trạng thái OAuth cho 3 tài khoản.
4. **Twitch V1 (`1 tài khoản`)**
   - `GET /api/twitch/state` — Trả trạng thái `Worker`, `Chế độ`, `Tài khoản`, thông báo trạng thái và thông tin OAuth local.
   - `POST /api/twitch/start`, `POST /api/twitch/stop` — Điều khiển bot Twitch V1.
   - `POST /api/twitch/oauth/prepare`, `POST /api/twitch/oauth/revoke` — Chuẩn bị đăng nhập Twitch / Hủy đăng nhập & xóa kết nối local.
   - Các endpoint cấu hình khác của Twitch V1 đang tồn tại trong bản Streamlit (kiểm kê đầy đủ ở Phase 0).

---

## 3. Kiến trúc Dual-Theme & Dual-Motion (GSAP vs. Sakuga VFX)

### 3.1. Quản lý State tập trung (`AppState`)
- Tạo một nguồn dữ liệu duy nhất `window.AppState` ở frontend (`web/js/state.js`) lưu:
  - `theme`: `'hacker'` | `'pastel-os'` (lưu vào `localStorage['ui_theme']`, đọc ngay trong `<head>` để chống nháy FOUC).
  - `workspace`: `'chatbot'` | `'virtual-audience'` | `'twitch-v1'`.
  - `matrixRain`: boolean (chỉ có hiệu lực ở `hacker`).
  - Toàn bộ trạng thái form/slider/tab/input của cả 3 workspace.
- Root attribute gắn trên `<html>`: `<html data-theme="hacker">` hoặc `<html data-theme="pastel-os">`.

### 3.2. Cách ly tuyệt đối 2 hệ thống hiệu ứng (Zero Leakage)
Vì **Sakuga VFX** tự vẽ hiệu ứng anime lên fixed `<canvas>` (và không được phép sửa mã nguồn `.js`), còn **Hacker** dùng **GSAP** sắc lạnh, bắt buộc áp dụng mô hình **Dual-Control Binding**:

- **Lớp `.hacker-only` / `.ctrl-hacker`:** Hiển thị khi `data-theme="hacker"`; ẩn hoàn toàn (`display: none`) khi sang `pastel-os`. Chứa các control HTML chuẩn (button, slider, radio, toggle, tabs, input) được tạo hoạt ảnh bằng **GSAP** và canvas **Mưa mã Matrix**.
- **Lớp `.pastel-only` / `.ctrl-pastel`:** Hiển thị khi `data-theme="pastel-os"`; ẩn hoàn toàn (`display: none`) khi ở `hacker`. Chứa các thành phần **Sakuga VFX** (`<sakuga-button>`, `<sakuga-slider>`, `<sakuga-radio>`, `<sakuga-toggle>`, `<sakuga-tabs>`, `<sakuga-input>`, `<sakuga-progress>`, `<sakuga-toast>`, `<sakuga-tooltip>`) và chi tiết trang trí OS cổ điển (nút `- □ ×`, thanh 5 trái tim, họa tiết nền).
- **Đồng bộ 2 chiều qua `bindDualControl()`:** Cả `.ctrl-hacker` và `.ctrl-pastel` của cùng một chức năng đều đọc/ghi chung vào `AppState` và gọi chung một handler hành động. Khi người dùng đổi theme giữa chừng, helper tự đồng bộ lại giá trị lên control của theme mới (set `.value` / `.checked` / `.selected` bằng code để không kích hoạt animation thừa).
- **Vòng đời Motion Engine (`MotionManager`):**
  - Khi bật `hacker`: Khởi chạy timeline GSAP (reveal trang, chuyển workspace, vòng radar Hero, Matrix Rain nếu đang bật).
  - Khi bật `pastel-os`: Gọi `gsap.killTweensOf(...)` và dừng `requestAnimationFrame` của Matrix Rain ngay lập tức để giải phóng CPU/GPU cho canvas của Sakuga VFX.

---

## 4. Hệ thống thiết kế cho chế độ `hacker` (GSAP Motion)

- **Thẩm mỹ:** Giữ đúng tinh thần giao diện Hacker gốc của Gemma Studio: nền tối sâu (`#070B0E` / `#0D1318`), bề mặt thẻ `#11181F`, viền mảnh `rgba(132, 255, 87, 0.18)`, màu nhấn xanh lá neon (`#9EFF4D` / `#4ADE80`), typography monospace sắc nét (`JetBrains Mono`).
- **Tích hợp GSAP (`gsap.min.js`):**
  1. **Workspace Transition:** Khi chuyển giữa `AI Chatbot`, `Virtual Audience`, `Twitch V1`, dùng `gsap.fromTo()` trượt nhẹ `y: 12 → 0` kết hợp `autoAlpha: 0 → 1` (`duration: 0.28`, `ease: "power2.out"`, `stagger: 0.04`).
  2. **Hero Cyber Ring (`GEMMA / TERMINAL STUDIO`):** Vòng tròn radar SVG/CSS xoay chậm đều (`repeat: -1`, `ease: "none"`), có thể tạm dừng/phát lại bằng đúng 2 nút `Phát lại` / `Dừng`.
  3. **Chat Message Reveal:** Tin nhắn mới xuất hiện mượt bằng GSAP (`y: 8 → 0`, `opacity: 0 → 1`, `duration: 0.2`) không làm nhảy thanh cuộn.
  4. **Micro-interactions:** Hover/click trên các nút chính có hiệu ứng scale/glow nhẹ qua GSAP.
  5. **Matrix Rain:** Chạy trên `<canvas id="matrix-canvas">` độc lập ở lớp nền (`z-index: 0`, `pointer-events: none`), bật/tắt mượt theo toggle `Mưa mã Matrix`, tự dừng hoàn toàn khi sang `pastel-os` hoặc khi `prefers-reduced-motion: reduce`.

---

## 5. Hệ thống thiết kế cho chế độ `pastel-os` (Retro OS + Sakuga VFX)

### 5.1. Bảng màu & Hình khối (Design Tokens)
**Cấm tuyệt đối** màu đen thuần (`#000000`), hộp nền tối (`#0...`, `#1...`, `#2...`) hoặc xanh lá neon ở chế độ này.

| Token | Giá trị | Vai trò |
| :--- | :--- | :--- |
| `--bg-canvas` | `#B892FF` | Nền tổng thể phủ lưới ô vuông `24px x 24px` (`rgba(255,255,255,0.35)`) |
| `--bg-sidebar` | `#EFE6FF` | Nền Sidebar bên trái (viền phải `2px solid #3B235A`) |
| `--bg-window` | `#FAF6EB` | Nền bên trong mọi cửa sổ OS, thẻ OAuth, banner trạng thái |
| `--bg-titlebar` | `#C7A8FF` | Nền thanh tiêu đề cửa sổ |
| `--bg-surface-alt` | `#EFE6FF` | Nền thẻ phụ (OAuth card, tin nhắn user, banner trạng thái Twitch) |
| `--bg-input` | `#D7C4FA` | Nền ô nhập liệu chính |
| `--ink-primary` | `#3B235A` | Toàn bộ chữ chính, viền `2px`, icon, bóng đổ cứng |
| `--ink-muted` | `#6E5494` | Chữ phụ, chú thích, timestamp, placeholder |
| `--accent-pink` | `#F2A2C6` | Điểm nhấn phụ (highlight chữ, trái tim, nút active) |
| `--accent-blue` | `#9EC5FE` | Điểm nhấn xanh pastel (thanh progress, badge phụ) |
| `--status-error` | `#E85D75` | Trạng thái lỗi / dừng (tông pastel đậm) |

### 5.2. Quy chuẩn Cửa sổ OS (Khắc phục toàn bộ lỗi bản Streamlit cũ)
- **Window Shell (`.os-window`):**
  - `background: var(--bg-window); border: 2px solid var(--ink-primary); border-radius: 8px; box-shadow: 4px 4px 0px var(--ink-primary);`
  - **Cấm đặt `overflow: hidden` lên các wrapper bọc control Sakuga** nếu làm cắt hiệu ứng; chỉ bo góc ở phần tử titlebar (`border-radius: 6px 6px 0 0`) và body.
- **Titlebar (`.os-titlebar`):**
  - **Bắt buộc dùng Flexbox bình thường** (`display: flex; justify-content: space-between; align-items: center; width: 100%;`), **tuyệt đối không dùng `position: absolute`** để tránh đè lên các nút bên trong (như lỗi nút `Phát lại` / `Dừng` trước đây).
  - Bên trái: Nhãn pill nền kem (`CHAT`, `GEMMA STUDIO`, `CONTROL DECK`...).
  - Bên phải: Cụm nút trang trí `- □ ×` nằm sát mép phải.
  - **Không bao giờ tạo 2 thanh tiêu đề tím chồng lên nhau** ở các mục thu gọn/mở rộng (accordion).
- **Khung `CHAT`:** Toàn bộ vùng hội thoại, gợi ý và thanh nhập liệu nằm gọn trong 1 cửa sổ `CHAT` nền kem `#FAF6EB` (không có hộp đen bọc input). Dưới góc trái bên ngoài/viền đáy cửa sổ `CHAT` gắn badge 5 trái tim (`♥ ♥ ♥ ♥ ♡`) chỉ hiện ở `pastel-os`.
- **Hero Graphic (`GEMMA / TERMINAL STUDIO`):** Ở `pastel-os`, vẽ minh họa dạng line-art sắc nét màu `#3B235A` trên nền `#EFE6FF` / `#FAF6EB`, khoảng cách rõ ràng không đè chữ `PREVIEW / KHÔNG GỌI GPU`.
- **Typography tiếng Việt:** Dùng `'JetBrains Mono'` / `'Space Mono'` kết hợp `'Be Vietnam Pro'` (kèm fallback hệ thống) để hiển thị dấu tiếng Việt sắc nét, không lỗi font.

### 5.3. Tích hợp Sakuga VFX (Chỉ chạy ở chế độ `pastel-os`)
Trước khi tích hợp, agent phải đọc skill tại `https://sakuga-vfx.vercel.app/skills/sakuga-vfx/SKILL.md` (hoặc cài bằng `npx skills add finktheartist/sakuga-vfx` nếu môi trường cho phép) và tuân thủ mục **"Wire it in"** & **"Check it"**.

- **Thư mục lưu file nguyên bản:** `web/vendor/sakuga/` (tải nguyên file `.js`, không chỉnh sửa, load bằng `<script src="/static/vendor/sakuga/....js"></script>`, KHÔNG dùng `type="module"`).
- **Ánh xạ Component thực tế (chỉ tải & dùng các component có công năng thật; bỏ qua `rating.js` vì app không có chấm điểm sao):**

| File `.js` (`https://sakuga-vfx.vercel.app/...`) | Tag HTML | Vị trí sử dụng trong `pastel-os` | Ràng buộc & Lưu ý bắt buộc |
| :--- | :--- | :--- | :--- |
| `button/button.js` → `button.js` | `<sakuga-button>` / `variant="secondary"` | Các nút hành động chính (`+ Cuộc trò chuyện mới`, `Kiểm tra / Đánh thức GPU`, `Gửi`, `Start`, `Lưu cấu hình`, `Kết nối OAuth`) và nút phụ (`variant="secondary"` cho `Pause`, `Stop`, `Dừng bot`, `Hủy đăng nhập`, `Phát lại`, `Dừng`). | Nghe `click`. **Chỉ gọi `el.done()` khi API trả về thành công**; không gọi khi thất bại. |
| `radio/radio.js` → `radio.js` | `<sakuga-radio>` | Bộ chọn `Không gian làm việc` ở Sidebar (`AI Chatbot`, `Virtual Audience (3 AI)`, `Twitch V1`). | Dùng `<option>` bên trong, nghe `change`, đọc `el.value`. |
| `slider/slider.js` → `slider.js` | `<sakuga-slider>` | 4 thanh tham số suy luận (`Temperature`, `Top-P`, `Repeat Penalty`, `Max Output Tokens`) ở Sidebar. | Chỉnh `--sk-slider-width` vừa khít sidebar (vd `100%` hoặc `210px`), **bắt buộc chừa tối thiểu `30px` margin-top** cho value bubble. Nghe `input` & `change`, set `min`, `max`, `step`, `unit=""`. |
| `tabs/tabs.js` → `tabs.js` | `<sakuga-tabs>` | Thanh chuyển tab trong `CONTROL DECK` của Virtual Audience (`Tài khoản (3)`, `Nhân vật & Kênh`, `Nhịp & Chi phí`). | Nghe `change` (`e.detail.value`), tự ẩn/hiện panel tương ứng. |
| `input/input.js` → `input.js` | `<sakuga-input>` | Ô nhập ngắn (`Tình huống vừa xảy ra`, tên kênh Twitch, ô config text ngắn). *(Lưu ý: ô chat đa dòng lớn có thể dùng `<textarea>` phong cách Pastel OS hoặc `<sakuga-input>` với `--sk-input-width: 100%` tùy trải nghiệm Enter gửi tin)*. | Set `--sk-input-width` linh hoạt theo container, nghe `input` & `change`. |
| `toggle/toggle.js` → `toggle.js` | `<sakuga-toggle>` | Các công tắc bật/tắt cấu hình (ví dụ: chế độ Dry-run / Live, bật/tắt Streaming hoặc tùy chọn bot nếu có trong codebase). | Đặt `label` rõ ràng, giữ đủ margin xung quanh cho hiệu ứng splash. |
| `checkbox/checkbox.js` → `checkbox.js` | `<sakuga-checkbox>` | Các tùy chọn tick (nếu có trong cấu hình nhân vật / Twitch V1). Chỉ tải nếu codebase thực sự có checkbox. | Nghe `change`, đọc `el.checked`. |
| `progress/progress.js` → `progress.js` | `<sakuga-progress>` | Hiển thị tiến trình thực tế khi `Đánh thức GPU Modal` hoặc khi khởi động worker/tải model. | Gọi `el.set(n)` (0→1) theo trạng thái thật, nghe `"sakuga:done"`, `el.reset()`. **Cấm để thuộc tính `demo`**. Chừa `70px` phía trên và `~110px` phía dưới (chỉ mở modal/panel progress khi đang chạy tác vụ). |
| `toast/toast.js` → `toast.js` | `<sakuga-toast>` | Thông báo toàn cục (`Đã lưu cấu hình`, `GPU sẵn sàng`, `Đã kết nối OAuth`, báo lỗi API). | Đặt `position: fixed; right: 24px; bottom: 24px; z-index: 9999;`. Gọi `el.show("...")`. |
| `tooltip/tooltip.js` → `tooltip.js` | `<sakuga-tooltip>` | Giải thích gọn các thông số (`Temperature`, `Top-P`, `Repeat Penalty`, `Modal Compute`, `Dry-run`) thay cho các đoạn chữ chú thích dài bị cắt ở sidebar cũ. | Dùng thuộc tính `text="..."` và `label="..."`. |

- **Đồng bộ màu `--sk-*` cho `pastel-os`:**
  - Agent phải kiểm tra danh sách biến `--sk-*` thực tế được định nghĩa trong `SKILL.md` / các file `.js` đã tải về, sau đó ghi đè chúng trong `[data-theme="pastel-os"]` bằng đúng bảng màu Pastel OS (`#3B235A` cho ink/viền, `#FAF6EB` cho nền bề mặt, `#B892FF` / `#F2A2C6` / `#9EC5FE` cho màu nhấn & hiệu ứng).

---

## 6. Nút chuyển đổi Theme (Theme Toggle)

- Đặt cố định ở thanh trên cùng (top bar) để bấm được ở cả 3 workspace:
  - Ở `hacker`: Style nút terminal sắc gọn (`[ THEME: HACKER ] → PASTEL OS`).
  - Ở `pastel-os`: Style pill nền kem `#FAF6EB`, viền `2px solid #3B235A`, bóng cứng `2px 2px 0 #3B235A` (`✦ PASTEL OS / >_ HACKER`).
- Bấm nút chỉ gọi `ThemeManager.toggle()` → đổi `data-theme`, lưu `localStorage`, bật/tắt GSAP & Matrix Rain, đồng bộ `AppState` vào bộ control đích.

---

## 7. Tiêu chí nghiệm thu tổng thể (Master Verification Gates)

1. **Zero Streamlit Runtime:** Ứng dụng khởi chạy hoàn toàn bằng FastAPI (`uvicorn server:app`), không còn import hay chạy `streamlit run`.
2. **Feature Parity 100%:** Cả 3 workspace (`AI Chatbot`, `Virtual Audience 3 AI`, `Twitch V1`) chạy trơn tru mọi luồng thật (streaming Gemma, GPU status/wake, 3-AI worker start/pause/stop + context injection + OAuth, Twitch V1 bot control).
3. **Hacker + GSAP Integrity:** Chế độ `hacker` mượt, hiệu ứng GSAP hoạt động ổn định không bị reset DOM, Matrix Rain bật/tắt êm và dừng hẳn khi chuyển sang `pastel-os`.
4. **Pastel OS + Sakuga Fidelity:**
   - Không còn bất kỳ hộp màu đen hay màu xanh lá neon nào sót lại trên cả 3 tab và Sidebar.
   - Không có nút bị thanh tiêu đề đè, không có 2 thanh tiêu đề chồng nhau, không có chữ bị cắt cụt.
   - Toàn bộ file Sakuga `.js` nguyên bản, load qua `<script>` thường, hiệu ứng bay tự do trên fixed canvas toàn trang không bị cắt bởi container, và có màu sắc khớp `--sk-*` Pastel OS.
5. **Stateless Switch & Accessibility:** Đổi theme giữa lúc đang chat hoặc kéo slider không mất dữ liệu; bật `prefers-reduced-motion` sẽ tắt cả animation GSAP lẫn hiệu ứng Sakuga VFX.