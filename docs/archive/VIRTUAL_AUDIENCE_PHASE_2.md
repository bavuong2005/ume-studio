# Virtual Audience — Báo cáo Phase 2

> **Tài liệu lịch sử — lưu trữ ngày 11/12/2026.** Nội dung phản ánh thiết kế hoặc kiểm chứng tại thời điểm triển khai, không phải đặc tả hiện hành. Các yêu cầu giữ Hacker/Matrix và chuyển Hacker ↔ Pastel đã được thay thế bởi [đặc tả giao diện hiện hành](../UI_SPEC.md).

Ngày 07/12/2026. **Verification Gate 2: PASS — 73/73 test offline.** Theo xác nhận mới nhất của chủ dự án, sau Gate 2 tự chuyển sang Phase 3; chưa triển khai Phase 4–5.

## Phạm vi và file tạo

Đối chiếu [Spec](VIRTUAL_AUDIENCE_SPEC.md) và [Plan 5 Phase](VIRTUAL_AUDIENCE_PLAN.md), Phase 2 cung cấp OAuth PKCE độc lập cho ba slot, một listener EventSub và ba danh tính gửi tin. Tái sử dụng các primitive PKCE, token refresh/atomic lock và vòng đời EventSub đã kiểm thử trong `twitch_bot/`; không sửa các module cũ.

| File | Vai trò |
|---|---|
| `twitch_audience/auth.py` | Adapter ba slot, helper OAuth/refresh/validate/disconnect và snapshot metadata |
| `twitch_audience/api.py` | HelixClient, MultiSlotHelix, EventSubClient và cache game/title |
| `tests/test_audience_auth_api.py` | Entry point đúng Gate 2 trong Plan |
| `tests/audience_auth_cases.py` | 35 test auth; tên không bắt đầu test_ để discovery không chạy lặp |
| `tests/audience_transport_cases.py` | 38 test Helix/routing/EventSub, được entry point import |
| `artifacts/checks/AUDIENCE_PHASE_2_CHECKS.json` | Kết quả thật, số test, thời gian, SHA-256 source và điểm chuyển Phase |
| `docs/VIRTUAL_AUDIENCE_PHASE_2.md`, `docs/README.md` | Báo cáo và mục lục |

Không thêm dependency, không sửa `local_app/app.py` hoặc cấu hình Modal.

## Xác thực ba slot

`AudienceAuth(settings, secrets_dir=..., http_client=...)` tạo provider lười cho từng slot. Chỉ nhận `slot_1`, `slot_2`, `slot_3`; không ghép đường dẫn từ dữ liệu tùy ý. Kho token production dự kiến:

- `.secrets/twitch_slot_1.json`
- `.secrets/twitch_slot_2.json`
- `.secrets/twitch_slot_3.json`

`start_oauth_flow(slot_id)` trả URL để người dùng tự mở/Authorize, không tự mở browser. Mỗi flow có state ngẫu nhiên và PKCE S256 riêng; callback loopback có hạn 180 giây. Cổng dùng chung nên kết nối lần lượt; chuyển slot sẽ hủy flow trước. Store của flow đã hủy từ chối lưu token từ callback muộn, kể cả sau disconnect.

Có `provider`, `load_slot_token`, `validate_slot_token`, `refresh_slot_token`, `disconnect_slot`, `snapshot`, `close`; module helpers chỉ tải settings sau thao tác rõ ràng. `load_slot_token` là API nội bộ chứa secret, tuyệt đối không render/log dict đó. Snapshot chỉ có slot/status/login/user_id/message đã lọc, không URL/state/token. Snapshot connected là thông tin local, không thay thế bước validate thực khi Start.

Token được validate client/scopes/identity lúc dùng đầu tiên, sau khoảng 3500 giây và refresh gần hết hạn; chỉ tài khoản của slot đó được phép giữ danh tính qua refresh. Token store ghi atomic/retry Windows dưới OS lock. File token là plaintext local, không mã hóa; bảo vệ tài khoản Windows và `.secrets/`. Không có form password.

