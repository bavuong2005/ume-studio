# Phase 1 — trạng thái thực tế

> **Tài liệu lịch sử — lưu trữ ngày 11/12/2026.** Nội dung phản ánh thiết kế hoặc kiểm chứng tại thời điểm triển khai, không phải đặc tả hiện hành. Các yêu cầu giữ Hacker/Matrix và chuyển Hacker ↔ Pastel đã được thay thế bởi [đặc tả giao diện hiện hành](../UI_SPEC.md).

Đã hoàn thành phần tự động tại D:\study\personal-things\gemma4-modal-chatbot:
- Tải uv portable vào .tools/; cài Python 3.12 và tạo .venv/.
- Cài dependencies từ pyproject.toml; tạo uv.lock.
- Import modal, openai, streamlit, httpx, dotenv: LOCAL_DEPS_OK.
- Modal profile hiện tại: vule2552005 (đã đăng nhập sẵn).
- Tạo gemma4-31b-crack-weights bằng --version=2 thành công.
- Tạo chatbot-secrets với CHATBOT_API_KEY ngẫu nhiên thành công.
- Key được lưu ở .secrets/chatbot.env để dùng lại ở Phase 4; không in vào log.
  .secrets/, .tools/ và .venv/ đều bị gitignore. Không chia sẻ file key.
- Không có GGUF local; chưa chạy compute hoặc triển khai Phase 2.

Giữ profile L4 + Q4_K_M, context 8192, llama-server CUDA, Volume v2;
min_containers=0, max_containers=1, scaledown_window=120.

## Verification Gate 1

Đã pass cả bốn lệnh dưới đây. Không cần uv trong PATH:

```powershell
Set-Location D:\study\personal-things\gemma4-modal-chatbot
.\.venv\Scripts\modal.exe profile current
.\.venv\Scripts\modal.exe volume list
.\.venv\Scripts\modal.exe secret list
.\.venv\Scripts\python.exe -c "import modal, openai, streamlit, httpx, dotenv; print('LOCAL_DEPS_OK')"
```

Còn một bước thủ công bắt buộc: mở https://modal.com/settings/billing,
chọn workspace vule2552005, thiết lập và lưu Hard Spending Limit 25 USD/tháng.
Xác minh giới hạn thực sự dừng compute và cách tính credit của tài khoản.
Nếu dashboard không có hard limit tương ứng thì báo lại, không thay bằng email alert.
Agent chưa xác minh thiết lập billing; Gate 1 CHƯA PASS toàn bộ cho đến khi bạn xác nhận.

Dung lượng đo sau cài đặt khoảng 765 MiB gồm runtime/cache/dependencies,
không đáp ứng AC1 tổng thư mục dưới 100 MB. Không có trọng số model local.
Không tự ý bỏ dependencies hoặc thay thiết kế để che chênh lệch này.

Dừng tại Gate 1; chỉ sang Phase 2 sau khi bạn xác nhận.
