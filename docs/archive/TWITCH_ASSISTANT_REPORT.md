# Twitch Assistant V1 — Báo cáo triển khai

> **Tài liệu lịch sử — lưu trữ ngày 11/12/2026.** Nội dung phản ánh thiết kế hoặc kiểm chứng tại thời điểm triển khai, không phải đặc tả hiện hành. Các yêu cầu giữ Hacker/Matrix và chuyển Hacker ↔ Pastel đã được thay thế bởi [đặc tả giao diện hiện hành](../UI_SPEC.md).

Ngày 07/12/2026. Đối chiếu [đặc tả V1.1](TWITCH_ASSISTANT_SPEC.md) và [kế hoạch 6 Phase](TWITCH_ASSISTANT_PLAN.md).

## Trạng thái

Đã triển khai mã nguồn cho một tài khoản bot và một kênh Twitch, tích hợp bảng điều khiển vào Streamlit. Bộ unit test offline vừa chạy: **134/134 PASS**. AppTest đạt **7/7 mục Twitch**, **9/9 mục Chatbot**; Chromium đạt **18/18 mục**, gồm desktop và mobile 390 px. Gate 1–6 tự động đã đạt; Gate 6 thủ công vẫn chưa chạy.

Chưa thực hiện OAuth với tài khoản thật, đọc/gửi Twitch thật hoặc gọi/deploy Modal trong quá trình phát triển tính năng. Manual gate chưa được nghiệm thu. Giữ nguyên Gemma GGUF Q4_K_M, llama-server CUDA, L4, Modal Volume v2 và cấu hình scale hiện có.

## Đã bổ sung theo review

- Hard system prompt dành cho chat công khai; persona/FAQ chỉ là dữ liệu bổ trợ. Không cấp tool cho model.
- Bỏ khối `<think>` hoàn chỉnh, lồng nhau hoặc chưa đóng. Blocklist literal kiểm tra toàn bộ output nhìn thấy trước khi cắt; `blocked_output` không gửi và không vào history.
- Mặc định 150 output tokens, temperature 0.7, repeat penalty 1.2, thinking tắt. Đường Twitch dùng HTTP timeout 110 giây, SDK retries 0, không health polling; Chatbot thường giữ mặc định riêng.
- EventSub asyncio tách khỏi consumer thread LLM; cold start không chặn nhận/keepalive. Stop bỏ queue, kiểm tra marker ngay trước send, giữ singleton đến khi request đang chạy kết thúc.
- PKCE S256, callback loopback có hạn, kiểm tra state/client/scopes/user; refresh xoay token dưới file lock. Token chỉ nằm local trong `.secrets/`.
- Subscribe sau welcome trong ngân sách 9 giây có hủy async; reconnect chờ welcome mới trước khi đóng socket cũ, không subscribe lại; revocation dừng worker.
- Parse `is_sent`, giữ `drop_reason.code` đã giới hạn định dạng trong metadata để tra lỗi; không coi HTTP 200 là gửi thành công. Không tự resend khi timeout/5xx/429 có kết quả không chắc chắn. Trung hòa lệnh đầu câu `/` hoặc `.`.
- Schema config canonical, kiểm tra kiểu/giới hạn và alias cũ rõ ràng. Atomic write bằng temp cùng thư mục/tên unique, retry `PermissionError` 5 lần cách 20 ms. Singleton dựa trên khóa OS đa nền tảng.
- Status có schema; event log tối đa 500 dòng metadata, không lưu toàn bộ chat/câu trả lời hoặc raw exception. Test cả nhả lock khi ghi trạng thái lỗi.
- Từ chối Shared Chat khi LIVE, kiểm tra trước generate/send, bỏ tin có source khác kênh; hướng dẫn nêu rõ race còn lại.

## File đã tạo hoặc sửa

| Nhóm | File | Vai trò |
|---|---|---|
| Package Twitch | `twitch_bot/__init__.py`, `config.py`, `auth.py`, `api.py`, `engine.py`, `service.py`, `__main__.py` | Config, OAuth/token, EventSub/Helix, routing/safety, worker/CLI |
| UI/LLM | `local_app/twitch_ui.py`, `local_app/app.py`, `local_app/client.py` | Panel Twitch, chọn workspace, client lazy với timeout/retry riêng |
| Thiết lập | `config/twitch_bot.example.json`, `.env.example`, `.gitignore` | Sample non-secret, biến Twitch, ignore token/runtime/config thật |
| Dependency | `pyproject.toml`, `uv.lock` | `websockets`, `filelock` và dependency lock |
| Unit test | `tests/test_twitch_config.py`, `test_twitch_transport.py`, `test_twitch_engine.py`, `test_twitch_service.py` | Fake transport/LLM/process, thư mục tạm |
| UI test | `tests/verify_twitch.py`, `tests/verify_twitch_ui.py`, `tests/browser_app.py`, `tests/verify_ui.py`, `tests/verify_ui_browser.py` | AppTest Twitch, hồi quy Chatbot, Playwright fixture |
| Tài liệu | `docs/TWITCH_ASSISTANT_SPEC.md`, `TWITCH_ASSISTANT_PLAN.md`, `USER_GUIDE.md`, `TWITCH_ASSISTANT_REPORT.md`, `docs/README.md` | Thiết kế, kế hoạch, hướng dẫn và báo cáo tập trung |

