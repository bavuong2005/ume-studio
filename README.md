# Gemma Studio — FastAPI

Giao diện chính dùng FastAPI + Vanilla HTML/CSS/JS, với giao diện Pastel sáng (Light), Midnight tối (Dark) và Sakuga VFX. Không cần Node build hoặc Streamlit.

Từ thư mục gốc, chuẩn bị môi trường riêng:

```powershell
$env:UV_PROJECT_ENVIRONMENT = '.venv-fastapi'
.\.tools\uv\uv.exe sync --locked
```

Khởi chạy duy nhất:

```powershell
.\run.bat
```

Mở **http://127.0.0.1:8000**. API schema ở `/docs`. `run.bat` chạy Uvicorn bằng Python trong `.venv-fastapi`.

Mở trang không đánh thức GPU. Chat/Wake mới gọi Modal; Start/OAuth có tác dụng theo chế độ đã chọn. Cấu hình `.env`, `.secrets/` và schema config giữ nguyên. Worker chạy độc lập: đóng web/server không dừng bot; dùng Stop trong UI hoặc CLI.

Theme được lưu qua F5; đổi theme/workspace giữ form và stream đang chạy. Chat RAM mất khi restart server; không dùng nhiều uvicorn workers. Dừng stream là cooperative khi SDK đang chờ mạng.

- [Hướng dẫn](docs/USER_GUIDE.md), [vận hành](docs/RUNBOOK.md).
- [Đặc tả giao diện hiện hành](docs/UI_SPEC.md), [lịch sử triển khai](docs/archive/README.md).
- Bản Streamlit và asset cũ được giữ trong [legacy_streamlit](legacy_streamlit/README.md), không nằm trên đường chạy chính.

Kiểm chứng offline:

```powershell
.\.venv-fastapi\Scripts\python.exe tests/verify_midnight_theme.py
.\.venv-fastapi\Scripts\python.exe tests/run_backend_regression.py
```

Browser test dùng Chromium trong `.tools/browsers`, API thật với LLM/worker giả và config tạm. Không coi PASS offline là nghiệm thu OAuth/GPU/Twitch LIVE.
