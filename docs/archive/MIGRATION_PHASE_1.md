# MIGRATION — Phase 1 / Stop & Verify Gate 1

> **Tài liệu lịch sử — lưu trữ ngày 11/12/2026.** Nội dung phản ánh thiết kế hoặc kiểm chứng tại thời điểm triển khai, không phải đặc tả hiện hành. Các yêu cầu giữ Hacker/Matrix và chuyển Hacker ↔ Pastel đã được thay thế bởi [đặc tả giao diện hiện hành](../UI_SPEC.md).

Ngày: 2026-12-08. Chỉ triển khai backend. **Dừng trước Phase 2.**

## Thay đổi

- `server.py`: FastAPI, REST/SSE, session cookie HttpOnly/SameSite Strict, same-origin policy, static mount chỉ vào `web/`.
- `backend_adapter.py`: session chat RAM có khóa, queue SSE hữu hạn, hủy cooperative, lazy OAuth managers, wrapper trực tiếp các module Python hiện có.
- `pyproject.toml`, `uv.lock`: thêm FastAPI và uvicorn[standard], đồng bộ bằng `.tools/uv/uv.exe sync`. Giữ Streamlit và toàn bộ UI cũ.
- `tests/test_migration_backend.py`: 7 kiểm thử offline cho API mới.
- Không sửa `local_app/client.py`, `twitch_audience/`, `twitch_bot/`, `modal_infra/` hoặc định dạng config/token.

## Danh sách API

| Phương thức | URL | Nối tới |
|---|---|---|
| GET | `/api/gpu/status` | snapshot RAM, không gọi health/Modal; trả unknown nếu chưa Wake |
| POST | `/api/gpu/wake` | ModalLLMClient.check_server_health, threadpool; trạng thái waking/ready/unavailable |
| GET | `/api/chat/sessions` | phiên riêng cookie; messages, params, system_prompt, streaming |
| POST | `/api/chat/reset`, `/api/chat/stop` | xóa lịch sử/hủy job của phiên hiện tại |
| POST | `/api/chat/stream` | ModalLLMClient.stream_chat_completion; SSE start/token/done/error/stopped |
| GET | `/api/va/state` | snapshot + config + 3 OAuth metadata + feed local |
| GET | `/api/va/feed/stream` | SSE state mỗi 1.5 giây, đọc local trong thread |
| POST | `/api/va/start` | draft hiện tại + listen/live_ack → save_config/start_worker |
| POST | `/api/va/pause`, `/api/va/resume`, `/api/va/stop` | các hàm service tương ứng |
| POST | `/api/va/context` | submit_cue |
| POST | `/api/va/config` | merge config + validation, lưu dry-run, không lưu consent |
| POST | `/api/va/oauth/connect/{slot}`, `/api/va/oauth/disconnect/{slot}` | AudienceAuth; slot_1/slot_2/slot_3 |
| POST | `/api/va/oauth/refresh` | đọc lại metadata local, không remote-refresh token |
| GET | `/api/twitch/state` | snapshot/config/OAuth local |
| GET, POST | `/api/twitch/config` | đọc/lưu config, giữ field ẩn và schema disk hiện có |
| POST | `/api/twitch/preview` | format_reply offline |
| POST | `/api/twitch/start`, `/api/twitch/stop` | config đã lưu, live_ack khi LIVE, service start/stop |
| POST | `/api/twitch/oauth/prepare`, `/api/twitch/oauth/revoke` | AuthManager.begin/disconnect; revoke xóa local theo UI cũ |

Payload config dùng `{ "config": { ... } }` với tên field Python trong dataclass. Start VA thêm `listen`, `live_ack`; Start Twitch nhận `live_ack`. Context nhận `text`, preview nhận `question`. Chat nhận `message`, history tùy chọn, system_prompt, params; xem schema đầy đủ ở `/docs` và `/openapi.json`.

## Kết quả xác minh

