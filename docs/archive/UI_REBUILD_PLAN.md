# Kế hoạch rebuild UI — Terminal Studio

> **Tài liệu lịch sử — lưu trữ ngày 11/12/2026.** Nội dung phản ánh thiết kế hoặc kiểm chứng tại thời điểm triển khai, không phải đặc tả hiện hành. Các yêu cầu giữ Hacker/Matrix và chuyển Hacker ↔ Pastel đã được thay thế bởi [đặc tả giao diện hiện hành](../UI_SPEC.md).

## Mục tiêu
Giao diện chatbot chuyên nghiệp, mang sắc thái hacker vừa phải; giữ Streamlit,
client OpenAI, model GGUF trên Modal và toàn bộ cấu hình GPU/scale-to-zero.
Không gọi health/chat Modal trong lượt rebuild này.

## 1. Nguồn và tiêu chuẩn
- Đọc greensock/gsap-skills: gsap-core, gsap-timeline, gsap-performance.
- Cài các skill vào .agents/skills của dự án.
- GSAP timeline có label và defaults; stagger ngắn, chỉ transform/autoAlpha.
- gsap.matchMedia cho prefers-reduced-motion; cleanup khi iframe bị hủy.
- Bundle thư viện local để UI không cần CDN runtime; giữ license đi kèm.

## 2. Tổ chức thư mục
- docs/: SPEC, PLAN, PHASE_1..5, RUNBOOK, kế hoạch này và chỉ mục README.
- artifacts/checks/: các PHASE_*_CHECKS.json và kết quả UI regression mới.
- artifacts/logs/: log kiểm thử cũ; .logs/ tiếp tục dành cho log runtime local.
- artifacts/screenshots/: desktop/mobile/reduced-motion khi kiểm tra trình duyệt.
- local_app/assets/: CSS, hero HTML/JS, GSAP vendor và license.
- Cập nhật đường dẫn output/input trong script kiểm tra để không ghi file vào root.
- Tài liệu gốc giữ nội dung thiết kế; docs/README giải thích vị trí file hiện hành.

## 3. Hệ thống thị giác
- Graphite #090e12, panel #10181d, border #24343b; chữ #e5efeb, phụ #9aaca7.
- Accent mint #a3ffb0, dùng tiết chế cho nhãn, focus và hành động chính.
- Font hệ thống dễ đọc cho nội dung; monospace cho nhãn và thông số.
- Sidebar: thương hiệu, session controls, sampling, system prompt, cảnh báo credit.
- Main: masthead + boot-sequence GSAP, giới thiệu ngắn, gợi ý prompt khi trống,
  lịch sử rõ vai trò, composer cố định theo Streamlit; khoảng trắng có chủ đích.
- Không hiển thị ONLINE/GPU READY giả; chỉ hiển thị kết quả health sau thao tác.
- Responsive từ 390px đến desktop; không overflow ngang, focus keyboard rõ.

## 4. Triển khai
- Tách theme/hero vào local_app/ui.py và assets; không JS can thiệp DOM parent.
- GSAP chạy trong component iframe sandboxed chỉ hiển thị masthead, không nhận
  messages/key. Không animate toàn bộ trang mỗi lần streaming/rerun.
- Giữ sliders/ranges/defaults, timeout, retry503, reset context và SSE hiện có.
- Thêm prompt gợi ý qua nút native; tất cả nội dung chat render bằng st.markdown
  mặc định (không unsafe_allow_html cho text người dùng/model).

## 5. Kiểm tra không tiêu credit GPU
- Python compile và AppTest với client giả: gửi chat, lỗi, reset, đổi cấu hình.
- Xác nhận render/rerun/đổi slider không gọi health hoặc chat.
- Chromium Playwright local: desktop/mobile/reduced-motion; ảnh chụp và lỗi JS.
- Kiểm tra GSAP tải local và timeline chạy, không có CDN/request Modal lúc mở UI.
- Kiểm tra các script verification compile và đường dẫn artifacts hợp lệ.
- Không deploy hoặc chạy script verify_phase3/4 live.

## 6. Bàn giao
Ghi kết quả, file thay đổi và giới hạn kiểm thử trong docs/UI_REBUILD_REPORT.md;
đánh dấu checklist hoàn tất theo kết quả thực, không báo pass test chưa chạy.