Runtime tách khỏi tài liệu: `config/twitch_bot.json` là cấu hình thật được UI lưu; `.secrets/` chứa token; `.logs/twitch/` chứa lock/log; `artifacts/twitch/` chứa status/events/stop marker. Không đưa token vào Markdown, CLI args hoặc sample.

## Verification Gate

| Gate | Phạm vi | Kết quả tự động |
|---|---|---|
| 1 | Config/type/bounds, canonical/legacy, atomic/retry Windows | **23/23 PASS** — `test_twitch_config.py` |
| 2 | PKCE/state/refresh, EventSub deadline/reconnect/revocation, send/drop/Shared Chat | **36/36 PASS** — `test_twitch_transport.py` |
| 3 | Admission, TTL/quota/memory, prompt/output safety, dry-run/stop | **51/51 PASS** — `test_twitch_engine.py` |
| 4 | Singleton/lifecycle, lazy LLM, stop, receiver responsive, consent/logs/status | **24/24 PASS** — `test_twitch_service.py` |
| 5 | AppTest Twitch/Chatbot, browser desktop/mobile | **7 + 9 AppTest, 18 browser checks PASS** |
| 6 tự động | Regression, compile (có hỗ trợ UTF-8 BOM), UTF-8 docs, ignore patterns, ảnh UI | **PASS** — kết quả tổng hợp ở `artifacts/checks/TWITCH_CHECKS.json` |
| 6 thủ công | OAuth thật → dry-run thật → LIVE một câu → Stop → usage/scale-zero | **CHƯA CHẠY** — chủ dự án tự làm |

Tổng 134 test lấy từ lần discovery thực tế. Transport dùng callback HTTP loopback local và remote giả; không đăng nhập Twitch thật. AppTest/browser dùng fixture, không chứng minh integration live đã pass.

Kiểm tra offline từ root:

```powershell
# Chạy toàn bộ gate offline và xuất JSON tổng hợp
.venv\Scripts\python.exe tests/verify_twitch.py

# Hoặc chạy từng nhóm
.venv\Scripts\python.exe -m unittest discover -s tests -p "test_twitch_*.py" -v
.venv\Scripts\python.exe tests/verify_twitch_ui.py
.venv\Scripts\python.exe tests/verify_ui.py
.venv\Scripts\python.exe tests/verify_ui_browser.py
```

Kết quả QA ở `artifacts/checks/`, ảnh ở `artifacts/screenshots/`. Runner `tests/verify_twitch.py` đã ghi `artifacts/checks/TWITCH_CHECKS.json` từ kết quả thật. Sau khi sửa audit để đọc UTF-8 BOM, chỉ bước audit được chạy lại; các kết quả unit/AppTest/browser đạt ở cùng lượt được giữ nguyên. Ảnh `twitch-desktop.png`, `twitch-controls.png`, `twitch-mobile.png` đã được xem để đối chiếu bố cục và tương phản. Thư mục hiện không có Git repository; chỉ kiểm tra ignore patterns/file, không báo `git status` đã pass.

## Những bước bạn cần tự làm

1. Theo [Hướng dẫn sử dụng](../USER_GUIDE.md#twitch-assistant), đăng ký Twitch app; điền Client ID/redirect và secret tùy loại app trong `.env` local, giữ nguyên cấu hình Modal đã có.
2. Mở Streamlit, chọn Twitch, bắt đầu OAuth và đăng nhập đúng tài khoản bot. Không gửi mật khẩu/token trong chat.
3. Lưu tên kênh, persona, FAQ, blocklist; giữ dry-run để xác nhận nhận đúng lệnh bằng tài khoản viewer khác. Preview offline chỉ kiểm tra giao diện/routing mẫu.
4. Khi sẵn sàng kiểm tra có phí, dừng dry-run, tắt Shared Chat, lưu LIVE, tick đồng ý gửi công khai rồi thử đúng một câu. Agent chưa chạy thao tác này.
5. Bấm Dừng, chờ stopped; tự kiểm tra Twitch không gửi tiếp, Modal Usage và scale-to-zero. Giữ spending limit đã thiết lập.

## Giới hạn trước LIVE

Blocklist/hard prompt chỉ giảm rủi ro, không phải kiểm duyệt hoàn chỉnh; model CRACK vẫn có thể bị prompt injection hoặc phát sinh nội dung không phù hợp. V1 gửi tự động, chưa có bước người thật duyệt từng câu.

User Access Token không hỗ trợ `for_source_only`; Shared Chat có thể lan tin sang kênh đối tác. Check trước gửi không nguyên tử với việc Twitch thay đổi phiên: không bật Shared Chat khi chạy LIVE.

Quota phiên/giờ reset khi restart worker, không thay thế spending limit. HTTP timeout không giới hạn cứng tổng thời gian GPU. Stop không thu hồi request đã gửi/chi phí đã dùng; Modal còn áp dụng thời gian idle trước scale-down.

Đóng tab hoặc tắt Streamlit không dừng worker riêng. Dùng nút Dừng hoặc `python -m twitch_bot stop`; không kill hàng loạt Python hoặc xóa lock đang dùng.
