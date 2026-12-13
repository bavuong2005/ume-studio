# UME STUDIO — Technical Spec & Implementation Plan
## Hệ thống Hướng dẫn Tương tác 2 Lớp: Vivi Guided Tour & VIVI_MANUAL

> **Mục tiêu:** Xây dựng trải nghiệm hướng dẫn trực quan, sinh động chuẩn **Pastel OS** (hỗ trợ Light / Midnight Pastel Dark & đa ngôn ngữ `VI · JP · EN`) cho cả Landing Page (`/`) và Studio (`/studio`), giải quyết triệt để vấn đề người dùng mới không biết cách dùng tính năng hoặc không biết cách lấy khóa/token ở các mục Nâng cao (Twitch Bot, Virtual Audience).

---

## 1. Phạm vi & Nguyên tắc Thiết kế

### 1.1. Hai lớp hướng dẫn tách biệt
1. **Lớp 1 — Vivi Guided Tour (Chuyến tham quan trực tiếp):**
   - Áp dụng cho **Landing Page (`/`)** và **Studio (`/studio`)** (Topbar, Sidebar, AI Chatbot, Virtual Audience, Twitch Bot).
   - Nhân vật Vivi full-body (`vivi-pointing-up` / `vivi-pointing-down`) di chuyển mượt theo từng bước, tự động chọn đứng trái/phải và lật ngang (`flip`) đúng hướng tay chỉ, kèm vùng sáng **Morphing Spotlight** trượt êm từ phần tử này sang phần tử khác.
2. **Lớp 2 — `VIVI_MANUAL` (Sổ tay Hướng dẫn từng bước cho trường khó):**
   - **KHÔNG sửa đổi** các tooltip `(?)` đơn giản hiện có cho tham số dễ hiểu (`Temperature`, `Top-P`, `Max Tokens`, `Context`, v.v.).
   - **Chỉ áp dụng** cho các trường phức tạp ở mục **Nâng cao** (ví dụ: *Twitch Client ID*, *Twitch OAuth Token*, *Redirect URI*, cấu hình *Virtual Audience / 3 AI*) mà người dùng cần thao tác bên ngoài để lấy dữ liệu.

### 1.2. Tài nguyên hình ảnh (Assets)
Người dùng đã chuẩn bị sẵn 2 ảnh gốc trong `static/assets/`:
- `static/assets/vivi-pointing-up.png` — Dáng nhí nhảnh, 2 tay duỗi thẳng dùng ngón trỏ chỉ lên (dùng khi Vivi đứng ngang/thấp hơn mục tiêu).
- `static/assets/vivi-pointing-down.png` — Dáng nhí nhảnh, 2 tay duỗi thẳng xòe lòng bàn tay giới thiệu xuống (dùng khi Vivi đứng phía trên mục tiêu, đặc biệt cho các phần tử nằm sát đáy màn hình).

**Yêu cầu xử lý Asset (Python / Pillow):**
- Tách nền trong suốt sạch sẽ bằng thuật toán **flood-fill từ 4 góc biên** (giữ nguyên viền tím đậm `#3B235A` và các mảng trắng/kem bên trong áo hoodie, mắt, tất).
- Xuất bản web-ready nhẹ (`height <= 420px`, định dạng `.webp`):
  - `static/assets/vivi-pointing-up.webp`
  - `static/assets/vivi-pointing-down.webp`
- Preload sẵn cả 2 file `.webp` khi mở tour để chuyển pose không bị nháy.

---

## 2. Đặc tả Kỹ thuật — Lớp 1: Vivi Guided Tour (`static/js/vivi-tour.js`)

### 2.1. Hiệu ứng Morphing Spotlight (Vùng sáng trượt mượt)
- **Không** tắt bật đột ngột giữa các bước.
- Sử dụng lớp phủ toàn màn hình (`position: fixed; inset: 0; z-index: 9000`) kết hợp **SVG `<mask>`** (hoặc `clip-path` / phần tử spotlight có `box-shadow: 0 0 0 9999px rgba(...)`):
  - Khuyến nghị dùng **SVG Mask** với `<rect id="tour-spotlight-hole" rx="12" ry="12">` để giữ bo góc Pastel OS và hỗ trợ animate `x`, `y`, `width`, `height` mượt ở 60fps (`transition: all 0.42s cubic-bezier(0.22, 1, 0.36, 1)`).
  - Thêm viền sáng pastel (`2.5px solid #F2A2C6` ở Light, `#FFE599` hoặc `#C7A8FF` ở Dark) ôm sát lỗ sáng (padding `6px–8px` quanh phần tử mục tiêu).