- `python tests/test_migration_backend.py`: **7/7 PASS**. Chặn HTTP transport thật; mock GPU/Twitch/worker, dùng thư mục tạm cho config. Kiểm tra trạng thái local-only, session isolation, SSE thành công/lỗi, stop/reset trong lúc chờ mạng, không commit partial history, config field ẩn, LIVE acknowledgment, dispatch pause/resume/stop/context/OAuth, origin boundary và shutdown không stop worker.
- `python -m unittest discover -s tests -p 'test_*config.py'`: **58 PASS**.
- `python -m unittest discover -s tests -p 'test_twitch_service.py'`: **24 PASS**.
- Chạy **uvicorn server:app --reload** thật trên loopback/cổng trống: import và startup thành công. GET `/`, ba API trạng thái, chat sessions, openapi đều **200 JSON**. GPU status là **unknown**, không Wake. `/static/missing.js` trả **404** khi chưa có frontend.
- Log startup/smoke: `.logs/migration_phase1_uvicorn.log`. Đã dừng cây tiến trình server kiểm thử.
- Không chạy live OAuth, gửi Twitch chat hoặc gọi GPU thật. Các hành động có tác dụng bên ngoài được kiểm tra bằng mock; chưa xác nhận end-to-end với dịch vụ thật.

## Contract và giới hạn để Phase 2 sử dụng

- Một API process; chat/OAuth pending trong RAM, không dùng nhiều uvicorn workers. Reload/restart mất chat RAM và hủy callback pending; worker subprocess vẫn độc lập.
- Cookie phiên được tạo qua GET sessions hoặc chat/reset/stop/stream; frontend nên GET sessions trước khi chat và dùng credentials cùng origin. Không liệt kê phiên của trình duyệt khác.
- Mỗi phiên chỉ có một job chưa kết thúc. Stop/Abort ngừng phát token, hủy commit và yêu cầu producer đóng generator. SDK đồng bộ đang chờ mạng chỉ dừng cooperative khi read trả về hoặc hết timeout (client hiện có 180s và health retry); không cam kết ngắt GPU tức thì. Retry trong lúc job cũ chưa đóng trả 409. Reset xóa lịch sử ngay.
- Lịch sử chỉ commit sau lượt thành công đầy đủ. Stream có hàng đợi hữu hạn để tránh tăng RAM khi browser chậm. Params/system_prompt lưu theo phiên; theme/form draft phía frontend thuộc Phase 2.
- GET GPU status là cached result, không phải bằng chứng GPU đang sống ở thời điểm đọc; checked_at giúp UI thể hiện độ cũ. Wake trả kết quả thật, không dựng progress giả.
- OAuth factory chỉ chạy khi người dùng gọi connect/prepare/disconnect. State đọc metadata local đã lọc, không đưa token vào JSON. Audience/V1 chia sẻ callback port nên bắt đầu luồng mới hủy pending flow cũ.
- Mặc định same-origin, không mở CORS wildcard. Dùng loopback để chạy app local. Static chỉ phục vụ web/, không expose root/config/.secrets.
- `/` hiện trả JSON thông báo Phase 1. Chưa tạo web/index.html/CSS/JS/vendor; static sẽ phục vụ file khi Phase 2 tạo web/.
- Checkout hiện không có thư mục `.git` khả dụng; không thể dùng git diff/status để xác minh. Các file lõi không được ghi bởi các lệnh triển khai của Phase 1.

## Stop & Verify Gate 1

- [x] `uvicorn server:app --reload` khởi chạy không lỗi import.
- [x] API trạng thái trả JSON 200, không đánh thức GPU hoặc gọi Twitch.
- [x] SSE và endpoint worker/OAuth/config nối vào module Python hiện có; kiểm thử offline PASS.
- **DỪNG. Chờ người dùng duyệt trước Phase 2.**

Lệnh chạy trong PowerShell:

```powershell
.\.venv\Scripts\python.exe -m uvicorn server:app --reload --host 127.0.0.1 --port 8000
```
