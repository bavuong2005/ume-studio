# Phase 4 — client + Streamlit và Verification Gate 4

> **Tài liệu lịch sử — lưu trữ ngày 11/12/2026.** Nội dung phản ánh thiết kế hoặc kiểm chứng tại thời điểm triển khai, không phải đặc tả hiện hành. Các yêu cầu giữ Hacker/Matrix và chuyển Hacker ↔ Pastel đã được thay thế bởi [đặc tả giao diện hiện hành](../UI_SPEC.md).

## Hoàn thành

- .env: URL chính thức /v1 và key lấy từ .secrets/chatbot.env, không hardcode hoặc in key.
- local_app/__init__.py, local_app/client.py, local_app/app.py.
- Client OpenAI: timeout 180 giây, max_retries=1; sampling theo SPEC;
  repeat_penalty=1.2 qua extra_body; enable_thinking=false cho trả lời trực tiếp.
- Health chờ tối đa 150 giây, xử lý 503 loading. Nếu chat nhận 503 trước khi stream
  bắt đầu, chờ health rồi gửi lại đúng một lần. Không phát lại stream đã nhận dở.
- UI: system prompt, 4 sliders đúng giới hạn/default, nút kiểm tra GPU,
  xóa lịch sử, đếm lượt, spinner chờ chunk đầu, st.write_stream và session history.
- Lỗi xác thực/timeout/kết nối/HTTP hiển thị tiếng Việt; lượt lỗi không lưu vào context.
- Không polling nền; mở trang/rerun slider không đánh thức GPU.
- Server Modal không sửa: L4/Q4_K_M, context 8192, min=0/max=1, scaledown=120.

## Verification Gate 4 — PASS qua kiểm tra tự động

1. Streamlit AppTest chạy app thật và gọi Modal thật. 5 lượt liên tiếp:
   nhớ mã HOA-SEN-42, truy hồi mã, toán tiếng Anh 17+25=42,
   toán tiếng Việt 3+2+4=9, tóm tắt tiếng Anh. Không exception hoặc lỗi UI;
   thời gian các lượt warm khoảng 1.8–5.6 giây trong lần kiểm tra.
2. Reset: messages rỗng và không còn chat_message trên UI; request mới sau reset
   không nhớ mã cũ. Đã xóa lại lịch sử kiểm tra.
3. Scale-to-zero: sau 206.9 giây không inference, Modal FunctionCurrentStats báo
   num_total_runners=0, num_running_inputs=0. Chỉ đọc control-plane, không gọi health
   trong lúc chờ để tránh giữ GPU thức.
4. Cold start sau trạng thái 0: gửi từ AppTest qua client hiện tại, nhận 'Bằng 5.'
   sau 26.31 giây; không exception. Xử lý 503 đã được sửa sau lần thử đầu thất bại.
5. Local Streamlit /_stcore/health: HTTP 200.
6. Kiểm tra client bằng MockTransport: SSE/defaults, lỗi 401 và chờ/retry 503 đều pass.

Bằng chứng: PHASE_4_CHECKS.json, verify_phase4.py, verify_phase4_idle.py.
AppTest kiểm tra thực thi và trạng thái widget; chưa kiểm tra hình thức bằng
trình duyệt/screenshot. Có thể mở UI để xem trực tiếp.

## Chạy ứng dụng

UI đã được khởi chạy nền chỉ trên 127.0.0.1:8501, không public ra LAN.
Mở http://localhost:8501. Để tự khởi chạy ở terminal khác khi cần:

```powershell
Set-Location D:\study\personal-things\gemma4-modal-chatbot
$env:PYTHONUTF8='1'
.\.venv\Scripts\python.exe -m streamlit run local_app/app.py --server.address 127.0.0.1 --browser.gatherUsageStats false
```

Nếu port 8501 đang được ứng dụng dùng, mở UI đã chạy thay vì tạo bản thứ hai.
Log local: .logs/streamlit.stdout.log và .logs/streamlit.stderr.log (đã gitignore).
Đóng tab hoặc để UI mở mà không chat không gửi request GPU nền.
Sau request cuối, GPU tự scale-to-zero; không giữ GPU ấm bằng health polling nền.

## Kiểm tra lại (có dùng credit GPU)

```powershell
$env:PYTHONUTF8='1'
.\.venv\Scripts\python.exe verify_phase4.py
.\.venv\Scripts\python.exe verify_phase4_idle.py
```

Script idle yêu cầu chạy script chat trước để có timestamp và kiểm tra lại
scale-to-zero rồi gửi một request cold start. Không dùng vòng kiểm tra này làm
monitor chạy nền vì nó chủ động gọi inference sau kiểm tra idle.

## File thay đổi

Tạo .env (gitignored), local_app/__init__.py, local_app/client.py,
local_app/app.py, verify_phase4.py, verify_phase4_idle.py,
PHASE_4_CHECKS.json và CHATBOT_PHASE_4.md. Thêm .logs/ vào .gitignore.
Không sửa model/hạ tầng hoặc tự chuyển Phase 5.