- **Màu nền tối phủ ngoài:**
  - Light mode: `rgba(36, 23, 56, 0.55)`
  - Dark mode: `rgba(12, 8, 24, 0.72)`

### 2.2. Auto-Prepare & Auto-Scroll (Tương thích mọi mức Zoom 50% – 150%+)
Trước khi đo tọa độ `getBoundingClientRect()` của một bước:
1. **Hook chuẩn bị UI (`beforeEnter`):** Nếu phần tử mục tiêu nằm trong tab khác (ví dụ tab `Twitch Bot` hoặc `Virtual Audience`) hoặc nằm trong accordion đang đóng (ví dụ `Tham số suy luận`, `Chỉ dẫn hệ thống`), engine tự động chuyển tab / mở accordion trước.
2. **Auto-Scroll thông minh:**
   - Kiểm tra xem phần tử mục tiêu có nằm trọn trong vùng an toàn của viewport (chừa khoảng trống cho Topbar ở trên và hộp thoại Tour ở dưới) hay không.
   - Nếu không, gọi `target.scrollIntoView({ behavior: 'smooth', block: 'center', inline: 'nearest' })`.
   - Đợi scroll ổn định (khoảng `300ms–400ms` hoặc lắng nghe `scrollend` có fallback timeout) rồi mới cập nhật tọa độ Spotlight và vị trí Vivi.
3. **Đồng bộ khi Resize / Scroll:** Lắng nghe `resize` và `scroll` (throttle bằng `requestAnimationFrame`) để Spotlight và Vivi luôn bám sát mục tiêu.

### 2.3. Logic Định vị & Chọn Pose cho Vivi (Smart Placement)
Dựa trên `rect = target.getBoundingClientRect()`, `vw = window.innerWidth`, `vh = window.innerHeight`:

1. **Chọn bên Trái hay bên Phải (Horizontal + Flip):**
   - Tính khoảng trống bên phải `spaceRight = vw - rect.right` và bên trái `spaceLeft = rect.left`.
   - Nếu `spaceLeft >= spaceRight` và đủ chỗ đặt Vivi (`>= 180px`):
     - Đặt Vivi **bên trái** mục tiêu → tay chỉ sang **phải** → `scaleX(1)` (giữ nguyên chiều ảnh gốc).
   - Ngược lại, đặt Vivi **bên phải** mục tiêu → tay chỉ sang **trái** → `scaleX(-1)` (lật ngang).
2. **Chọn ảnh `pointing-up` hay `pointing-down` (Vertical Pose):**
   - Nếu mục tiêu nằm ở nửa dưới màn hình (`rect.top > vh * 0.55`) hoặc không đủ khoảng trống bên dưới để Vivi đứng thấp hơn mục tiêu:
     - Đặt Vivi ở vị trí **cao hơn / ngang trên** mục tiêu và dùng ảnh **`vivi-pointing-down.webp`** (2 tay xòe giới thiệu xuống).
   - Nếu mục tiêu nằm ở nửa trên hoặc ngang tầm mắt:
     - Đặt Vivi ở vị trí **thấp hơn / ngang dưới** mục tiêu và dùng ảnh **`vivi-pointing-up.webp`** (2 ngón tay chỉ lên).
3. **Fallback cho màn hình hẹp / Mobile (`vw < 768px` hoặc mục tiêu quá rộng chiếm gần hết chiều ngang):**
   - Không cố nhét Vivi vào mép bị tràn màn hình.
   - Chuyển sang chế độ **Visual Novel Dock**: cố định Vivi gọn ở góc dưới-trái (hoặc dưới-phải) phía trên hộp thoại hướng dẫn, vẫn giữ Morphing Spotlight chiếu vào mục tiêu.

### 2.4. Kiến trúc 3 lớp CSS Transform (Bắt buộc để không xung đột animation)
Tách biệt hoàn toàn 3 loại `transform` lên 3 thẻ lồng nhau:
```html
<!-- Lớp 1: Di chuyển mượt từ bước A -> bước B (translate3d) -->
<div class="vivi-tour-mover">
  <!-- Lớp 2: Lật ngang trái/phải (scaleX(1) hoặc scaleX(-1)) -->
  <div class="vivi-tour-flipper">
    <!-- Lớp 3: Tương tác khi người dùng bấm chọc + nhịp thở nhẹ -->
    <div class="vivi-tour-actor">
      <img src="/static/assets/vivi-pointing-up.webp" alt="Vivi Guide" />
    </div>
  </div>
</div>
```
- **Tương tác Vivi trong lúc đang Tour:**
  - Người dùng click vào `.vivi-tour-actor` → chạy animation nảy `squash & stretch` (`.is-poked`) + bật 1 bong bóng thoại mini vui vẻ phía trên đầu Vivi trong `1.8s` (ví dụ: *"Hí hí, tập trung nghe Vivi chỉ bài nào! (✿ ˵ •̀ ᴗ - ˵ ) ✧"*, *"Đừng có chọc má Vivi lúc đang làm hướng dẫn viên chứ~"*). Không làm mất tiến trình bước hiện tại.

