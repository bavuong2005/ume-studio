# Virtual Audience — Báo cáo Phase 5

> **Tài liệu lịch sử — lưu trữ ngày 11/12/2026.** Nội dung phản ánh thiết kế hoặc kiểm chứng tại thời điểm triển khai, không phải đặc tả hiện hành. Các yêu cầu giữ Hacker/Matrix và chuyển Hacker ↔ Pastel đã được thay thế bởi [đặc tả giao diện hiện hành](../UI_SPEC.md).

Ngày 07/12/2026. Twitch Dark Studio theo [Spec](VIRTUAL_AUDIENCE_SPEC.md) mục 4 và [Plan](VIRTUAL_AUDIENCE_PLAN.md) Phase 5. **Verification Gate 5: PASS. Phase 5 hoàn tất; dừng tại Gate 5.**

[Hướng dẫn Studio](../USER_GUIDE.md#virtual-audience) mô tả offline, OAuth, Listen, LIVE và Stop. [Worker guide](../USER_GUIDE.md#worker-cli) giữ chi tiết backend/CLI.

## File tạo hoặc sửa

| File | Nội dung |
|---|---|
| `local_app/audience_ui.py` | CSS Twitch Dark, hai cột 65/35, header/controls, chat 460px, Quick Cue, ba tabs, OAuth, persona và chi phí |
| `local_app/app.py` | Điều hướng lazy-import Audience; Chatbot mặc định, giữ Twitch V1; tách theme/Matrix và xóa LIVE acknowledgement khi đổi workspace |
| `tests/test_audience_ui.py` | AppTest, renderer và metadata offline |
| `tests/verify_audience_phase5.py` | Toàn bộ `test_*.py` và hồi quy UI/trình duyệt local |
| `tests/audience_browser_app.py`, `tests/verify_audience_ui_browser.py` | Fixture giả lập và browser QA Studio; chỉ dùng server loopback, không worker/Twitch/Modal thật |
| `tests/verify_ui_browser.py` | Cập nhật hai selector nhãn điều hướng cho tên hiển thị mới; giữ nguyên các assertion hành vi cũ |
| `pyproject.toml`, `uv.lock` | Khai báo Streamlit tối thiểu 1.68, đúng bản 1.68 đã có; chỉ metadata, không cài đặt/tải dependency |
| `docs/USER_GUIDE.md` | Hướng dẫn sử dụng Studio |
| `docs/VIRTUAL_AUDIENCE_PHASE_5.md`, `docs/README.md` | Báo cáo và chỉ mục tài liệu |
| `artifacts/checks/AUDIENCE_PHASE_5_CHECKS.json` | Gate tổng hợp, source fingerprints và ghi chú kiểm tra layout cuối |
| `artifacts/checks/AUDIENCE_PHASE_5_LAYOUT_CHECKS.json`, `artifacts/checks/AUDIENCE_UI_BROWSER_CHECKS.json` | Bằng chứng kiểm tra lại UI/layout và browser Studio hiện hành |

## UI và điều khiển

Một CSS block riêng: canvas `#0E0E10`, card `#18181B`, accent `#9146FF`, border `#2A2A2E`, chữ chính `#EFEFF1`, chữ phụ `#ADADB8`. Trạng thái có nhãn chữ đi cùng màu. Header gọn và layout wide 65/35; chat cao 460px tự cuộn bằng container native, tối đa 15 tin, giờ HH:MM, màu persona, reply context và badge STREAMER.

Ba tab **Tài khoản (3)**, **Nhân vật & Kênh**, **Nhịp & Chi phí**; mỗi slot một nút hành động chính, persona trong expander, hai thanh tiến độ tin/thời lượng. Cue tối đa 600 ký tự. Thao tác dùng toast; lỗi cần chú ý có thông báo an toàn trên trang.

Animation chat nhẹ tôn trọng `prefers-reduced-motion`. Không thêm font, CDN hoặc GSAP remote; Chatbot giữ GSAP/Matrix độc lập. Fragment khoảng 2 giây chỉ đọc status/feed local khi worker chạy, không tạo client hoặc polling GPU. Config/OAuth khóa khi worker chạy. Listen/LIVE tự điền Game/Title trong bộ nhớ UI từ snapshot local; cập nhật này không tự ghi file cấu hình. Đóng trang không dừng worker.

## Mặc định an toàn

Mở UI chỉ đọc file, không tự OAuth, kết nối chat, gọi model hoặc Start worker. Metadata tài khoản đọc local có giới hạn byte, không cần Client ID và không tạo token lock chỉ để hiện thẻ. Không hiển thị raw token, JSON/dict hoặc stacktrace.

OAuth chỉ bắt đầu khi bấm đúng slot. Link chỉ nhận `https://id.twitch.tv/oauth2/authorize`; người dùng tự mở trình duyệt và Authorize. Token tiếp tục tách ba file `.secrets/twitch_slot_{1,2,3}.json`, không có form password.

Start mặc định ghi/chạy `dry_run=true`, `live_confirmed=false`, `allow_live=false`, không nghe Twitch. Listen cần Start chủ động, vẫn 0 request Modal và 0 tin gửi. Checkbox LIVE mặc định False, độc lập cấu hình cũ; được tiêu thụ sau mỗi Start kể cả lỗi, xóa khi Save, Stop hoặc đổi workspace. Save luôn ghi bản nháp dry-run; Start dùng cả thiết lập chưa Save.

Renderer dùng `html.escape` cho tên, nội dung, reply và ngữ cảnh động; CSS color chỉ nhận hex hợp lệ. Bot LIVE áp màu bằng ID từ metadata, không dựa riêng vào display name của viewer. Không sửa backend Phase 1–4, `.env`, token hoặc cấu hình thật trong triển khai/test. L4 + Q4_K_M + llama-server CUDA + Modal Volume v2 và min0/max1/scaledown120 giữ nguyên. Chatbot giữ lịch sử và routing cũ.

## Review và Verification Gate 5

Review độc lập đã kiểm tra escape, OAuth URL, metadata local, fresh LIVE acknowledgement, fragment và routing. Các lỗi được phát hiện và sửa trước bàn giao:

- Cận dưới weight của UI nay cho cấu hình hợp lệ `weight < 0.1` render được; `weight=0` vẫn bị config validation từ chối.
- Màu chữ nút primary được chỉnh rõ trên nền tím; mẫu tương phản đo trong browser thấp nhất **4.64:1**. Đây là kết quả các mẫu kiểm tra, không phải chứng nhận toàn bộ ứng dụng.
- Toast chỉ trong Studio chuyển về góc dưới bên phải để không che Resume.
- Chừa khoảng trống cho toolbar/header native của Streamlit: padding trên Studio từ 1.5rem lên 3.5rem; thêm kiểm tra không che header ở desktop và mobile.

| Nhóm kiểm tra | Kết quả thực tế |
|---|---|
| Toàn bộ unit suite `test_*.py` | **423/423 PASS**, 0 failure/error/skipped/egress |
| UI AppTest/renderer/metadata — là một phần của 423 test | **47/47 PASS** |
| Hồi quy Chatbot | **9/9 checks PASS** |
| Hồi quy Twitch V1 | **7/7 checks PASS** |
| Browser Chatbot/Twitch V1 hiện có | **18/18 checks PASS** |
| Browser Studio cuối | **16/16 checks PASS** |
| Compile, fingerprint backend Phase 4, dry-run sample, ignore rules, dependency floor | **PASS** |

Browser Studio xác nhận palette, ba tabs/slot cards, tỷ lệ desktop khoảng **65.4/34.6**, chat **460px**, escape/XSS, reply/badge, autoscroll xuống tin mới, local fragment, controls/Cue giả lập, điều hướng/xóa LIVE consent, labels/focus, mobile không tràn ngang, reduced motion, không request ngoài và server QA đã dừng.

Sau lượt gate tổng hợp 423 test, kiểm tra trực quan desktop/mobile phát hiện header native che phần trên Studio. Sau sửa padding và thêm hai browser checks, đã chạy lại **47 test UI bị ảnh hưởng** cùng **16 browser checks Studio** và đều PASS. **376 unit test còn lại không chạy lặp lại**: source liên quan được đối chiếu fingerprint và giữ nguyên. Artifact tổng hợp ghi rõ chuỗi bằng chứng này ở `post_gate_layout_review`; artifact layout riêng và `artifacts/logs/AUDIENCE_PHASE_5_LAYOUT_RECHECK.log` lưu lần kiểm tra bổ sung. Không trình bày đây là một lượt chạy lại toàn bộ suite sau thay đổi CSS cuối.

Đã xem trực quan [ảnh desktop](../../artifacts/screenshots/audience/studio-desktop.png) và [ảnh mobile](../../artifacts/screenshots/audience/studio-mobile.png). Source UI cuối có SHA-256 `8ab880b0ab2d9c182e0f44b6c66ff78fc6088d8f8f4a09da9aa957129095c63d`, khớp artifact.


```powershell
.venv\Scripts\python.exe tests/verify_audience_phase5.py
```

Gate 4 aggregate là runner lịch sử có assertion UI chưa tồn tại; dùng runner Gate 5 hiện hành. Các unit test config, auth, orchestrator và worker vẫn nằm trong toàn bộ `test_*.py` được runner mới chạy.

## Nghiệm thu thủ công

Lượt này không tự OAuth, đọc/gửi Twitch thật, gọi Modal/GPU hoặc deploy: **0 request Modal**, không khởi động worker với dependency production. Browser QA chỉ dùng dữ liệu giả và loopback, không phải E2E bằng tài khoản thật; các server QA đã được dừng sau kiểm tra. Có thể tự mở Studio, thử offline trước rồi OAuth/Listen/LIVE theo guide khi muốn.

Usage/billing/scale-to-zero là manual gate: mở UI không gửi request GPU mới nhưng không tắt một GPU đã chạy từ trước. Chủ dự án chưa cần thực hiện bước đăng nhập hay cấp key chỉ để nghiệm thu bộ test offline.
