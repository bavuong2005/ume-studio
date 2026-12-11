# Đặc tả giao diện hiện hành

Đối chiếu code ngày **11/12/2026**. Tài liệu này thay thế các yêu cầu giao diện Hacker/Pastel trong [UI Theme Spec cũ](archive/UI_THEME_SPEC.md) và [Migration Spec cũ](archive/MIGRATION_SPEC.md). Các tài liệu đó được giữ để tra cứu lịch sử.

## Phạm vi và kiến trúc

Ume Studio dùng FastAPI (`server.py`) và HTML/CSS/JavaScript thuần trong `web/`, không cần Node build. `legacy_streamlit/` là bản lưu trữ, không nằm trên đường chạy chính. Chạy bằng `run.bat` với `.venv-fastapi`.

Ba workspace dùng chung giao diện và trạng thái frontend: AI Chatbot, Virtual Audience và Twitch Bot. Thay đổi giao diện không tự gửi inference, đánh thức GPU hay khởi động worker. Chat và Wake là các thao tác riêng; worker có vòng đời độc lập với trang web.

## Light và Dark

| Thuộc tính | Light | Dark |
|---|---|---|
| Giá trị `html[data-theme]` | `light` | `dark` |
| Phong cách | Pastel sáng, cửa sổ kem, tím/hồng/xanh dịu | Midnight, nền tím tối, chữ sáng, điểm nhấn pastel |
| CSS | `web/css/theme-pastel.css` | Ghi đè bằng `web/css/theme-midnight.css` |

- Mặc định là Light. Công tắc Sáng/Tối cập nhật `ThemeManager`, `AppState.theme` và thuộc tính trên `html`.
- Lựa chọn lưu bằng `localStorage.ui_theme` và được áp dụng ngay trong phần head để hạn chế nháy sai màu khi tải trang.
- Giá trị cũ `hacker` hoặc `pastel-os` được chuyển về `light`; giá trị không hợp lệ cũng dùng `light`.
- Không có lựa chọn Hacker, nền Matrix hoặc yêu cầu bảo toàn bộ điều khiển Hacker song song với Sakuga trong giao diện hiện hành. Dark là bảng màu Midnight của cùng giao diện.

## Trạng thái và tương tác

Đổi Light/Dark hoặc workspace giữ DOM và dữ liệu đang nhập, tham số, tab và luồng chat đang chạy. Không tự reset hội thoại hay khởi động lại request khi đổi màu. Lựa chọn theme được giữ qua F5; điều đó không cam kết mọi bản nháp form đều được lưu qua F5. Lịch sử chat nằm trong RAM backend và mất khi restart server.

Các điều khiển Sakuga dùng state chung. Nội dung Markdown/code và thông báo lỗi phải đọc được ở cả hai chế độ; focus và tương tác bàn phím cần rõ ràng, desktop/mobile không cuộn ngang ngoài ý muốn.

## Hiệu ứng và ngôn ngữ

Hiệu ứng hiện tại gồm Sakuga VFX, nền skyline và chuyển động hero. Công tắc Hiệu ứng nền lưu riêng bằng `pastel_skyline_enabled`; Dừng/Phát lại điều khiển phần giới thiệu. Chuyển động cần tôn trọng `prefers-reduced-motion` và trạng thái trang ẩn.

Giao diện hỗ trợ Việt/Anh/Nhật qua `web/js/i18n.js`. Ngôn ngữ giao diện độc lập với ngôn ngữ câu trả lời: prompt mặc định yêu cầu Vivi theo ngôn ngữ tin nhắn mới nhất và ưu tiên yêu cầu ngôn ngữ cụ thể. Prompt tùy chỉnh được giữ nguyên.

## Kiểm chứng khi thay đổi giao diện

- Kiểm tra Light/Dark, F5, chuyển từ giá trị theme cũ và trang không bị nháy sai màu.
- Kiểm tra bản nháp, slider và luồng chat vẫn giữ khi đổi Light/Dark hoặc workspace.
- Kiểm tra Markdown, code, focus bàn phím, mobile và reduced motion ở cả hai chế độ.
- Dùng LLM/worker giả cho kiểm tra offline; không xem kết quả offline là kiểm chứng GPU hoặc Twitch LIVE.

Các script hiện có: `tests/verify_midnight_theme.py`, `tests/verify_layout_controls.py`, `tests/verify_typography.py`; regression backend: `tests/run_backend_regression.py`. Các script migration cũ có thể còn giả định Hacker/Pastel; cần điều chỉnh nếu dùng lại cho giao diện hiện tại.
