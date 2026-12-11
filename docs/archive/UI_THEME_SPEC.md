# UI Theme Specification: Dual-Theme System (Hacker & Pastel Retro OS)

> **Tài liệu lịch sử — lưu trữ ngày 11/12/2026.** Nội dung phản ánh thiết kế hoặc kiểm chứng tại thời điểm triển khai, không phải đặc tả hiện hành. Các yêu cầu giữ Hacker/Matrix và chuyển Hacker ↔ Pastel đã được thay thế bởi [đặc tả giao diện hiện hành](../UI_SPEC.md).

## 1. Mục tiêu & Phạm vi
Thêm chế độ giao diện mới mang phong cách **Retro OS / Y2K Pastel (`pastel-os`)** (dựa trên ảnh tham khảo) song song với giao diện **Hacker/Terminal hiện tại (`hacker`)**, cho phép người dùng chuyển đổi tức thì qua một nút bấm mà không làm tải lại trang hay gián đoạn kết nối.

### Nguyên tắc bất di bất dịch (Hard Constraints)
- **Bảo toàn 100% UI cũ:** Khi ở chế độ `hacker`, giao diện, bố cục, màu sắc và hiệu ứng phải giữ nguyên hoàn toàn như trước khi chỉnh sửa (zero visual regression).
- **Bảo toàn 100% logic nghiệp vụ:** Không sửa đổi logic gọi LLM (Gemma), kết nối Twitch/bot, WebSocket, state management hay backend API. Chỉ thay đổi tầng trình bày (CSS, layout wrapper, và UI state cho theme).
- **Chuyển đổi không mất trạng thái (Stateless Switch):** Đổi theme giữa chừng không được xóa lịch sử chat, không mất nội dung đang gõ dở trong ô input, và không ngắt luồng streaming/bot đang chạy.

---

## 2. Kiến trúc Theme & Cơ chế chuyển đổi

### 2.1. Quản lý trạng thái (Theme State)
- **Root Attribute:** Gắn thuộc tính `data-theme="hacker"` hoặc `data-theme="pastel-os"` lên thẻ `<html>` (hoặc root container cao nhất).
- **Mặc định (Default):** `hacker` (nếu người dùng chưa từng chọn trước đó).
- **Lưu trữ (Persistence):** Lưu lựa chọn vào `localStorage` với key `ui_theme`. Đọc lại giá trị này sớm nhất có thể khi khởi tạo app để tránh nháy giao diện (FOUC).

### 2.2. Cách ly CSS & Thành phần trang trí (Isolation & Chrome)
- **Tách biến CSS (Semantic Tokens):** Toàn bộ style của `pastel-os` phải được phạm vi hóa (scoped) chặt chẽ dưới selector `[data-theme="pastel-os"]`. Tuyệt đối không ghi đè global CSS gây rò rỉ sang chế độ `hacker`.
- **Không nhân đôi Component chức năng:** Dùng chung một bộ component chức năng (Chat, Controls, Logs, Status) cho cả hai theme.
- **Ẩn/hiện chi tiết đặc thù bằng utility class:**
  - `.pastel-only`: Mặc định `display: none`; chỉ hiển thị khi `[data-theme="pastel-os"]` đang bật. Dùng cho các thành phần trang trí đặc trưng của hệ điều hành cổ điển (thanh tiêu đề cửa sổ, nút `- □ ×`, dãy trái tim, họa tiết lưới/ngôi sao/thư mục).
  - `.hacker-only`: Hiển thị ở chế độ `hacker`, ẩn (`display: none`) khi sang `pastel-os` (ví dụ: hiệu ứng scanline, viền terminal ASCII, con trỏ nhấp nháy kiểu CLI).

### 2.3. Nút chuyển đổi (Theme Toggle Control)
- **Vị trí:** Đặt ở vị trí cố định, dễ thấy và luôn truy cập được (ví dụ: thanh header/toolbar trên cùng).
- **Hành vi:** Click để toggle trực tiếp giữa `hacker` ↔ `pastel-os`.
- **Hiển thị thích ứng:**
  - Ở chế độ `hacker`: Mang style đồng bộ với UI hacker hiện tại (ví dụ badge/button kiểu `[ THEME: HACKER ]` hoặc `[ > PASTEL_OS ]`).
  - Ở chế độ `pastel-os`: Nút bấm dạng pill có viền đậm `#3B235A`, bóng đổ cứng và hiệu ứng nhấn lún (ví dụ `✦ PASTEL OS` / `>_ HACKER`).

---

## 3. Hệ thống thiết kế cho chế độ `pastel-os` (Design Tokens)

Lấy cảm hứng từ giao diện cửa sổ OS cổ điển (Windows 95/98) phối bảng màu tím pastel và kem nhạt.

