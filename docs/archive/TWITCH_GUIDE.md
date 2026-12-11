# Hướng dẫn Twitch Assistant V1

> **Tài liệu lịch sử — lưu trữ ngày 11/12/2026.** Nội dung phản ánh thiết kế hoặc kiểm chứng tại thời điểm triển khai, không phải đặc tả hiện hành. Các yêu cầu giữ Hacker/Matrix và chuyển Hacker ↔ Pastel đã được thay thế bởi [đặc tả giao diện hiện hành](../UI_SPEC.md).

Bắt đầu ở đây. Dự án giữ nguyên Gemma GGUF Q4_K_M trên Modal L4; không cần tải model về máy. Tính năng Twitch đã triển khai local nhưng OAuth và chat thật phải do bạn tự đăng nhập/thử.

## 1. Bạn cần chuẩn bị gì?
- Một tài khoản Twitch riêng làm bot, ví dụ tenbotcuaban. Dùng account này khi cấp OAuth; nếu dùng account streamer thì tin nhắn sẽ đứng tên streamer.
- Tên kênh muốn bot tham gia, chỉ login, không phải URL: tenkenh.
- Một Twitch application (đăng ký một lần), và deployment Modal hiện có hoạt động khi muốn thử LIVE.
- Máy local phải còn chạy worker và có mạng. Đóng browser/Streamlit KHÔNG dừng worker.

Không nhập mật khẩu Twitch hay token vào chatbot. App chỉ nhận OAuth qua trang Twitch; token nằm .secrets/twitch_tokens.json. File không được mã hóa; giữ tài khoản Windows và thư mục cá nhân riêng tư.

## 2. Đăng ký ứng dụng Twitch — thao tác thủ công
1. Mở Twitch Developer Console: https://dev.twitch.tv/console/apps . Đăng nhập, xác minh email và bật 2FA nếu được yêu cầu.
2. Register Your Application, đặt tên riêng và chọn category phù hợp (Chat Bot nếu có).
3. OAuth Redirect URL phải chính xác: `http://localhost:8765/callback`.
4. Ưu tiên Client Type **Public** để dùng PKCE, ghi Client ID. Public không cần Client Secret.
5. Nếu dùng **Confidential**, tạo Client Secret và điền local theo mục dưới; không đưa secret lên Git hay gửi trong chat.
6. Không cần xin chatbot verification để bắt đầu test chat cơ bản với tài khoản cá nhân.

Thêm vào .env hiện có (không ghi đè các giá trị Modal):
```dotenv
TWITCH_CLIENT_ID=client_id_cua_ban
TWITCH_REDIRECT_URI=http://localhost:8765/callback
TWITCH_CLIENT_SECRET=
```
TWITCH_CLIENT_SECRET để trống với Public. Với Confidential điền secret thật chỉ trên máy bạn. Nếu đổi port, phải sửa cả Twitch Console và .env cho giống hệt. Restart Streamlit sau khi đổi .env để tránh cache môi trường cũ.

## 3. Mở giao diện và kết nối
Từ root dự án:
```powershell
.venv\Scripts\python.exe -m streamlit run local_app/app.py
```
Chọn **Twitch** ở sidebar. Trong **1 / Kết nối tài khoản bot**:
1. Bấm **Chuẩn bị đăng nhập Twitch** (chỉ lúc này callback server mới mở).
2. Bấm link **Mở Twitch để đăng nhập bằng tài khoản BOT**. Kiểm tra đúng tài khoản; dùng cửa sổ riêng tư hoặc đăng xuất account streamer nếu cần.
3. Chấp nhận quyền đọc/viết chat. Token được xác minh rồi lưu local; không copy/paste token bằng tay.
4. Quay về UI, bấm **Cập nhật trạng thái**. Tài khoản OAuth phải hiện login bot.

Luồng đăng nhập có hạn180giây. Hết hạn/denied/state mismatch thì tạo phiên mới; không sửa URL callback để bỏ kiểm tra. OAuth chuẩn bị không đánh thức GPU.

## 4. Cấu hình và thử không tốn GPU
Trong **2 / Kênh, cá tính và giới hạn**:
- Tên kênh: nhập tenkenh, không @/#/URL.
- Lệnh: !ai mặc định. Allow mention cho phép người xem gọi @tenbot.
- Persona: phong cách/cách xưng hô. FAQ: lịch, link, luật chat; chỉ đưa dữ liệu bạn muốn bot dùng công khai.
- Từ/cụm chặn: mỗi dòng một literal, không phải regex. Có danh sách cơ bản mặc định, bạn nên bổ sung phù hợp cộng đồng.
- Giữ **Dry-run** bật. Bấm **Lưu cấu hình Twitch**.