### 2.5. Hộp thoại Điều khiển Tour (Pastel OS Dialogue Box)
- Thiết kế giống 1 cửa sổ mini của Pastel OS: viền cứng `2px solid`, bóng đổ cứng `4px 4px 0`, thanh tiêu đề pixel `VIVI GUIDE · STEP 2/7`.
- Nội dung gồm:
  - Tiêu đề ngắn gọn của mục đang trỏ.
  - Mô tả 1–2 câu dễ hiểu (hỗ trợ inline `<strong>`, `<code>`, `<kbd>` theo style chung của Ume Studio).
  - Thanh điều khiển:
    - Nút **`← Trước`** (ẩn/disable ở bước 1).
    - Nút **`Tiếp →`** (ở bước cuối đổi thành **`Hoàn tất ✿`**).
    - Nút **`Bỏ qua`** (góc trên hoặc cạnh trái).
- **Hỗ trợ phím tắt:** `ArrowRight` / `Enter` (Tiếp), `ArrowLeft` (Trước), `Escape` (Đóng tour).
- **Nút mở lại Tour:** Thêm nút nhỏ gọn **`✿ Hướng dẫn`** (hoặc icon `?` có chữ `Tour`) trên Topbar của cả `/` và `/studio`. Lưu trạng thái đã xem vào `localStorage` (`ume_tour_seen_landing`, `ume_tour_seen_studio`).

---

## 3. Đặc tả Kỹ thuật — Lớp 2: `VIVI_MANUAL` (Hướng dẫn chi tiết cho mục Nâng cao)

### 3.1. Phân loại trường thông tin
- **Giữ nguyên (không sửa):** Các tham số AI cơ bản đã có tooltip `(?)` như `Temperature`, `Top-P`, `Repeat Penalty`, `Max Tokens`, `Context`.
- **Nâng cấp lên `VIVI_MANUAL`:** Các trường thiết lập khó ở phần Nâng cao (đặc biệt là **Twitch Bot** và **Virtual Audience / 3 AI**), ví dụ:
  - Twitch `Client ID` / `Client Secret`
  - Twitch `OAuth Token` / `Bot Token`
  - Twitch `Channel Name` / `Redirect URL`
  - Cấu hình `Virtual Audience` (số lượng AI, vai trò 3 AI, nhịp phản hồi)

### 3.2. Thiết kế UI & Hành vi
- Thay thế (hoặc đặt ngay cạnh nhãn trường) một badge nút bấm Pastel OS: **`✿ Cách lấy`** (hoặc **`✿ Chi tiết`**).
- Khi **click** vào badge:
  - Mở một cửa sổ con không chặn thao tác (non-blocking Pastel OS Drawer/Window) neo bên phải màn hình với thanh tiêu đề `VIVI_MANUAL · TWITCH_KEY.TXT` và nút đóng `×`.
  - **Không tự tắt khi di chuột ra ngoài**, giúp người dùng vừa đọc từng bước vừa dán key vào ô input song song.
- Cấu trúc nội dung bên trong `VIVI_MANUAL`:
  1. **Các bước đánh số rõ ràng** (`Bước 1` → `Bước 2` → `Bước 3`...).
  2. **Link mở nhanh** tới trang cấu hình ngoài (ví dụ `dev.twitch.tv/console`) mở ở tab mới (`target="_blank" rel="noopener noreferrer"`).
  3. **Khung mẫu copy 1-click** (ví dụ `http://localhost:8000/callback` hoặc định dạng `oauth:xxxxxxxx`) kèm nút **Copy** + toast xác nhận.
  4. **Góc nhắc nhở của Vivi** (mini avatar `vivi-thinking.webp` / `vivi-panic.webp`): nhắc mẹo bảo mật (ví dụ *"Tuyệt đối không show OAuth Token trên màn hình livestream OBS nha!"*).

---

## 4. Đa ngôn ngữ (`VI · JP · EN`) & Accessibility