## Helix, listener và ngữ cảnh kênh

- `HelixClient` cố định một provider. `get_user_by_login` resolve login; `get_channel_info` đọc game/title và cache tối đa 900 giây theo kênh. Đọc lại là lazy khi caller yêu cầu sau TTL hoặc force; lịch polling thực thuộc worker Phase 4. Không tạo timer hoặc gọi mạng khi import/render.
- `send_chat_message(sender_token, broadcaster_id, sender_id, message, reply_parent_message_id)` từ chối token/sender_id không khớp provider, lệnh/mass mention, tin nhiều dòng hoặc quá 350 ký tự. `send_from_slot` chỉ dùng client được chọn, không chuyển sang tài khoản khác khi lỗi.
- `is_sent` phải là boolean true mới coi là gửi thành công. Drop chỉ giữ mã lý do có định dạng giới hạn; không trả raw provider error/body. Timeout/5xx/429 không tự gửi lại; explicit 401 được refresh một lần bằng chính provider.
- `MultiSlotHelix.listener_slot_id` ưu tiên slot 1 trong các slot đã kết nối/đang bật, rồi slot 2/3. `validate_identities()` là preflight rõ ràng, từ chối hai slot dùng cùng user_id; ba file riêng không đủ chứng minh ba tài khoản riêng.
- `EventSubClient` chỉ chạy một listener task cho một instance; socket thứ hai chỉ tồn tại tạm lúc handover. Identity chuẩn bị trước khi mở socket, POST subscribe async có ngân sách tổng 9 giây sau welcome (trong giới hạn 10 giây); timeout hủy request. HTTP timeout từng pha connect/read/write/pool là 2/5/1/1 giây.
- Handover chờ welcome mới trước khi đóng socket cũ và không subscribe lại. Mất socket thông thường thì nối mới/subscription mới; keepalive, dedupe, revocation và stop được xử lý. Tin sai kênh hoặc nguồn Shared Chat ngoài kênh bị bỏ qua.

## Verification Gate 2

**73/73 PASS**, 0 failure, 0 error, 0 skipped: **35 auth + 38 transport**. Gate tổng hợp chạy 1,844 giây gồm discovery/compile/artifact; unittest thuần chạy 1,547 giây. Tất cả HTTP qua MockTransport, WebSocket/connect và callback server/thread giả lập; bài test chặn socket/DNS thật. Token test chỉ nằm trong thư mục tạm. Không dùng token/account production.

```powershell
.venv\Scripts\python.exe -m unittest discover -s tests -p "test_audience_auth_api.py" -v
```

Kết quả đã lưu `artifacts/checks/AUDIENCE_PHASE_2_CHECKS.json`. Hai nhóm case phụ được entry point import nên chỉ dùng lệnh trên khi chạy Gate 2, tránh tự discover cùng nhóm hai lần.

## Tích hợp về sau và manual gate

Phase 4 phải chọn các slot đã kết nối/đang bật, gọi `validate_identities()` trước LIVE, tạo đúng một EventSubClient, supply đúng identity map cho orchestrator và đóng client khi dừng. Việc giữ WS thông suốt khi LLM chạy thuộc cấu trúc worker ở Phase 4, không có network worker tự khởi động ở Phase này. Shared Chat cần guard trước LIVE để tránh lan tin qua kênh khác với User Token.

Chưa thực hiện OAuth thật, đọc/gửi Twitch thật hoặc gọi Modal. Người dùng chưa cần đăng nhập ở bước này; giao diện mới thuộc Phase 5. Mặc định dry-run của Phase 1 giữ nguyên. Tự động chuyển sang Phase 3 theo yêu cầu; dừng sau Gate 3.

Nguồn đối chiếu chính thức: [OAuth PKCE](https://dev.twitch.tv/docs/authentication/getting-tokens-oauth/), [validate token](https://dev.twitch.tv/docs/authentication/validate-tokens/), [EventSub WebSocket](https://dev.twitch.tv/docs/eventsub/handling-websocket-events/), [Helix API](https://dev.twitch.tv/docs/api/reference/).
