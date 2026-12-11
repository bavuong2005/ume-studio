# Tài liệu Ume Studio

Cập nhật ngày **11/12/2026**. Thư mục chính mô tả ứng dụng hiện hành; kế hoạch và báo cáo các đợt triển khai nằm trong `archive/`.

| Nhu cầu | Tài liệu |
|---|---|
| Cài đặt và khởi chạy FastAPI | [README dự án](../README.md) |
| Chatbot, Twitch Assistant, Virtual Audience, cấu hình và CLI | [Hướng dẫn sử dụng](USER_GUIDE.md) |
| Vận hành, chi phí, dừng tiến trình và xử lý sự cố | [Runbook](RUNBOOK.md) |
| Giao diện Light/Dark, trạng thái và chuyển động | [Đặc tả giao diện hiện hành](UI_SPEC.md) |
| Tra cứu spec, kế hoạch và báo cáo triển khai trước đây | [Kho lịch sử](archive/README.md) |
| Mẫu trình bày typography | [Trang minh họa](ume_studio_vivi_typography_emphasis_showcase.html) |
| Video lưu trữ giao diện hiện tại | [Bản quay 11/12/2026](../artifacts/ui-archive/2026-12-11/README.md) |

Ứng dụng hiện tại dùng FastAPI và giao diện Pastel sáng / Midnight tối. Hacker/Matrix thuộc lịch sử; các yêu cầu bảo toàn Hacker, Dual-Motion hoặc chuyển Hacker ↔ Pastel trong tài liệu lưu trữ không còn là tiêu chí nghiệm thu hiện hành.

`artifacts/` chứa kết quả, ảnh và log kiểm tra tại thời điểm chạy; `.logs/` chứa log runtime. `.env` và `.secrets/` là dữ liệu riêng. Báo cáo cũ không chứng minh trạng thái OAuth/Twitch/Modal LIVE hiện tại.

