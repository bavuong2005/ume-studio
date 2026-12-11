# Ume Studio

[![Version](https://img.shields.io/badge/version-v0.1.0-blue.svg)](#hành-trình-phát-triển)
[![Python](https://img.shields.io/badge/python-3.11%2B-3776AB.svg)](pyproject.toml)
[![FastAPI](https://img.shields.io/badge/backend-FastAPI-009688.svg)](server.py)
[![Modal](https://img.shields.io/badge/inference-Modal.com-111827.svg)](modal_infra/serve_llm.py)

**Ume Studio** là ứng dụng chatbot AI chạy local kết hợp bộ công cụ trợ lý stream Twitch, đi kèm nhân vật đồng hành tương tác **Vivi**. Ứng dụng sử dụng giao diện **Pastel OS** (Light) và **Midnight** (Dark) cùng hiệu ứng **Sakuga VFX** nhẹ, kết nối suy luận LLM **Gemma 4 31B CRACK GGUF** triển khai serverless trên **Modal.com** thông qua API tương thích OpenAI.

---

## Video Demo (`v0.1.0`)

[![Ume Studio v0.1.0 Demo](https://img.youtube.com/vi/gdz9tcXXqJI/maxresdefault.jpg)](https://www.youtube.com/watch?v=gdz9tcXXqJI)

> Video hỗ trợ **lồng tiếng và phụ đề đa ngôn ngữ (VI / EN / JA)** — có thể chuyển trực tiếp trong phần cài đặt âm thanh và phụ đề của YouTube.  
> Xem trực tiếp tại: https://www.youtube.com/watch?v=gdz9tcXXqJI

---

## Tính năng chính hiện tại

- **Landing Page (`web/landing.html`):** Trang giới thiệu tổng quan Ume Studio, hỗ trợ chuyển nhanh Light/Dark theme và mở trực tiếp vào không gian Studio.
- **AI Chatbot & Vivi Companion:**
  - Hội thoại streaming thời gian thực (SSE), hỗ trợ render Markdown và công thức toán học (LaTeX).
  - Tùy chỉnh System Prompt và các tham số sinh văn bản (`temperature`, `top_p`, `repeat_penalty`, `max_tokens`).
  - Nhân vật đồng hành **Vivi** hỗ trợ tương tác trực tiếp (kéo/chạm avatar) và tự động đổi biểu cảm theo thẻ cảm xúc (`[vui]`, `[ngai]`, `[tinhnghich]`, `[suynghi]`, `[ngacnhien]`, ...).
  - Mở trang không tự đánh thức GPU; chỉ gọi Modal khi gửi tin nhắn hoặc thao tác Wake chủ động.
- **Virtual Audience (`twitch_audience/`):**
  - Mô phỏng khán giả ảo đa tài khoản (3 slot OAuth độc lập lưu trong `.secrets/`).
  - Hỗ trợ chế độ chạy thử **Dry-run** (mô phỏng hội thoại offline không gửi lên Twitch) và chế độ **Live** có giới hạn số tin nhắn/thời lượng phiên.
- **Twitch Bot (`twitch_bot/`):**
  - Bot tự động theo dõi và phản hồi chat trên kênh Twitch đích.
  - Cấu hình từ khóa chặn (`blocked_terms`), cá tính phản hồi và chế độ Dry-run / Live.
  - Worker chạy độc lập với web server: đóng trình duyệt hoặc tắt server không làm dừng bot đang hoạt động; dừng bot chủ động từ UI hoặc CLI.
- **Giao diện & Trải nghiệm:**
  - Chuyển đổi mượt giữa **Pastel OS** (Light) và **Midnight** (Dark), lưu trạng thái qua F5.
  - Hiệu ứng **Sakuga VFX** nền và tương tác (`sakuga-auto-fx.js`, `ui-pastel-sakuga.js`).
  - Hỗ trợ chuyển đổi ngôn ngữ giao diện **Tiếng Việt (VI)** và **Tiếng Anh (EN)**.

---

## Kiến trúc & Công nghệ

| Thành phần | Công nghệ / Thư viện | Đường dẫn chính |
| :--- | :--- | :--- |
| **Frontend** | Vanilla HTML / CSS / JS (không cần Node build) | `web/index.html`, `web/landing.html`, `web/js/`, `web/css/` |
| **Backend API** | FastAPI, Uvicorn, Pydantic, `httpx`, `websockets`, `filelock` | `server.py`, `backend_adapter.py` |
| **Twitch Workers** | Python worker tiến trình độc lập + Twitch OAuth PKCE | `twitch_audience/`, `twitch_bot/` |
| **LLM Inference** | Gemma 4 31B CRACK GGUF trên Modal.com (OpenAI-compatible `/v1`) | `modal_infra/download_model.py`, `modal_infra/serve_llm.py` |
| **Demo Pipeline** | Playwright (quay 16:9), Edge-TTS (VI/EN/JA), Remotion, FFmpeg | `scripts/`, `tools/demo-video/` |

Cấu trúc thư mục chính:

```text
.
├── server.py                  # FastAPI backend & static serving
├── backend_adapter.py         # Điều phối LLM client, config và worker
├── run.bat                    # Script khởi chạy nhanh trên Windows
├── web/                       # Giao diện Landing & Studio (Pastel OS / Midnight)
├── modal_infra/               # Script tải model và triển khai server trên Modal.com
├── twitch_audience/           # Dịch vụ Virtual Audience (3 slot)
├── twitch_bot/                # Dịch vụ Twitch Bot V1
├── scripts/                   # Pipeline quay và dựng video demo offline
├── tools/demo-video/          # Project Remotion hậu kỳ 1080p 60fps
├── tests/                     # Bộ kiểm chứng backend & browser offline
└── docs/                      # Tài liệu hướng dẫn, vận hành và đặc tả UI
```

---

## Hướng dẫn cài đặt & Chạy thử

### 1. Chuẩn bị môi trường Python

Yêu cầu Python 3.11+. Từ thư mục gốc của repo (Windows PowerShell):

```powershell
$env:UV_PROJECT_ENVIRONMENT = '.venv-fastapi'
.\.tools\uv\uv.exe sync --locked
```

### 2. Cấu hình biến môi trường

Tạo file `.env` từ mẫu [`.env.example`](.env.example) và điền các giá trị phù hợp:

| Biến môi trường | Bắt buộc | Mô tả |
| :--- | :---: | :--- |
| `MODAL_API_URL` | Khi dùng LLM thật | URL endpoint Modal kết thúc bằng `/v1` |
| `CHATBOT_API_KEY` | Khi dùng LLM thật | API key khớp với `CHATBOT_API_KEY` trong Modal Secret |
| `MODEL_NAME` | Khi dùng LLM thật | Tên model (mặc định: `gemma-4-31b-crack`) |
| `TWITCH_CLIENT_ID` | Khi nối Twitch Live | Client ID của Twitch Application (để trống nếu chỉ chạy offline) |
| `TWITCH_REDIRECT_URI` | Khi nối Twitch Live | OAuth Redirect URI (mặc định: `http://localhost:8765/callback`) |
| `TWITCH_CLIENT_SECRET` | Tùy chọn | Chỉ điền nếu dùng Confidential App (để trống với Public + PKCE) |

### 3. Khởi chạy ứng dụng chính

```powershell
.\run.bat
```

Mở trình duyệt tại `http://127.0.0.1:8000` (tài liệu OpenAPI schema tại `http://127.0.0.1:8000/docs`).

> **Lưu ý vận hành:** Lịch sử chat được lưu trên RAM và sẽ xóa khi restart server; không chạy nhiều Uvicorn workers cùng lúc. Chi tiết xem thêm tại [docs/USER_GUIDE.md](docs/USER_GUIDE.md) và [docs/RUNBOOK.md](docs/RUNBOOK.md).

### 4. Chạy thử chế độ Offline / Mock (không cần GPU hoặc Twitch)

Nếu chỉ muốn trải nghiệm giao diện, tương tác Vivi và luồng UI mà không cần kết nối Modal.com hay tài khoản Twitch, có thể chạy bản fixture offline:

```powershell
.\.venv-fastapi\Scripts\python.exe -m uvicorn scripts.demo_browser_app:app --host 127.0.0.1 --port 8000
```

Chạy bộ kiểm chứng regression offline (dùng Chromium trong `.tools/browsers` với LLM/worker giả lập):

```powershell
.\.venv-fastapi\Scripts\python.exe tests/verify_midnight_theme.py
.\.venv-fastapi\Scripts\python.exe tests/run_backend_regression.py
```

---

## Tái lập Video Demo

Pipeline tạo video demo chuẩn YouTube 16:9 (1080p 60fps, auto-zoom, phụ đề SRT và lồng tiếng VI / EN / JA) hoạt động hoàn toàn dựa trên fixture offline `scripts/demo_browser_app.py`.

Cài đặt phụ thuộc cho Remotion (chỉ cần chạy lần đầu) và đảm bảo môi trường Python có `playwright`, `edge-tts`, `mutagen`:

```powershell
npm --prefix tools\demo-video install
```

Chạy tuần tự các bước từ thư mục gốc (đầu ra mặc định tại `artifacts/demo-v0.1.0/`, có thể ghi đè qua biến môi trường `DEMO_OUT_DIR`):

```powershell
# 1. Quay bản master sạch 16:9 (Playwright)
.\.venv\Scripts\python.exe scripts\record_demo_clean.py

# 2. Tạo giọng đọc tiếng Việt (Edge-TTS) và đồng bộ timeline
.\.venv\Scripts\python.exe scripts\generate_demo_tts.py

# 3. Chuẩn bị media, cắt đoạn trắng đầu và copy dữ liệu sang Remotion
.\.venv\Scripts\python.exe scripts\prepare_remotion_assets.py

# 4. Render video 1080p 60fps và ảnh thumbnail
npm --prefix tools\demo-video run render
npm --prefix tools\demo-video run thumbnail

# 5. Xuất YouTube chapters (VI) và khung hình QA
.\.venv\Scripts\python.exe scripts\generate_youtube_assets.py

# 6. Tạo audio lồng tiếng EN/JA, 3 file SRT (VI/EN/JA) và chapters EN/JA
.\.venv\Scripts\python.exe scripts\generate_multilang_dubs.py
```

Thư mục `artifacts/` đã được cấu hình trong `.gitignore` để không đưa file video dung lượng lớn vào Git.

---

## Hành trình phát triển

| Phiên bản | Ngày | Nội dung chính | Video Demo |
| :--- | :--- | :--- | :--- |
| `v0.1.0` | 2026-12-12 | Hoàn thiện kiến trúc FastAPI + Vanilla JS (loại bỏ phụ thuộc Streamlit trên đường chạy chính); giao diện Pastel OS & Midnight kèm Sakuga VFX; tích hợp Vivi companion, Virtual Audience (3 slot) và Twitch Bot V1; bổ sung pipeline dựng video demo đa ngôn ngữ (VI / EN / JA). | [YouTube (v0.1.0)](https://www.youtube.com/watch?v=gdz9tcXXqJI) |

---

## Tài liệu tham khảo nội bộ

- [Hướng dẫn sử dụng](docs/USER_GUIDE.md)
- [Sổ tay vận hành (Runbook)](docs/RUNBOOK.md)
- [Đặc tả giao diện hiện hành](docs/UI_SPEC.md)
- [Lịch sử triển khai](docs/archive/README.md)
- Bản Streamlit cũ được lưu trữ tham khảo tại [legacy_streamlit/README.md](legacy_streamlit/README.md) (không nằm trên đường chạy chính).
