# Compact header & Matrix background

> **Tài liệu lịch sử — lưu trữ ngày 11/12/2026.** Nội dung phản ánh thiết kế hoặc kiểm chứng tại thời điểm triển khai, không phải đặc tả hiện hành. Các yêu cầu giữ Hacker/Matrix và chuyển Hacker ↔ Pastel đã được thay thế bởi [đặc tả giao diện hiện hành](../UI_SPEC.md).

Ngày: 2026-12-07. Tiếp nối UI_POLISH_REPORT.md.

## Thay đổi
- Bỏ dải toolbar Deploy/menu chiếm khoảng trống đầu trang. Giữ nút sidebar native.
- Hero desktop bắt đầu cách mép trên 16px; brand sidebar bắt đầu tại 22px.
- Nút thu gọn và GEMMA STUDIO cùng hàng; QA đo tâm lệch không quá 4px.
- Nút mở lại được đặt cố định tại top 12px, left 16px, kích thước 32px;
  hoạt động trên desktop/mobile và không bị cắt khi header cao 0.
- Matrix rain gồm SVG chữ số/ký tự local: lớp nền trang CSS transform và lớp hero GSAP.
- Nền mờ, pointer-events none, không nhận nội dung chat hay thông tin nhạy cảm.
- Công tắc Mưa mã Matrix tắt cả hai lớp. Nút Dừng trong hero dừng lớp GSAP;
  lớp nền toàn trang điều khiển bằng công tắc sidebar.
- Reduced-motion ẩn rain, giữ nội dung tĩnh. Giữ tính năng chat/settings/error hiện có.

## File sửa/tạo
- local_app/app.py, ui.py
- local_app/assets/theme.css, hero.html, matrix.svg
- tests/verify_ui.py, verify_ui_browser.py
- docs/UI_MATRIX_REPORT.md, docs/README.md

## Kiểm tra
9 kiểm tra AppTest và 16 nhóm Chromium đạt.
Gồm header compact, brand alignment, collapse/reopen, nút mobile không cắt,
rain thực sự chuyển động, pause, toggle tắt cả hai lớp, reduced motion,
contrast, chat và lỗi giả lập, không request Modal/CDN và không JS error.
Đã xem ảnh desktop/mobile sau sửa; script QA tự tắt tiến trình local.
Không deploy, không gọi GPU và không thay đổi cấu hình Modal.

Kết quả máy đọc: [AppTest](../../artifacts/checks/UI_CHECKS.json),
[Chromium](../../artifacts/checks/UI_BROWSER_CHECKS.json).
Ảnh: [Desktop Matrix](../../artifacts/screenshots/desktop.png),
[Mobile reduced-motion](../../artifacts/screenshots/mobile-reduced-motion.png).

Chạy kiểm tra từ root:
```powershell
.venv\Scripts\python.exe tests/verify_ui.py
.venv\Scripts\python.exe tests/verify_ui_browser.py
```