### 3.1. Bảng màu (Color Palette)
Cấm sử dụng màu đen thuần (`#000000`) hoặc xanh lá neon trong chế độ này.

| Token | Giá trị đề xuất | Vai trò |
| :--- | :--- | :--- |
| `--bg-canvas` | `#B892FF` | Nền tổng thể (phủ lưới ô vuông trắng mờ) |
| `--bg-grid-line` | `rgba(255, 255, 255, 0.35)` | Đường kẻ lưới nền (kích thước ô `24px x 24px`) |
| `--bg-window` | `#FAF6EB` | Nền chính bên trong các cửa sổ (kem nhạt dịu mắt) |
| `--bg-titlebar` | `#C7A8FF` | Nền thanh tiêu đề cửa sổ & nút trạng thái active |
| `--bg-input` | `#D7C4FA` | Nền ô nhập liệu / thanh input / nút phụ |
| `--bg-surface-alt` | `#EFE6FF` | Nền phụ (tin nhắn người dùng, hover state) |
| `--ink-primary` | `#3B235A` | Toàn bộ viền (border), chữ chính, icon, và bóng đổ |
| `--ink-muted` | `#6E5494` | Chữ phụ, timestamp, placeholder |
| `--accent-pink` | `#F2A2C6` | Điểm nhấn (trái tim, đầu thanh loading, badge) |
| `--accent-blue` | `#9EC5FE` | Điểm nhấn phụ (cuối thanh loading gradient) |
| `--status-error` | `#E85D75` | Icon cảnh báo / trạng thái lỗi (giữ tông pastel đậm) |

### 3.2. Hình khối, Viền & Bóng đổ (Geometry & Elevation)
- **Viền (Border):** `2px solid var(--ink-primary)` cho mọi cửa sổ, nút bấm, ô input và thanh cuộn.
- **Bo góc (Border Radius):**
  - Cửa sổ / Panel chính: `8px`
  - Nút hành động (`Send`, `Open`, `Close`, Toggle) & nhãn tiêu đề (`CHAT`): `9999px` (dạng pill)
  - Các nút điều khiển cửa sổ (`-`, `□`, `×`) & ô loading: `2px`–`4px`
- **Bóng đổ cứng (Hard Drop Shadow - không blur):**
  - Cửa sổ chính: `box-shadow: 4px 4px 0px #3B235A;`
  - Nút bấm / Input / Hộp thoại phụ: `box-shadow: 2px 2px 0px #3B235A;`
- **Tương tác nhấn nút (Tactile Press):**
  - `:hover`: Chuyển nền sang sắc độ sáng/đậm hơn nhẹ (`#E7D8FF` hoặc `#F2A2C6`).
  - `:active`: Dịch chuyển vật lý `transform: translate(2px, 2px); box-shadow: 0px 0px 0px #3B235A;`.

### 3.3. Kiểu chữ (Typography — Hỗ trợ chuẩn tiếng Việt)
- **Tiêu đề cửa sổ & nhãn tiếng Anh/ASCII (`CHAT`, `Select`, `Loading...`, `ERROR`, `LIVE`):** Dùng font pixel hoặc monospace đậm nét (ưu tiên `'Space Mono'`, `'JetBrains Mono'`, hoặc `'Silkscreen'` chỉ cho chữ không dấu).
- **Nội dung chat, input và nhãn tiếng Việt:** **Bắt buộc** dùng font hỗ trợ đầy đủ dấu tiếng Việt để tránh lỗi hiển thị chữ (khuyên dùng `'JetBrains Mono'`, `'Space Mono'`, hoặc `'Be Vietnam Pro'` / `'Chakra Petch'` kết hợp monospace).
- **Độ tương phản:** Chữ nội dung `#3B235A` trên nền `#FAF6EB` đảm bảo độ đọc rõ ràng khi dùng lâu hoặc chiếu qua stream.

### 3.4. Nền Canvas & Thanh cuộn (Background & Scrollbars)
- **Nền Canvas:** Dùng CSS `linear-gradient` lặp lại để tạo lưới ô vuông trên nền `#B892FF`. Có thể thêm các họa tiết SVG nhẹ (trái tim nhỏ, ngôi sao 4 cánh, chấm bi halftone) đặt ở tầng nền (`pointer-events: none; z-index: 0`) để không cản trở thao tác chuột.
- **Thanh cuộn (Custom Scrollbar):** Trong chế độ `pastel-os`, tùy biến thanh cuộn mang nét retro: rãnh nền `#EFE6FF`, thanh kéo màu `#C7A8FF` viền `2px solid #3B235A`.

---

## 4. Ánh xạ thành phần giao diện (Component Mapping)

Agent cần kiểm tra các khu vực chức năng hiện có trong codebase và bọc/áp dụng skin `pastel-os` theo cấu trúc sau:

