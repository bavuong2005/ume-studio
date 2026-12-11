# Rebuild UI — Terminal Studio

> **Tài liệu lịch sử — lưu trữ ngày 11/12/2026.** Nội dung phản ánh thiết kế hoặc kiểm chứng tại thời điểm triển khai, không phải đặc tả hiện hành. Các yêu cầu giữ Hacker/Matrix và chuyển Hacker ↔ Pastel đã được thay thế bởi [đặc tả giao diện hiện hành](../UI_SPEC.md).

Ngày thực hiện: 2026-12-07.

## Hoàn tất
- Đã đọc và áp dụng gsap-core, gsap-timeline, gsap-performance từ greensock/gsap-skills.
- Lập kế hoạch trước khi viết UI: [UI_REBUILD_PLAN.md](UI_REBUILD_PLAN.md).
- Theme graphite/mint, sidebar theo nhóm, chat streaming, composer và prompt gợi ý.
- Gợi ý chỉ tạo bản nháp; cần bấm Gửi để gọi model.
- GSAP 3.14.2 bundle local, timeline có label/stagger, transform/autoAlpha;
  hỗ trợ prefers-reduced-motion và cleanup pagehide. Không có vòng lặp animation.
- Không đưa API key hoặc nội dung chat vào HTML/JS của hero.
- Hiển thị kết quả health theo lần bấm; không giả trạng thái GPU online.
- Giữ L4 + Q4_K_M, Volume v2, llama-server CUDA và scale-to-zero hiện có.

## File tạo/sửa
- `local_app/app.py`, `local_app/ui.py`.
- `local_app/assets/theme.css`, `hero.html`, `vendor/gsap.min.js`, `vendor/NOTICE.txt`.
- `.streamlit/config.toml`.
- `tests/verify_ui.py`, `tests/browser_app.py`, `tests/verify_ui_browser.py`.
- `pyproject.toml`, `uv.lock`: thêm Playwright vào dependency group dev.
- `verify_phase3.py`, `verify_phase4.py`, `verify_phase4_idle.py`: sửa đường dẫn artifacts.
- `.agents/skills/gsap-core`, `gsap-timeline`, `gsap-performance`: skill được cài local.

## Tổ chức thư mục
- Markdown dự án ở `docs/`, chỉ mục [README](../README.md).
- JSON kiểm tra ở `artifacts/checks/`; log kiểm thử ở `artifacts/logs/`.
- Ảnh QA ở `artifacts/screenshots/`.
- Log runtime tiếp tục ở `.logs/`; script live vẫn ở root để giữ cách import/chạy.
- SKILL.md nằm trong `.agents/skills/` theo cấu trúc skill; không di chuyển vào docs.

## Verification (offline)
8 kiểm tra AppTest đạt: mở trang, đổi slider không gọi remote; gợi ý chỉ soạn;
gửi và streaming với tham số; ngữ cảnh nhiều lượt; reset; lỗi không lưu lịch sử;
health thủ công giữ kết quả và không polling.

5 kiểm tra Chromium đạt: desktop + GSAP; chat giả lập; health lỗi giả lập;
mobile 390px + reduced motion; không lỗi JavaScript hoặc request Modal/CDN.
Đã xem ảnh desktop và mobile, sửa khoảng cách đầu trang mobile và xác nhận không tràn ngang.
Client thật được thay bằng MockClient trong toàn bộ QA; tiến trình Streamlit test tự tắt.

Kết quả máy đọc:
- [UI_CHECKS.json](../../artifacts/checks/UI_CHECKS.json)
- [UI_BROWSER_CHECKS.json](../../artifacts/checks/UI_BROWSER_CHECKS.json)

Ảnh:
- [Desktop](../../artifacts/screenshots/desktop.png)
- [Desktop chat](../../artifacts/screenshots/desktop-chat.png)
- [Mobile / reduced motion](../../artifacts/screenshots/mobile-reduced-motion.png)

## Chạy lại
Từ root dự án:
```powershell
.venv\Scripts\python.exe tests/verify_ui.py
.venv\Scripts\python.exe tests/verify_ui_browser.py
.venv\Scripts\python.exe -m streamlit run local_app/app.py
```
Nếu cài môi trường mới, cài dev dependencies bằng uv và Chromium cho Playwright;
đặt PLAYWRIGHT_BROWSERS_PATH vào `.tools/browsers` trước lệnh playwright install chromium.
GSAP có sẵn local nên mở UI không cần CDN.

## Phạm vi xác minh
Không deploy, không đánh thức GPU, không kiểm tra live billing/model/endpoint.
Lỗi 404 deployment thật cần kiểm tra riêng; bản rebuild này chỉ kiểm tra cách hiển thị lỗi.
