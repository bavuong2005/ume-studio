# Virtual Audience — Hướng dẫn Twitch Dark Studio

> **Tài liệu lịch sử — lưu trữ ngày 11/12/2026.** Nội dung phản ánh thiết kế hoặc kiểm chứng tại thời điểm triển khai, không phải đặc tả hiện hành. Các yêu cầu giữ Hacker/Matrix và chuyển Hacker ↔ Pastel đã được thay thế bởi [đặc tả giao diện hiện hành](../UI_SPEC.md).

[Spec](VIRTUAL_AUDIENCE_SPEC.md), [Plan](VIRTUAL_AUDIENCE_PLAN.md), [báo cáo Phase 5](VIRTUAL_AUDIENCE_PHASE_5.md) và [hướng dẫn worker/CLI](VIRTUAL_AUDIENCE_WORKER_GUIDE.md) nằm cùng thư mục này.

## Mở giao diện

Từ root dự án, tự chạy khi muốn dùng:

```powershell
.venv\Scripts\python.exe -m streamlit run local_app/app.py
```

Môi trường dự án dùng Streamlit tối thiểu 1.68, đúng bản đã cài; Phase 5 chỉ đồng bộ khai báo dependency, không cài đặt hoặc tải package mới.

Chọn **Virtual Audience (3 AI)** ở đầu sidebar. **AI Chatbot** vẫn mặc định; **Twitch V1** giữ trợ lý một tài khoản cũ. Chuyển trang không xóa lịch sử Chatbot hoặc khởi động worker.

Mở Studio chỉ đọc cấu hình/trạng thái local, không tự OAuth, kết nối chat, health-check hay gọi Modal. Điều này không tắt một worker/GPU đã chạy từ trước. **Đóng trình duyệt hoặc Streamlit không dừng worker riêng; bấm Stop và chờ STOPPED trước khi kết thúc.**

## Thử mô phỏng offline trước

1. Giữ **Bật Live Mode** và **Nghe chat Twitch trong dry-run** đều tắt. Không cần Client ID hoặc OAuth.
2. Trong **Nhân vật & Kênh**, chỉnh ba nhân vật nếu muốn. Mô phỏng được để trống kênh; kênh thật dùng username chữ thường/số/gạch dưới, không nhập URL hoặc `@`.
3. Trong **Nhịp & Chi phí**, xem cap và nhịp. Mặc định Burst 3–6 tin, cách 20–45 giây/tin, Rest 4–8 phút, cap 60 tin hoặc 90 phút.
4. Bấm **Start**. Worker mô phỏng tại local, 0 request Modal và 0 tin gửi Twitch. Nhịp thật nên cần chờ; Rest không phải ứng dụng treo.
5. Nhập **Quick Cue**, ví dụ “Vừa thắng boss, cả đội còn 1 HP”, rồi bấm **Gửi**. Cue tối đa 600 ký tự cho lượt kế tiếp, có thể đánh thức Rest nhưng không bỏ cap. Không nhập token/password/API key.
6. Dùng **Pause**, **Resume** hoặc **Stop**. Thời lượng phiên vẫn tính khi Pause.

**Lưu cấu hình** ghi bản nháp `dry_run=true`, `live_confirmed=false`. **Start** lưu/dùng toàn bộ thiết lập hiện tại, kể cả thay đổi chưa Lưu. Cấu hình từng chạy LIVE không tự bật lại checkbox LIVE.

## Các khu vực

| Khu vực | Chức năng |
|---|---|
| Header | Kênh, trạng thái, counter và Start/Pause/Resume/Stop |
| Chat monitor — 65% | Khung 460px, tối đa 15 tin, HH:MM, tên màu, reply context, badge STREAMER |
| Quick Cue | Ngữ cảnh gửi cho worker đang chạy |
| Tài khoản (3) — 35% | OAuth/ngắt kết nối riêng từng slot |
| Nhân vật & Kênh | Kênh, game/title, tên/màu/tính cách/trọng số, bật/tắt slot và blocklist |
| Nhịp & Chi phí | Tiến độ tin/thời lượng, Burst/Rest, cap, Listen và checkbox LIVE |

Fragment đọc snapshot/feed local khoảng 2 giây/lần khi worker chạy, không polling Twitch/Modal. Cấu hình/OAuth bị khóa trong lúc chạy; Stop rồi chỉnh. Khi Listen/LIVE chạy, Game/Title được tự điền trong bộ nhớ giao diện từ snapshot local và cập nhật khi worker đổi ngữ cảnh. Việc tự điền không tự ghi file JSON cấu hình; chỉ Lưu cấu hình hoặc Start mới ghi cấu hình theo thao tác người dùng.

## OAuth ba tài khoản — thao tác thủ công có kết nối thật

