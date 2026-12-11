# Virtual Audience — Hướng dẫn worker/CLI (Phase 4)

> **Tài liệu lịch sử — lưu trữ ngày 11/12/2026.** Nội dung phản ánh thiết kế hoặc kiểm chứng tại thời điểm triển khai, không phải đặc tả hiện hành. Các yêu cầu giữ Hacker/Matrix và chuyển Hacker ↔ Pastel đã được thay thế bởi [đặc tả giao diện hiện hành](../UI_SPEC.md).

Worker là tiến trình local độc lập với Streamlit. Giao diện Twitch Dark Studio thuộc Phase 5, chưa được triển khai ở Phase 4. Từ root dự án, dùng các lệnh dưới đây. Không cần OAuth để chạy mô phỏng offline.

## Kiểm tra offline trước

Gate 4 riêng:

```powershell
.venv\Scripts\python.exe -m unittest discover -s tests -p "test_audience_service_ui.py" -v
```

Gate tổng hợp, có hồi quy engine vì thêm API cập nhật game/title và kiểm tra Chatbot/Twitch V1 hiện có:

```powershell
.venv\Scripts\python.exe tests/verify_audience_phase4.py
```

Các test chặn mạng, mock Twitch/WebSocket/LLM/process, dùng thư mục tạm; không khởi động worker với dependency production. Kết quả thực tế ở `artifacts/checks/AUDIENCE_PHASE_4_CHECKS.json` và [báo cáo Phase 4](VIRTUAL_AUDIENCE_PHASE_4.md).

## Tự chạy mô phỏng offline

Lệnh này chạy foreground theo sample dry-run, không cần tài khoản, không gọi Twitch/Modal hoặc gửi chat:

```powershell
.venv\Scripts\python.exe -m twitch_audience run --config config/twitch_audience.example.json
```

Giữ terminal mở; worker tuân thủ nhịp thật 20–45 giây/tin và Rest 4–8 phút, không chạy nhanh như test fake clock. Sample có cap 60 lượt/90 phút. Đừng thấy Rest mà bấm Start nhiều lần; singleton lock ngăn instance thứ hai.

Ở terminal thứ hai, chỉ đọc file local để kiểm tra:

```powershell
.venv\Scripts\python.exe -m twitch_audience status
```

`status` không health-check Twitch/Modal và không đánh thức GPU. Trường Messages chỉ đếm preview/tin đã được Twitch xác nhận; attempt/error/drop có thể khiến phiên chạm cap sớm hơn số tin thành công.

## Pause, Resume, Quick Cue và Stop

```powershell
.venv\Scripts\python.exe -m twitch_audience pause
.venv\Scripts\python.exe -m twitch_audience cue "Vừa thắng màn đấu, cả nhóm ăn mừng nhẹ nhé"
.venv\Scripts\python.exe -m twitch_audience resume
.venv\Scripts\python.exe -m twitch_audience stop
```

Quick Cue tối đa 600 ký tự, cần worker đang chạy. Cue là ngữ cảnh công khai dự định cho bot, không nhập password/API key/token. Pause không reset thời lượng phiên. Stop là hợp tác: bỏ lượt còn chờ, ngăn gửi mới khi marker đã được kiểm tra và đợi request đang chạy kết thúc. Không thể thu hồi request đã gửi ra mạng hoặc chi phí đã dùng. Không kill toàn bộ Python, không xóa lock khi worker còn hoạt động.

Foreground có thể dùng Ctrl+C để yêu cầu dừng. Nếu worker được Start bằng service/background, đóng Streamlit hoặc browser không dừng worker; dùng Stop rồi kiểm tra trạng thái đến stopped.

## Đọc Twitch thật và LIVE — chỉ chạy khi tự chủ động

Ba file token phải được tạo bằng OAuth PKCE đúng slot; không tạo/chỉnh token JSON bằng tay. Phần UI đăng nhập ba slot nằm ở Phase 5. Không dùng lệnh bên dưới làm bài test Gate 4.

Dry-run có thể đọc Twitch thật nếu bạn đã có OAuth và đặt tên kênh hợp lệ:

```powershell
.venv\Scripts\python.exe -m twitch_audience run --config config/twitch_audience.json --listen
```

`--listen` mở kết nối Twitch; với `dry_run=true` vẫn không gọi model hoặc gửi chat. Nếu không dùng `--listen`, dry-run mặc định mô phỏng hoàn toàn offline.

LIVE cần đồng thời cấu hình `dry_run=false`, `live_confirmed=true` và cờ cho phép của lần chạy:

```powershell
.venv\Scripts\python.exe -m twitch_audience run --config config/twitch_audience.json --live
```

Lệnh LIVE có thể gọi GPU và gửi chat công khai. Cờ `--live` không tự sửa cấu hình hoặc bỏ qua xác thực. Worker chỉ dùng slot đã kết nối/đang bật, từ chối trùng tài khoản và Shared Chat không an toàn. Không tự đổi GPU, deployment hoặc scale-to-zero. Quota bot không thay spending limit Modal.

Modal client chỉ được tạo khi lượt LIVE đến hạn, dùng HTTP timeout110s, retries0, không health polling. Timeout HTTP không phải cam kết tổng thời gian tường: Stop có thể phải chờ một request đang chạy. Không gửi lại tự động khi kết quả send không chắc chắn.

## File runtime và dữ liệu

Tất cả nằm trong `artifacts/audience/` đã Git-ignore:

- `worker.lock`: singleton OS lock; file còn tồn tại không có nghĩa process còn sống.
- `status.json`: metadata trạng thái/counter/kênh/tài khoản đã lọc, ghi atomic.
- `events.jsonl`: tối đa 500 metadata event, không chứa chat/prompt/token/raw exception.
- `stop.marker`, `pause.marker`: tín hiệu điều khiển local; worker xóa marker cũ sau khi đã nắm lock ở phiên mới.
- `cue.jsonl`: inbox hữu hạn tối đa 32 cue, TTL10phút; ID chống xử lý trùng và bỏ cue từ phiên trước.
- `feed.json`: snapshot IPC chat công khai, tối đa15 tin, reader lọc TTL10phút; tách khỏi status/events và clear khi dừng sạch. Sau crash có thể còn snapshot cũ trên đĩa; reader vẫn bỏ tin hết hạn. Không phải kho lịch sử lâu dài.

Log foreground/background ở `.logs/audience/`. Token thật nằm `.secrets/twitch_slot_1.json` đến `twitch_slot_3.json`, không nằm runtime hoặc log. Không chia sẻ cả thư mục runtime/secrets.

## Khi có lỗi

- `status` báo stopped dù file lock còn: OS lock đã được nhả, không dựa vào PID/file tồn tại để kill.
- Cấu hình LIVE thiếu xác nhận/cờ: quay lại dry-run hoặc tự cấp phép đủ điều kiện, không bỏ guard bằng code.
- OAuth/Shared Chat/mạng lỗi: xem last_error_code; không copy token vào log/chat. Worker dừng khi không bảo đảm danh tính hoặc phạm vi gửi.
- Stopping lâu: chờ request đang chạy; không Start instance khác để vượt lock.
- PermissionError: writer đã có retry ngắn trên Windows; kiểm tra quyền/antivirus và chờ process dừng trước khi sửa file.

Phase 4 chỉ bàn giao worker/CLI và test offline. OAuth/subscribe/LIVE/billing thật vẫn là manual verification, chưa được tuyên bố đã pass.
