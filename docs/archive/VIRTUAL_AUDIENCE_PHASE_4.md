# Virtual Audience — Báo cáo Phase 4

> **Tài liệu lịch sử — lưu trữ ngày 11/12/2026.** Nội dung phản ánh thiết kế hoặc kiểm chứng tại thời điểm triển khai, không phải đặc tả hiện hành. Các yêu cầu giữ Hacker/Matrix và chuyển Hacker ↔ Pastel đã được thay thế bởi [đặc tả giao diện hiện hành](../UI_SPEC.md).

Ngày 07/12/2026. **Verification Gate 4: PASS — 64/64 test worker/CLI. Dừng trước Phase 5.**

Đã triển khai worker local độc lập, điều khiển bằng file và CLI theo [Spec](VIRTUAL_AUDIENCE_SPEC.md) / [Plan](VIRTUAL_AUDIENCE_PLAN.md). [Hướng dẫn chạy worker](../USER_GUIDE.md#worker-cli) có lệnh offline, status, pause/resume, cue và stop.

## File tạo hoặc sửa

| File | Thay đổi |
|---|---|
| `twitch_audience/service.py` | WorkerPaths/Dependencies, lifecycle, singleton, ba chế độ, listener/consumer/monitor, IPC, status/events/feed |
| `twitch_audience/__main__.py` | CLI run/status/stop và pause/resume/cue; lỗi chỉ có thông báo an toàn |
| `twitch_audience/orchestrator.py` | Chỉ thêm public API update_stream_context(game_name, stream_title), validate/replace dưới lock, giữ nguyên safety/caps |
| `tests/test_audience_service_ui.py` | 64 test offline độc lập cho service/CLI và phần tích hợp engine |
| `tests/verify_audience_phase4.py` | Runner Gate 4, hồi quy engine và hai panel hiện có; ghi kết quả thật |
| `docs/USER_GUIDE.md` | Hướng dẫn worker/CLI và các thao tác thủ công |
| `docs/VIRTUAL_AUDIENCE_PHASE_4.md`, `docs/README.md` | Báo cáo và chỉ mục hiện hành |
| `artifacts/checks/AUDIENCE_PHASE_4_CHECKS.json` | Số test, kết quả, audit và SHA-256 source hiện tại |

Không sửa `local_app/app.py`, không tạo `local_app/audience_ui.py`, không thêm dependency hoặc thay đổi pyproject/uv.lock. Không đổi L4/Q4_K_M/llama-server/Volume v2 hoặc min0/max1/scaledown120. `.env`, cấu hình thật và token thật không được chỉnh trong triển khai.

## Ba chế độ, mặc định an toàn

1. **Offline dry-run:** dry_run=true và không --listen; không tạo auth/HTTP client/EventSub/Modal client. Dùng ba persona mô phỏng tại local, vẫn tuân thủ pacing/caps.
2. **Listen dry-run:** chủ động --listen; cần OAuth thật và tên kênh, chỉ đọc Twitch. Không gọi LLM hoặc gửi tin.
3. **LIVE:** chỉ khi dry_run=false, live_confirmed=true và caller truyền allow_live=True (CLI --live) trong chính lần khởi động. Thiếu một điều kiện thì từ chối trước auth/SDK. --live không tự sửa cấu hình.

Chỉ client của slot đã kết nối/đang bật tham gia LIVE, preflight từ chối tài khoản trùng. Listener ưu tiên slot1 rồi fallback2/3; tạo đúng một EventSubClient. Worker truyền map user_id thật vào engine và phân vai bot/streamer/viewer bằng ID đã xác minh, không tin display name.

## Worker và concurrency

- OS FileLock tại `artifacts/audience/worker.lock`; lock kernel mới xác định worker sống, không dựa vào PID hay file còn tồn tại. launch.lock ngăn double Start.
- Parent không xóa marker hoặc ghi đè trạng thái trước khi child nắm worker lock. Root/config path được chuẩn hóa tuyệt đối trước khi detach child để không lệch thư mục theo cwd.
- Connected mode: main async EventSub; một consumer thread chạy tick/LLM/sender; monitor riêng đọc marker/cue khoảng100ms, publish khoảng500ms.
- Consumer chờ listener báo connected sau subscription trước khi chạy lượt. Maintenance async dùng to_thread để refresh game/title khoảng900giây, validate mọi slot khoảng3500giây; không đặt HTTP đồng bộ vào callback nhận WS.
- Context refresh chỉ đổi snapshot game/title trong engine, không ghi đè file cấu hình người dùng. Lịch, persona, quota, consent và dry_run được giữ nguyên đến lần chạy mới.

ModalLLMClient chỉ tạo ở lượt LIVE đến hạn: timeout110, max_retries0, retry_unavailableFalse; engine cung cấp max_tokens mặc định90, temperature0.85, top_p0.95, repeat_penalty1.2. Không health polling, không giữ GPU nóng bằng request nền. Stream được đóng trong finally, đầu ra capture tối đa16.384 ký tự; client đóng khi cleanup.

Shared Chat được kiểm tra fail-closed trước LIVE, trước model và trước send. Stop/pause/duration được kiểm lại sau request Shared Chat có thể chặn, ngay trước tạo SDK/gửi Helix. Auth/revocation hoặc lỗi không bảo đảm phạm vi sẽ dừng worker. Send timeout không tự chuyển sang tài khoản khác hoặc resend.

## Stop, Pause và Quick Cue

Stop ghi stop.marker, set Event, ngăn lượt mới và giữ singleton đến khi consumer lẫn monitor kết thúc. Không kill PID. Request đã gửi ra mạng không thể thu hồi; stop là hợp tác và có thể cần chờ in-flight kết thúc. Final publish và nhả lock chỉ diễn ra sau cleanup, tránh thread cũ ghi đè worker mới.

Pause/resume dùng pause.marker. Thời lượng phiên vẫn chạy khi pause. Cue inbox giữ tối đa32 bản ghi UTF-8, mỗi cue1–600 ký tự, TTL600giây, ID riêng; có khóa writer và atomic replace. Ngân sách byte128KiB đủ cho32 cue Unicode/control ở giới hạn. Từ chối surrogate không encode được; không echo chuỗi lỗi.

Cue trùng/hết hạn/không hợp lệ/trước phiên bị bỏ qua. Cue được nhận trong lúc load config hoặc OAuth startup vẫn được drain trước lượt đầu; reader lock chống hai luồng xử lý trùng. Cue là dữ liệu context, không phải lệnh system và không ghi body vào log.

## Runtime và quyền riêng tư

| File | Nội dung |
|---|---|
| `artifacts/audience/status.json` | Metadata whitelist: state/mode, kết nối, ID/login, counters, giới hạn, thời gian, mã lỗi và thông báo cố định |
| `artifacts/audience/events.jsonl` | Tối đa500 event metadata; không chat/prompt/cue/token/raw exception |
| `artifacts/audience/feed.json` | IPC chat công khai riêng, tối đa15 tin hợp lệ/fresh, reader TTL600giây; clear khi dừng sạch |
| `artifacts/audience/cue.jsonl` | Inbox cue hữu hạn; không nằm trong status/events |
| `artifacts/audience/stop.marker`, `pause.marker` | Điều khiển local |
| `artifacts/audience/worker.lock`, `launch.lock`, `cue.lock` | Các khóa OS/IPC |
| `.logs/audience/worker.log` | stdout/stderr an toàn của background CLI |

Atomic writer dùng temp unique cùng thư mục, replace tối đa5 lần với nghỉ20ms khi PermissionError trên Windows. Thất bại ghi cuối vẫn nhả OS lock. Snapshot trạng thái lỗi/cũ/null/array được lọc; status/stop không gọi mạng hoặc tạo runtime khi chưa có worker.

Feed và cue là plaintext IPC local, không phải kho lịch sử. Sau crash có thể còn snapshot trên đĩa; reader bỏ tin hết hạn. Không chia sẻ runtime/secrets. Token vẫn tách trong `.secrets/twitch_slot_{1,2,3}.json`, không nằm status/events/CLI arguments.

## Lỗi phát hiện và đã sửa trong review

- Monitor join có timeout có thể để thread cũ sống sau nhả lock: nay chờ monitor kết thúc; có test publisher bị chặn hơn2giây vẫn giữ lock.
- Cue được nhận trong startup bị seed nhầm là đã đọc: chỉ seed cue trước phiên và drain cue hiện tại trước consumer; có test cả load config và account setup.
- Cue32x600 Unicode có thể vượt byte budget reader: đồng bộ budget128KiB và kiểm encode; thêm test emoji/control và surrogate.
- Feed cần lọc kiểu/TTL trước khi lấy15tin cuối; thêm test dữ liệu không hợp lệ/hết hạn.
- Đường dẫn tương đối giữa parent và detached child có thể lệch: normalize root/config tuyệt đối.

## Verification Gate 4 và hồi quy

| Nhóm | Kết quả |
|---|---|
| Worker/CLI — Gate4 | **64/64 PASS**, 0 failure/error/skipped |
| Engine regression | **70/70 PASS**, cần chạy lại vì thêm public context-update API |
| Chatbot hiện có | **9/9 checks PASS** |
| Twitch V1 panel hiện có | **7/7 checks PASS** |
| Compile, ignore rules, Phase2 source fingerprints, scope Phase5 | **PASS** |

HTTP/WebSocket/LLM/process đều fake hoặc bị guard; filesystem dùng thư mục tạm. Không thực hiện OAuth/read/send Twitch thật hoặc gọi Modal. Không khởi động worker bằng dependency production. Gate4 không thay thế kiểm thử end-to-end bằng tài khoản thật.

Source auth/API cùng test Phase2 vẫn đúng fingerprint sau Gate2 đã đạt, không chạy lại Gate2. Fingerprint engine trong báo cáo Gate3 là lịch sử trước API context-update; Gate4 ghi fingerprint mới và đã chạy70test hồi quy để xác nhận phần cũ.

Lệnh Gate4 riêng:

```powershell
.venv\Scripts\python.exe -m unittest discover -s tests -p "test_audience_service_ui.py" -v
```

Lệnh tổng hợp đã chạy:

```powershell
.venv\Scripts\python.exe tests/verify_audience_phase4.py
```

## Điểm dừng và bước thủ công

**Phase4 hoàn tất, dừng tại Verification Gate4; chưa triển khai Phase5.** Bạn chưa cần đăng nhập hoặc cấp key ở lượt này. Có thể tự thử mô phỏng offline bằng sample theo [worker guide](../USER_GUIDE.md#worker-cli); không tự chạy --listen/--live để thử Gate.

Các bước OAuth thật, đọc chat thật, LIVE một câu, Stop và kiểm tra Usage/scale-to-zero vẫn chưa nghiệm thu, cần chủ dự án tự làm có chủ ý. UI Twitch Dark Studio 65/35, ba tabs, palette tím/escape HTML/toast thuộc Phase5 và chưa được tạo. Spending limit Modal và cấu hình hạ tầng hiện có giữ nguyên.
