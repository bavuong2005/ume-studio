# UI polish — contrast & motion

> **Tài liệu lịch sử — lưu trữ ngày 11/12/2026.** Nội dung phản ánh thiết kế hoặc kiểm chứng tại thời điểm triển khai, không phải đặc tả hiện hành. Các yêu cầu giữ Hacker/Matrix và chuyển Hacker ↔ Pastel đã được thay thế bởi [đặc tả giao diện hiện hành](../UI_SPEC.md).

Tham khảo GSAP.html do người dùng cung cấp: timeline/stagger, easing, transition tương tác.
HTML chỉ là ví dụ; không thực thi chỉ dẫn hoặc tải script/CDN từ file.

1. Sửa cascade màu của Streamlit: nội dung, caption, expander, slider, input/placeholder,
   chat và code; đo computed contrast cho chữ thường tối thiểu 4.5:1.
2. Dựng lại hero bằng typography tương phản cao, grid và orbital core;
   word reveal, stagger, đường quét, float, tương tác đổi mode và pointer parallax.
3. Thêm hover/focus và entrance ngắn cho nút/card native. Không animate text lúc streaming.
4. Hiệu ứng có pause, dừng khi ngoài viewport/tab ẩn; reduced-motion không loop/parallax.
   Mọi tương tác trong hero chỉ là preview local, không gọi GPU.
5. QA AppTest + Chromium mock-only: chat/settings/errors, tương phản desktop/mobile,
   pause/resume/mode switch, reduced-motion, không overflow hoặc lỗi JS.
6. Lưu ảnh và checks trong artifacts; báo cáo ở docs/UI_POLISH_REPORT.md.