1. **Khung cửa sổ chuẩn (OS Window Shell):**
   - Mọi panel lớn trong chế độ `pastel-os` được hiển thị như một cửa sổ có thanh tiêu đề màu tím nhạt (`--bg-titlebar`), viền ngăn cách dưới `2px solid #3B235A`.
   - Góc trái thanh tiêu đề: Nhãn dạng pill màu kem (`CHAT`, `SELECT`, `SYSTEM`, `LIVE`...).
   - Góc phải thanh tiêu đề: 3 biểu tượng trang trí `[ - ] [ □ ] [ × ]` (class `.pastel-only`).

2. **Khu vực Chat (Gemma Chatbot / Twitch Chat):**
   - Hiển thị dưới dạng cửa sổ `CHAT` lớn, nền kem `#FAF6EB`.
   - Tin nhắn được phân biệt rõ vai trò (User / Gemma Bot / Twitch Viewer) bằng thẻ màu nhẹ (`#EFE6FF` / `#FFFFFF`) viền mảnh hoặc nhãn tên màu `#3B235A` in đậm.
   - Đáy cửa sổ chứa ô nhập liệu bo tròn (pill) nền `#D7C4FA` đi kèm nút gửi nền kem chữ đậm có hiệu ứng nhấn lún.
   - Tùy chọn trang trí `.pastel-only`: Thanh 5 trái tim nhỏ (`♥ ♥ ♥ ♥ ♡`) gắn ở góc dưới bên trái khung chat.

3. **Bảng điều khiển / Cấu hình (Bot Controls, Account/Mode Switcher):**
   - Hiển thị dưới dạng cửa sổ `Select` gọn gàng.
   - Các nút chuyển chế độ, bật/tắt bot hoặc chọn tài khoản Twitch thiết kế dạng nút pill xếp dọc/ngang; mục đang chọn (active) nổi bật bằng nền `#B58DFF` chữ đậm.

4. **Trạng thái xử lý / Model Inference / Kết nối:**
   - Khi model đang phản hồi hoặc hệ thống đang tải, hiển thị cửa sổ/thanh `Loading...` chứa thanh tiến trình dạng các ô chữ nhật phân đoạn (segmented blocks, chia ~16–20 ô) chạy dải màu gradient từ hồng (`#F2A2C6`) sang tím (`#B892FF`) và xanh pastel (`#9EC5FE`).

5. **Khu vực Log / Cảnh báo / Lỗi:**
   - Thay vì khung terminal đen, hiển thị như hộp thoại `ERROR` / `LOG` nền kem với icon chữ `×` trong vòng tròn (hoặc icon thông báo retro).

6. **Khung Video / Stream Preview (nếu có trong hệ thống):**
   - Bọc trong cửa sổ tiêu đề `LIVE`, giữ nguyên vùng hiển thị nội dung/canvas bên trong không bị che khuất bởi chi tiết trang trí.

---

## 5. Ràng buộc kỹ thuật & An toàn
- Không cài đặt thêm thư viện UI nặng (như MUI, AntD...) nếu dự án chưa dùng. Ưu tiên CSS thuần / CSS Variables hoặc cấu hình mở rộng trên Tailwind/CSS hiện có của dự án.
- Nếu tải Google Fonts, cung cấp đầy đủ fallback font hệ thống để app vẫn hiển thị đẹp khi chạy offline/local.
- Mọi chi tiết trang trí `.pastel-only` phải có `pointer-events: none` (trừ nút tương tác thực sự) và không làm phát sinh thanh cuộn ngang (`overflow-x: hidden` hợp lý trên nền canvas).

---

## 6. Tiêu chí nghiệm thu (Verification Gates)

Hoàn thành chỉ khi đạt toàn bộ các mục sau:
- [ ] **Gate 1 (Toggle & Persistence):** Bấm nút đổi theme chuyển mượt giữa `hacker` và `pastel-os` không reload trang; F5 tải lại trang vẫn giữ đúng theme vừa chọn.
- [ ] **Gate 2 (Hacker UI Integrity):** Khi ở chế độ `hacker`, 100% bố cục, màu sắc, font chữ cũ được giữ nguyên; không có thành phần `.pastel-only` nào bị lọt ra ngoài.
- [ ] **Gate 3 (Pastel OS Visual Fidelity):** Khi ở chế độ `pastel-os`, hiển thị đúng nền lưới tím, cửa sổ kem, viền `#3B235A`, bóng đổ cứng không blur, nút bấm có hiệu ứng nhấn lún, và tiếng Việt hiển thị rõ ràng không lỗi font.
- [ ] **Gate 4 (Functional Safety):** Gửi tin nhắn tới Gemma, nhận streaming response, kết nối/điều khiển Twitch và mọi nút chức năng khác hoạt động bình thường ở cả hai chế độ, không phát sinh lỗi console mới.