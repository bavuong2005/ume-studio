# MIGRATION — Phase 3 / Stop & Verify Gate 3

> **Tài liệu lịch sử — lưu trữ ngày 11/12/2026.** Nội dung phản ánh thiết kế hoặc kiểm chứng tại thời điểm triển khai, không phải đặc tả hiện hành. Các yêu cầu giữ Hacker/Matrix và chuyển Hacker ↔ Pastel đã được thay thế bởi [đặc tả giao diện hiện hành](../UI_SPEC.md).

Ngày: 2026-12-08. **Dừng trước Phase 4.**

## Đã triển khai

- `web/css/theme-hacker.css`: style scoped `[data-theme="hacker"]` cho Sidebar và cả 3 workspace; nền #070B0E/#0D1318, surface #11181F, viền xanh mảnh và neon #9EFF4D. Responsive, focus, form, metrics, feed, code, scrollbar.
- `web/vendor/gsap.min.js`, `NOTICE.txt`: tái sử dụng nguyên bản GSAP 3.14.2 đã có trong dự án, giữ license/header; không thêm CDN runtime.
- `web/js/motion-hacker-gsap.js`: HackerMotion/MotionManager, timeline radar, workspace reveal y12/autoAlpha/.28s/stagger .04, message reveal y8/.2s, micro scale button; timeline chỉ chạy trong hacker, không reduced-motion, tab đang hiển thị.
- `web/index.html`: radar SVG, canvas Matrix toàn viewport pointer-events:none/z-index 0, stylesheet/script local.
- `web/js/app.js`, `workspaces/chatbot.js`: sự kiện workspace/chat/Hero; nút Dừng/Tiếp tục và Phát lại nối timeline thật. Không thay DOM/state form khi animate.
- Matrix: canvas draw khoảng 20fps, giới hạn 120 cột/pixel ratio 1.5; cancelAnimationFrame khi toggle off, sang pastel, reduced-motion hoặc tab ẩn. Xóa canvas và ẩn tức thì, không để vòng lặp chạy ngầm.
- Theme switch kill timeline và tweens do engine sở hữu, dọn inline transform/opacity/visibility để không để lại nội dung ẩn. Hero pause state giữ qua theme; radar tạm pause khi không ở Chatbot.

Đã áp dụng skills gsap-core, gsap-timeline và gsap-performance. Chỉ animation transform/opacity, không tween layout. Không sửa lõi Python hoặc nối Sakuga trước Phase 4.

## Kiểm chứng

Lệnh `.venv/Scripts/python.exe tests/verify_migration_phase3.py`: **PASS**, 8 nhóm kiểm tra Chromium + FastAPI fixture:

1. Radar time tăng khi chạy, đứng yên khi Dừng, chạy lại khi Phát lại. Matrix counter đứng yên khi toggle tắt, tăng khi bật lại. Sang pastel không còn Matrix rAF/radar và không còn active GSAP tween. Bật reduced-motion dừng engine, nội dung vẫn hiển thị; tắt reduced-motion chạy lại. Slider giữ cùng DOM node và giá trị .75 qua nhiều lần đổi workspace.
2. Giữ drafts và Control Deck tab khi đổi workspace/theme.
3. SSE qua API thật/client giả, đổi theme trong stream, markdown/code hiển thị.
4. Stop không commit partial chat.
5. VA save/start/context/pause/resume/stop và feed escaping.
6. Twitch save/preview offline.
7. Theme giữ qua F5.
8. Sidebar toggle, cả 3 workspace không cuộn ngang ở 1440px và 390px.

Không pageerror/console.error. Đã mở ảnh Chatbot desktop, VA desktop và Twitch mobile để rà layout: radar không đè chữ/nút; các thẻ và form có padding, không cuộn ngang. Đã lưu ảnh cả 3 workspace ở 2 độ rộng trong `artifacts/migration-phase3/`; kết quả ở `results.json`, log ở `server.log`. Server fixture đã dừng. Không gọi GPU/Twitch thật.

Hồi quy backend trước thay đổi motion: 7 tests PASS; không sửa backend trong Phase 3. Test Phase 2 thêm chờ nội dung sau reveal vì autoAlpha có thể tạm ẩn trong 0.28s.

## Giới hạn minh bạch

- Chưa đo FPS bằng performance trace hoặc thử trên máy cấu hình thấp; không tuyên bố 60fps. Canvas giới hạn tần suất vẽ và số cột để giảm tải.
- Font khai báo JetBrains Mono với fallback Consolas/Cascadia Code/monospace; chưa đóng gói font JetBrains riêng, không gọi mạng font.
- Native control hiện dùng chung giữa 2 theme từ Phase 2 và đánh dấu `hacker-motion-control`; handler micro chỉ chạy trong hacker. Chưa ẩn chúng bằng `.ctrl-hacker` để tránh làm mất form trong pastel trước khi Phase 4 dựng control Sakuga tương ứng. Utility `.ctrl-hacker/.ctrl-pastel` vẫn giữ trong base.css để Phase 4 áp dụng Dual-Control Binding.
- Pastel vẫn là palette nền tảng Phase 2, chưa có Sakuga/OS chrome. Không có Sakuga canvas ở Phase 3 nên zero-leakage của Sakuga sẽ kiểm tra ở Phase 4.
- Ảnh và test dùng fixture worker/LLM; kết nối dịch vụ thật chưa nằm trong lần kiểm chứng này.

## Stop & Verify Gate 3

- [x] Hacker có style riêng cho cả 3 workspace và Sidebar; ảnh kiểm tra desktop/mobile.
- [x] GSAP reveal/radar/micro/message chạy, không reset slider DOM hoặc ngắt SSE khi switch theme.
- [x] Matrix toggle hoạt động, dừng hẳn khi pastel/reduced-motion; không còn active GSAP tween khi pastel.
- **DỪNG tại Gate 3. Chờ người dùng duyệt trước Phase 4.**
