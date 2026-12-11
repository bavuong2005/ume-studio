# Virtual Audience — Báo cáo Phase 1

> **Tài liệu lịch sử — lưu trữ ngày 11/12/2026.** Nội dung phản ánh thiết kế hoặc kiểm chứng tại thời điểm triển khai, không phải đặc tả hiện hành. Các yêu cầu giữ Hacker/Matrix và chuyển Hacker ↔ Pastel đã được thay thế bởi [đặc tả giao diện hiện hành](../UI_SPEC.md).

Ngày 07/12/2026. **Verification Gate 1: PASS. Dừng tại Phase 1; chưa triển khai Phase 2–5.**

## Tài liệu đã đọc và đổi tên

Đã đọc toàn bộ hai tài liệu trước khi viết code, giữ nguyên nội dung thiết kế và lộ trình 5 Phase:

- `technical_specification_twitch_3_account_ai_orchestrator_ui_ux.md` → [VIRTUAL_AUDIENCE_SPEC.md](VIRTUAL_AUDIENCE_SPEC.md).
- `detailed_implementation_plan_twitch_3_account_ai_orchestrator_ui_ux.md` → [VIRTUAL_AUDIENCE_PLAN.md](VIRTUAL_AUDIENCE_PLAN.md).

Cả hai nằm trong `docs/`. Không thay bằng kiến trúc Twitch Assistant V1 cũ; module mới độc lập trong `twitch_audience/`.

## File tạo/sửa

| File | Thay đổi |
|---|---|
| `twitch_audience/__init__.py` | Tạo package, không khởi chạy hay kết nối gì khi import |
| `twitch_audience/config.py` | `BotSlotConfig`, `AudienceConfig`, validate, load/save, fallback và atomic writer |
| `config/twitch_audience.example.json` | Đủ schema, ba persona tiếng Việt tương phản, đúng ba mã màu; dry-run mặc định |
| `tests/test_audience_config.py` | 35 test offline; chặn socket và chỉ dùng thư mục tạm/sample non-secret |
| `.gitignore` | Thêm `artifacts/audience/`, `config/twitch_audience.json`; giữ `.secrets/` đã có |
| `.env.example` | Ghi rõ một Twitch app dùng chung cho ba slot PKCE; ID/secret để trống, redirect đúng `http://localhost:8765/callback`; không lặp biến |
| `docs/README.md` | Thêm liên kết spec, plan và báo cáo hướng mới |
| `docs/VIRTUAL_AUDIENCE_PHASE_1.md` | Báo cáo này |
| `artifacts/checks/AUDIENCE_PHASE_1_CHECKS.json` | Kết quả Gate 1, kiểm tra schema/compile/ignore/env và hồi quy Chatbot |

Không sửa `local_app/app.py`, không tạo UI mới hay các module Phase 2–5. Không tạo file cấu hình thật, token thật hoặc worker.

## Hợp đồng cấu hình

`AudienceConfig` giữ đầy đủ field trong Plan. Mặc định: `dry_run=true`, `live_confirmed=false`, Burst 3–6 tin, cách nhau 20–45 giây, Rest 4–8 phút, 60 tin/phiên, 90 phút, 350 ký tự và 90 output tokens. Cấu hình này chưa thực thi pacing, inference hay gửi tin; những phần đó thuộc Phase sau.

`BotSlotConfig` có `slot_id`, `display_name`, `color_hex`, `personality`, `enabled`, `weight`. Luôn đủ `slot_1`, `slot_2`, `slot_3`, không trùng; màu mẫu `#00E676`, `#FF6B6B`, `#38BDF8`. Có thể tắt cả ba slot trong bản nháp; worker về sau phải kiểm tra slot hoạt động khi Start.

Các giới hạn hiện thực để loại số âm, sai kiểu, NaN/Infinity và cấu hình không hữu hạn:

| Trường | Khoảng hợp lệ |
|---|---|
| burst_min_msgs / burst_max_msgs | Số nguyên 1–20, min ≤ max |
| min_interval_s / max_interval_s | 15–3600 giây, min ≤ max |
| rest_min_minutes / rest_max_minutes | 2–120 phút, min ≤ max |
| max_messages_per_session | Số nguyên 1–200 |
| max_duration_minutes | 1–1440 phút |
| max_reply_chars | Số nguyên 1–350 |
| llm_max_tokens | Số nguyên 1–90 |
| weight | >0 và ≤100; dùng enabled để tắt slot |
| display_name / personality | Không rỗng, tối đa 60 / 2000 ký tự |
| game_name / stream_title | Chuỗi tối đa 200 / 500 ký tự |
| blocked_terms | List ≤200 literal terms không trắng/rỗng, mỗi mục ≤100 ký tự |

Spec đặt trần cứng 350 ký tự trong khi Plan ghi validate ≤450. Phase 1 chọn giới hạn chặt hơn **350 theo Spec**. Các trần hữu hạn bổ sung ở bảng trên không tăng mặc định chi phí. Lớp cấu hình không coi blocklist là bộ kiểm duyệt hoàn chỉnh.

Tên kênh là login chữ thường/số/underscore, tối đa 25 ký tự. Chỉ bản nháp dry-run được để kênh rỗng để hỗ trợ mô phỏng offline; LIVE cần tên kênh. Việc cấu hình có `dry_run=false` chưa cấp quyền chạy LIVE; kiểm tra đồng ý/Start thuộc Phase 4–5.

### Load/save/fallback

- `load_config(path)` trả mặc định mới nếu file chưa tồn tại, không tạo file/thư mục. JSON hợp lệ có thể chỉ chứa một phần field; field thiếu dùng default an toàn.
- File sai JSON, sai kiểu/biên, trùng khóa hoặc field lạ bị từ chối bằng `ValueError` chung, không echo giá trị. Token/password không thuộc schema.
- `load_config(path, fallback=True)` trả cấu hình mới với dry-run bật và live_confirmed tắt; giữ nguyên file lỗi để người dùng sửa. Không tự fallback im lặng ở đường mặc định.
- `save_config(config, path)` validate trước mọi ghi đĩa; xuất đúng schema UTF-8. Temp file cùng thư mục/tên unique, `os.replace` tối đa 5 lần, nghỉ 20 ms giữa các lần PermissionError; thất bại giữ file gốc và dọn temp.

## Verification Gate 1

- **35/35 unit test PASS**, 0 lỗi, 0 thất bại; thời gian lượt chạy 0,226 giây.
- **9/9 kiểm tra Chatbot hiện có PASS**, dùng client mock, không gọi mạng thật.
- Compile package và test PASS; sample đầy đủ, đúng màu/Unicode/default PASS.
- Ignore patterns và biến `.env.example` PASS; chưa có module Phase 2–5 hoặc token/config thật được tạo bởi Phase này.

Kết quả máy đọc được: `artifacts/checks/AUDIENCE_PHASE_1_CHECKS.json`.

Lệnh chạy Gate 1 từ root dự án:

```powershell
.venv\Scripts\python.exe -m unittest discover -s tests -p "test_audience_config.py" -v
```

Kiểm tra hồi quy Chatbot:

```powershell
.venv\Scripts\python.exe tests/verify_ui.py
```

## Bước thủ công và điểm dừng

**Không cần đăng nhập hay cấu hình tài khoản ở Phase 1.** Không gọi Twitch/Modal, không mở OAuth browser, không tải model, deploy hoặc chạy GPU; giữ nguyên L4/Q4_K_M/llama-server/Volume v2 và scale-to-zero hiện có.

Chờ chủ dự án xác nhận mới sang **Phase 2: OAuth PKCE cho ba slot và Twitch transport**. Token tương lai tách riêng `.secrets/twitch_slot_1.json`, `.secrets/twitch_slot_2.json`, `.secrets/twitch_slot_3.json`; Phase 1 chưa tạo các file đó. Twitch Dark Studio 65/35, ba tab, màu tím và escape HTML thuộc Phase 5, chưa triển khai sớm.
