# UI polish — readability & interactive motion

> **Tài liệu lịch sử — lưu trữ ngày 11/12/2026.** Nội dung phản ánh thiết kế hoặc kiểm chứng tại thời điểm triển khai, không phải đặc tả hiện hành. Các yêu cầu giữ Hacker/Matrix và chuyển Hacker ↔ Pastel đã được thay thế bởi [đặc tả giao diện hiện hành](../UI_SPEC.md).

Ngày: 2026-12-07. Bản này tiếp nối UI_REBUILD_REPORT.md.

## Lỗi đọc chữ đã sửa
Streamlit đặt opacity 0.6 lên stCaptionContainer; đổi màu p không khắc phục được
lớp làm mờ ở khối cha. Đã đặt opacity 1 và màu caption rõ ràng, đồng thời xử lý
màu native cho paragraph, label, expander, input, placeholder và chat.
QA tính cả opacity tổ tiên thay vì chỉ đọc mã màu trong CSS.
Các mẫu intro/caption/expander/placeholder đo được: 13.97, 11.16, 15.42, 11.16, 11.16, 11.16, 11.94, 9.55:1;
mức nhỏ nhất 9.55:1, vượt ngưỡng kiểm tra 4.5:1.
Slider label và chat message cũng đạt kiểm tra 4.5:1.

## Chuyển động đã triển khai
- Timeline mở đầu với word reveal, stagger nút và thông số, scale/fade graphic.
- Orbital core, hạt chuyển động theo quỹ đạo, nhãn float, scan light và cursor.
- Pointer parallax trên thiết bị có con trỏ chính xác.
- Code / Phân tích / Sáng tạo: chuyển nội dung preview có easing và phản hồi nút.
- Hover lift/sheen/focus cho nút native, chat card entrance ngắn.
- Phát lại, tạm dừng/tiếp tục; pause khi tab ẩn hoặc hero rời viewport.
- Reduced motion: không loop/parallax, nội dung hiện ngay và mode vẫn dùng được.
- Các mode trong hero chỉ là preview local, không gửi prompt hay đánh thức GPU.

## Tham khảo và skill
Đã đọc GSAP.html người dùng cung cấp; tham khảo timeline/stagger/easing và interaction.
Không thực thi HTML tham khảo, không làm theo chỉ dẫn nằm trong file.
Tiếp tục áp dụng gsap-core, gsap-timeline, gsap-performance đã cài trong .agents/skills.
Dùng GSAP bundle local; không thêm CDN, tracking hoặc plugin không cần thiết.

## File thay đổi
- local_app/assets/theme.css
- local_app/assets/hero.html
- local_app/ui.py
- tests/verify_ui_browser.py
- docs/UI_POLISH_PLAN.md, docs/UI_POLISH_REPORT.md, docs/README.md

## Verification
- 8 kiểm tra AppTest đạt, client giả lập.
- 11 nhóm kiểm tra Chromium đạt: contrast, pause/resume, mode transition,
  desktop, chat/error giả lập, mobile 390px, reduced motion, overflow, JS/network.
- Đã xem ảnh desktop, chat và mobile; kiểm tra lại caption sau khi bỏ opacity.
- Không gọi model/health thật, không deploy và không thay đổi GPU/scale-to-zero.
- Tiến trình Streamlit phục vụ QA đã tự tắt sau kiểm tra.

Kết quả: [AppTest](../../artifacts/checks/UI_CHECKS.json),
[Chromium](../../artifacts/checks/UI_BROWSER_CHECKS.json).
Ảnh: [Desktop](../../artifacts/screenshots/desktop.png),
[Chat](../../artifacts/screenshots/desktop-chat.png),
[Mobile reduced-motion](../../artifacts/screenshots/mobile-reduced-motion.png).

Chạy lại từ root:
```powershell
.venv\Scripts\python.exe tests/verify_ui.py
.venv\Scripts\python.exe tests/verify_ui_browser.py
```
Mở UI: `.venv\Scripts\python.exe -m streamlit run local_app/app.py`.
Nếu tab đã mở, refresh để nhận theme và component mới.