Hai kiểu thử khác nhau:
1. **Xem preview offline**: không cần OAuth, không Twitch/LLM, chỉ hiển thị mẫu xác định. Không chứng minh Gemma trả lời đúng FAQ.
2. **Bắt đầu bot** khi Dry-run=true: kết nối/đọc Twitch thật, nhận !ai hoặc @bot, tạo preview local; tuyệt đối không gọi model và không gửi chat. Xem accepted/preview để xác nhận routing. Dùng tài khoản khác bot để gõ câu hỏi; bot tự bỏ qua tin nhắn chính nó.

Ví dụ viewer gửi:
```text
!ai lịch stream là lúc nào?
@tenbot giải thích luật chat giúp mình
```
Không thấy phản hồi công khai ở dry-run là đúng thiết kế.

## 5. Bật LIVE — thao tác có thể dùng credit và gửi công khai
Trước LIVE, kiểm tra persona/FAQ/blocklist, tắt Twitch Shared Chat, xác nhận deployment Modal sẵn sàng. Không bật tự trả lời mọi tin; V1 chỉ được gọi bằng lệnh/mention.
1. **Dừng bot**, chờ Worker=stopped.
2. Bỏ Dry-run, giữ output mặc định150tokens, bấm **Lưu cấu hình Twitch**.
3. Tick **Tôi cho phép bot gửi câu trả lời công khai...**.
4. Bấm **Bắt đầu bot**. UI lưu live_confirmed=true cho lần chạy này; chỉ sửa config không tự khởi động.
5. Dùng account viewer gửi đúng một câu đơn giản. Cold start có thể khiến chờ đáng kể; không spam lại.
6. Xác nhận đúng tên bot, reply đúng tin gốc; sent chỉ tăng khi Twitch báo is_sent=true.
7. Bấm Dừng sau khi thử, rồi kiểm tra usage/container trên Modal.

Bộ lọc literal+hard prompt chỉ giảm rủi ro, không phát hiện mọi câu vi phạm, ngữ cảnh hoặc obfuscation. Model CRACK vẫn có thể bị prompt injection. LIVE gửi tự động, không có bước người thật duyệt từng câu; cần tự đánh giá nội dung trước khi dùng công khai. Blocked output không gửi fallback rác ra chat.

Shared Chat: User Access Token có thể phát tin sang kênh đối tác. V1 từ chối chạy LIVE khi phát hiện phiên Shared Chat và kiểm tra lại trước generate/send; bỏ tin nguồn khác kênh. Không bật Shared Chat trong lúc chạy LIVE vì kiểm tra không thể bảo đảm nguyên tử với thao tác Twitch thay phiên.

## 6. Giới hạn, chi phí và memory
- Global cooldown15s, viewer60s; queue3, TTL90s. Tin hết hạn không gọi GPU.
- Tối đa120 yêu cầu được nhận/giờ và60 lượt sinh/phiên worker; lỗi và bị chặn output vẫn tính lượt sinh. Khởi động lại reset các quota này.
- Default150outputtokens, timeoutHTTP110s, thinking tắt, repeat_penalty1.2, SDK retries0 và không health polling ở đường Twitch.
- Lắng nghe Twitch ở local không đánh thức Modal; LIVE accepted request có thể đánh thức GPU. GPU có thể tiếp tục hoạt động khi có request liên tục, cộng khoảng idle trước scale-down.
- Quota bot không phải giới hạn tiền. Giữ spending limit đã thiết lập trên Modal, tự xem Usage để biết credit còn lại của tài khoản (bao gồm khoản $30 bạn đã có); không giả định credit tự gia hạn hoặc limit luôn dừng ngay lập tức.
- In-flight request có thể còn chạy dù đã bấm Dừng; không thu hồi được chi phí đã dùng. Stop không stop/deploy lại Modal; autoscaler hiện có tự xử lý.
- Context theo viewerID: tối đa2 cặp thành công, TTL30phút, tối đa100 viewer. Restart mất memory. Bot chỉ đọc chat, không xem/nghe stream.