- Toàn bộ chuỗi văn bản của **Vivi Guided Tour** (tiêu đề bước, mô tả, nút điều khiển, câu thoại khi chọc Vivi) và **VIVI_MANUAL** (tiêu đề, các bước lấy key, mẹo bảo mật) phải được lưu trong `static/js/i18n.js` với đủ 3 ngôn ngữ `vi`, `ja`, `en`.
- Tôn trọng **`prefers-reduced-motion`**: khi người dùng bật giảm chuyển động trên OS, giảm/tắt hiệu ứng nhún/nảy liên tục của Vivi và rút ngắn thời gian trượt Spotlight nhưng vẫn giữ nguyên chức năng đổi bước, auto-scroll và đổi pose `up`/`down`.

---

## 5. Kế hoạch Triển khai 3 Chặng (Implementation Plan)

> **Lưu ý cho Agent:** Thực hiện lần lượt từng chặng, kiểm tra sạch lỗi hiển thị trên cả `light` và `dark` trước khi chuyển sang chặng tiếp theo.

### Chặng 1: Chuẩn bị Asset & Lõi Vivi Tour Engine
- [ ] Chạy script Python/Pillow tách nền trong suốt & xuất `vivi-pointing-up.webp`, `vivi-pointing-down.webp` trong `static/assets/`.
- [ ] Tạo `static/css/vivi-tour.css` với đủ style cho Light & Midnight Pastel Dark (SVG Mask Spotlight, 3-layer transform wrapper, hộp thoại Pastel OS, animation poke).
- [ ] Tạo `static/js/vivi-tour.js` hoàn chỉnh các cơ chế:
  - Morphing Spotlight (SVG `<mask>`).
  - Hook `beforeEnter` + Auto-Scroll mượt tương thích mọi mức zoom.
  - Smart Placement (tự chọn trái/phải + `scaleX`, tự chọn `pointing-up` / `pointing-down`, fallback mobile).
  - Tương tác click/poke Vivi khi đang tour + điều khiển bàn phím (`←`, `→`, `Esc`).

### Chặng 2: Kịch bản Tour cho `/` & `/studio` + Tích hợp `i18n`
- [ ] Gắn nút **`✿ Hướng dẫn`** trên Topbar của `/` và `/studio`.
- [ ] Viết bộ kịch bản bước (`steps`) chi tiết cho:
  - **Landing Page (`/`):** Hero Preview, nút đổi ngôn ngữ/theme, 3 card tính năng, nút vào Studio.
  - **Studio (`/studio`):** Sidebar chuyển chế độ, ô chat AI Chatbot & Avatar Vivi, nút kiểm tra/đánh thức GPU, thanh công cụ `Virtual Audience`, khu vực cấu hình `Twitch Bot`.
- [ ] Thêm đầy đủ bản dịch `vi`, `ja`, `en` vào `static/js/i18n.js` (đồng thời rà soát lại các chuỗi còn sót chưa dịch ở chế độ `JP` trên Sidebar/Hero nếu có).

### Chặng 3: Xây dựng `VIVI_MANUAL` cho các trường Nâng cao & Nghiệm thu
- [ ] Tạo module `static/js/vivi-manual.js` + CSS cửa sổ trượt `VIVI_MANUAL` (không chặn thao tác input).
- [ ] Gắn badge **`✿ Cách lấy`** vào các trường khó của **Twitch Bot** và **Virtual Audience** (giữ nguyên các tooltip `(?)` cơ bản như `Temperature`, `Top-P`).
- [ ] Soạn nội dung hướng dẫn chi tiết từng bước + nút Copy mẫu + link mở ngoài cho đủ 3 ngôn ngữ `vi`, `ja`, `en`.
- [ ] **Checklist nghiệm thu cuối:**
  1. Test Tour ở mức zoom `75%`, `100%`, `125%`: tự scroll tới phần tử đáy trang, Vivi tự chuyển sang `vivi-pointing-down.webp` không bị cắt hình.
  2. Test chuyển bước liên tiếp: vùng sáng Spotlight trượt/co giãn mượt mà, không giật cục.
  3. Test chọc Vivi giữa lúc tour: Vivi nảy vui vẻ + hiện thoại, không làm vỡ vị trí flip hay lệch tọa độ.
  4. Test mở `VIVI_MANUAL` ở mục Twitch Bot: mở song song, bấm Copy mẫu được, dán thẳng vào ô input mà cửa sổ hướng dẫn không bị đóng mất.
  5. Kiểm tra đủ 2 theme (`light` / `dark`) và 3 ngôn ngữ (`VI` / `JP` / `EN`).