1. Chuẩn bị một Twitch Application theo [hướng dẫn Twitch](TWITCH_GUIDE.md). Trong `.env` local, đặt `TWITCH_CLIENT_ID`, redirect `http://localhost:8765/callback`; client secret tùy chọn theo cấu hình hiện có. Không đặt credential trong source/JSON Audience. Nếu đổi `.env`, khởi động lại app.
2. Bấm **Kết nối OAuth** ở Slot 1, rồi tự bấm **Mở Twitch · Slot 1** và đăng nhập/Authorize trên trang Twitch chính thức.
3. Quay lại bấm **Cập nhật tài khoản**. `@login` là danh tính lưu local; quyền được xác minh khi Start kết nối.
4. Lặp lần lượt Slot 2/3 bằng tài khoản khác nhau, dùng trình duyệt riêng tư/đổi tài khoản để tránh cấp cùng danh tính. Chỉ một callback chờ tại một thời điểm; bắt đầu slot mới có thể hủy flow chưa xong trước đó.
5. **Ngắt kết nối** khi worker đã dừng để xóa token local của slot. Nếu cần thu hồi hoàn toàn, thu hồi quyền ứng dụng trong tài khoản Twitch.

Token nằm riêng `.secrets/twitch_slot_{1,2,3}.json`, đã Git-ignore. Không nhập password Twitch vào app, không chỉnh token JSON bằng tay hoặc chia sẻ file token.

## Listen dry-run và LIVE

**Chỉ đọc Twitch:** có ít nhất một slot đang bật/đã OAuth và kênh hợp lệ, giữ LIVE tắt, bật **Nghe chat Twitch trong dry-run**, bấm Start. Worker đọc chat/game/title thật; trả lời vẫn mô phỏng, 0 request Modal/0 tin gửi. Chỉ bật checkbox chưa kết nối; Start mới bắt đầu.

**Gửi thật:** OAuth đúng các tài khoản, chọn kênh, kiểm tra cap/nhịp và giữ Shared Chat tắt. Bật checkbox vàng **Bật Live Mode (Gửi tin thật lên Twitch)** rồi Start. LIVE có thể gọi GPU Modal và gửi chat công khai. Checkbox chỉ cho phép lần Start kế tiếp, được bỏ chọn sau thành công/thất bại và khi Save/Stop/đổi workspace.

Worker vẫn kiểm tra quyền, danh tính trùng, Shared Chat, output filter và session caps. Muốn đủ ba nhân vật dùng ba tài khoản thật thì OAuth/bật đủ cả ba; một slot cũng có thể chạy. Spending limit trên Modal cần đặt riêng, cap trong app không thay thế nó.

Rest cho phép cửa sổ scale-down 120 giây hiện có hoạt động khi không còn request khác; thời gian nghỉ không chứng minh GPU đã tắt. Chatbot/client khác có thể giữ cùng deployment hoạt động. Không đổi L4/Q4_K_M, llama-server CUDA hoặc Modal Volume v2 khi dùng Studio. Kiểm tra Usage/billing trực tiếp nếu cần xác nhận chi phí/scale-to-zero.

## Dừng và xử lý lỗi

- **STOPPING:** chờ request đã bắt đầu kết thúc. Stop chặn lượt đang chờ/lượt mới sau khi kiểm tra tín hiệu; không thu hồi tin/request đã gửi. Không xóa lock hoặc Start thêm instance để vượt singleton.
- **ERROR:** xem [worker guide](VIRTUAL_AUDIENCE_WORKER_GUIDE.md), kiểm tra config/OAuth/Shared Chat. UI chỉ hiện thông báo đã lọc, không raw token/JSON/stacktrace.
- **OAuth chưa xong:** hoàn tất trong trình duyệt rồi Cập nhật tài khoản; kiểm tra Client ID, redirect và cổng localhost:8765.
- **Chưa có tin:** xem Burst/Rest, cap và slot đang bật. Mô phỏng chạy nhịp thật, không tăng tốc như test fake clock.
- **Không lưu được:** kiểm tra quyền ghi local. Config hỏng chỉ mở bản nháp an toàn, không tự ghi đè vì mở trang.

CLI dự phòng tại root:

```powershell
.venv\Scripts\python.exe -m twitch_audience stop
.venv\Scripts\python.exe -m twitch_audience status
```

## Verification Gate 5

```powershell
.venv\Scripts\python.exe tests/verify_audience_phase5.py
```

Runner hiện hành kiểm tra toàn bộ `test_*.py`, AppTest và trình duyệt với dữ liệu giả/server loopback. Không chạy các script `verify_phase3/4` live hoặc OAuth/LIVE để thay test offline. Gate 5 đã PASS: 423 unit test (gồm 47 test UI), Chatbot 9 checks, Twitch V1 7 checks, browser cũ 18 checks và browser Studio cuối 16 checks. Kết quả ở `artifacts/checks/AUDIENCE_PHASE_5_CHECKS.json`; ghi chú kiểm tra layout cuối trong [báo cáo Phase 5](VIRTUAL_AUDIENCE_PHASE_5.md), ảnh ở `artifacts/screenshots/audience/`. Các server QA đã dừng; chưa tự khởi động ứng dụng production.

OAuth thật, đọc Twitch thật, một lượt LIVE và Usage/scale-to-zero là các bước nghiệm thu thủ công riêng, chưa được test offline chứng minh.