## 7. Dừng, kiểm tra, xóa kết nối
Trong UI: **Dừng bot**, rồi Refresh đến stopped. Worker không restart tự động. Không cần đóng tất cả Python hoặc kill PID.
CLI từ root:
```powershell
.venv\Scripts\python.exe -m twitch_bot status
.venv\Scripts\python.exe -m twitch_bot stop
```
`python -m twitch_bot run` chạy foreground. Nó sẽ kết nối Twitch thật theo config, và nếu dry_run=false/live_confirmed=true có thể gọi GPU/gửi tin; chỉ tự chạy khi bạn đã sẵn sàng.

UI **Hủy đăng nhập / Xóa kết nối local** chỉ dùng khi worker đã dừng, xóa token file local. Để revoke phía Twitch, dùng Settings → Connections. Không chỉnh token JSON bằng tay.

## 8. File ở đâu?
- docs/TWITCH_SPEC.md: thiết kế v1.1; TWITCH_PLAN.md: sáu Phase/Gate.
- config/twitch_bot.json: cấu hình được UI lưu, Git-ignored. Sample canonical ở config/twitch_bot.example.json. Tên field trong JSON có thể khác tên biến Python, mapping có trong spec.
- .secrets/twitch_tokens.json: token bí mật; .env: client config.
- artifacts/twitch/status.json: trạng thái atomic; events.jsonl: tối đa500 dòng metadata. Không lưu toàn bộ chat/câu trả lời vào event log. Preview của worker chỉ là thông báo tổng quát.
- .logs/twitch/: lock và log runtime; không xóa lock đang có worker.
- artifacts/checks/: kết quả QA; artifacts/screenshots/: ảnh.

## 9. Xử lý lỗi
| Hiện tượng | Kiểm tra |
|---|---|
| Thiếu Client ID | Điền .env, restart Streamlit |
| Port callback đang dùng | Hủy login cũ; đổi port ở cảConsole và .env rồi restart |
| State mismatch/expired | Bắt đầu OAuth mới, không tái dùng link cũ |
| Username hiện sai | Dừng worker, xóa local connection, OAuth lại bằng account bot |
| Đã connected nhưng không trả lời | Có đang dry-run/cooldown/quota? Dùng account viewer khác, đúng !ai/mention; bấm Refresh |
| Worker=error | Kiểm tra last_error_code, OAuth/quyền, channel, Shared Chat, mạng; không log raw token/stacktrace |
| auth_revoked | Dừng, OAuth lại, rồi Start; không tự reconnect vô hạn |
| blocked_output | Không gửi là đúng; rà blocklist và thử câu lành tính, không tắt hết bảo vệ để chữa lỗi |
| send_dropped | Twitch có thể chặn do AutoMod/hạn chế kênh; HTTP200 không bảo đảm sent |
| Modal404 | Deployment bị dừng/URL sai; không phải lỗi đăng nhập Twitch. Xem RUNBOOK.md; deploy có thể dùng credit, tự chạy có chủ ý |
| Queue expired | Cold start/LLM chậm; đừng spam, thử sau; không tự đổi GPU hay scale |
| Stopping lâu | Đợi request đang chạy hết; lời gọi không gửi ra Twitch sau stop marker được thấy |
| PermissionError local | Dừng worker, kiểm tra quyền/antivirus; writer retry ngắn, không tự xóa secret/lock của tiến trình khác |

## 10. Kiểm tra offline và manual gate
```powershell
# Toàn bộ gate offline
.venv\Scripts\python.exe tests/verify_twitch.py

# Từng nhóm riêng
.venv\Scripts\python.exe -m unittest discover -s tests -p "test_twitch_*.py" -v
.venv\Scripts\python.exe tests/verify_twitch_ui.py
.venv\Scripts\python.exe tests/verify_ui.py
.venv\Scripts\python.exe tests/verify_ui_browser.py
```
Các lệnh test dùng mock, không sử dụng credential thật. Runner tổng hợp và kết quả thực tế xem TWITCH_REPORT.md.
Manual gate còn lại: OAuth thực → dry-run nhận thật → opt-in LIVE một câu → Stop không gửi tiếp → kiểm tra usage/scale-zero. Không xem ảnh/mock PASS là bằng chứng Twitch/Modal thật đã pass.

Nguồn chính thức: https://dev.twitch.tv/docs/authentication/register-app/ ; https://dev.twitch.tv/docs/authentication/getting-tokens-oauth/ ; https://dev.twitch.tv/docs/chat/send-receive-messages/ ; https://dev.twitch.tv/docs/api/reference/chat ; https://modal.com/docs/guide/scale .
