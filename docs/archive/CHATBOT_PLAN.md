# Detailed Implementation Plan: Gemma 4 31B CRACK Chatbot (Modal.com + Local Client)

> **Tài liệu lịch sử — lưu trữ ngày 11/12/2026.** Nội dung phản ánh thiết kế hoặc kiểm chứng tại thời điểm triển khai, không phải đặc tả hiện hành. Các yêu cầu giữ Hacker/Matrix và chuyển Hacker ↔ Pastel đã được thay thế bởi [đặc tả giao diện hiện hành](../UI_SPEC.md).

- **Tài liệu thiết kế đối chiếu:** `CHATBOT_SPEC.md` (mọi ràng buộc kiến trúc, ngân sách và tiêu chí nghiệm thu tuân thủ tuyệt đối theo `CHATBOT_SPEC.md`).
- **Cấu hình triển khai mặc định:** Profile A — **NVIDIA L4 (24 GB VRAM)** + `gemma-4-31b-jang-crack-Q4_K_M.gguf` + `--ctx-size 8192`.
- **Quy tắc thực thi (cho lập trình viên & AI Coding Agent):** Thực hiện tuần tự từng Phase. Kết thúc mỗi Phase bắt buộc chạy đủ **Verification Gate** tương ứng và xác nhận pass trước khi chuyển sang Phase kế tiếp.

---

## 1. Cấu trúc thư mục mục tiêu

```text
gemma4-modal-chatbot/
├── CHATBOT_SPEC.md                     # Tài liệu đặc tả kiến trúc (đã có)
├── CHATBOT_PLAN.md                     # Kế hoạch thi công chi tiết (file này)
├── .gitignore                  # Chặn commit .env, .venv, file nặng
├── .env.example                # Mẫu biến môi trường cho client local
├── .env                        # Chứa URL & API key thật (tạo ở Phase 4, KHÔNG commit)
├── pyproject.toml              # Khai báo dependencies Python
├── modal_infra/
│   ├── download_model.py       # Modal CPU job (chạy 1 lần): tải GGUF từ HF vào Volume v2
│   └── serve_llm.py            # Modal GPU web server: chạy llama-server CUDA + Auth
└── local_app/
    ├── __init__.py
    ├── client.py               # Wrapper OpenAI SDK, xử lý streaming & cold-start timeout
    └── app.py                  # Giao diện Chatbot Local bằng Streamlit
```

---

## 2. Yêu cầu tiên quyết (Prerequisites)

Trước khi bắt đầu Phase 1, đảm bảo máy local và tài khoản đã sẵn sàng:
1. **Python 3.11 hoặc 3.12** đã cài trên máy local.
2. **Trình quản lý gói `uv`** (khuyên dùng vì cài nhanh, gọn) — cài bằng `pip install uv` hoặc theo tài liệu chính thức của Astral. *(Có thể thay bằng `python -m venv` + `pip` nếu không dùng `uv`.)*
3. **Tài khoản Modal.com** (gói Starter miễn phí có sẵn 30 USD credit/tháng).
4. *(Tùy chọn)* **Hugging Face Access Token (Read)** nếu muốn tránh giới hạn băng thông khi tải file ~18 GB.

---

## Phase 1: Khởi tạo dự án Local & Thiết lập Hạ tầng/Bảo mật Modal

**Mục tiêu:** Dựng khung thư mục, cài thư viện nhẹ ở local, đăng nhập Modal, khóa trần chi phí và tạo sẵn Volume v2 + Secret trên cloud.

### Bước 1.1: Tạo thư mục dự án và các file cấu hình gốc
Tạo thư mục gốc `gemma4-modal-chatbot` (kèm thư mục con `modal_infra/` và `local_app/`) và tạo 3 file cấu hình sau:

1. **File `.gitignore`:**
   ```gitignore
   .env
   .venv/
   __pycache__/
   *.pyc
   *.gguf
   *.bin
   .DS_Store
   ```

2. **File `.env.example`:**
   ```env
   # Base URL nhận được sau khi chạy `modal deploy modal_infra/serve_llm.py` (giữ nguyên đuôi /v1)
   MODAL_API_URL=https://<your-workspace>--gemma4-crack-chatbot-serve.modal.run/v1

   # Phải khớp chính xác với CHATBOT_API_KEY đã lưu trong Modal Secret `chatbot-secrets`
   CHATBOT_API_KEY=sk-replace-with-your-strong-random-key

   # Alias model khai báo trong llama-server
   MODEL_NAME=gemma-4-31b-crack
   ```

3. **File `pyproject.toml`:**
   ```toml
   [project]
   name = "gemma4-modal-chatbot"
   version = "0.1.0"
   description = "Local Chatbot UI connecting to Gemma 4 31B CRACK GGUF on Modal.com"
   requires-python = ">=3.11"
   dependencies = [
       "modal>=1.0.0",
       "openai>=1.50.0",
       "python-dotenv>=1.0.1",
       "streamlit>=1.40.0",
       "httpx>=0.27.0",
   ]
   ```

### Bước 1.2: Cài đặt môi trường ảo & thư viện Local
Chạy tại thư mục gốc `gemma4-modal-chatbot/`:
- **Cách 1 (dùng `uv` — khuyên dùng):**
  ```bash
  uv sync
  ```
- **Cách 2 (dùng `venv` + `pip` truyền thống):**
  ```bash
  python -m venv .venv
  # Windows PowerShell: .venv\Scripts\Activate.ps1
  # macOS / Linux:      source .venv/bin/activate
  pip install modal openai python-dotenv streamlit httpx
  ```

### Bước 1.3 (Thủ công): Xác thực Modal CLI
Chạy lệnh sau trên terminal local:
```bash
uv run modal setup
```
*(Nếu dùng `venv` đã kích hoạt, bỏ tiền tố `uv run` ở mọi lệnh bên dưới.)*
- Trình duyệt sẽ mở trang đăng nhập Modal.com → bấm **Authorize** để cấp token cho CLI.
- Token được lưu tự động tại `~/.modal.toml`.

### Bước 1.4 (Thủ công — Bắt buộc): Thiết lập Billing Hard Spending Limit
1. Đăng nhập trình duyệt tại `https://modal.com/settings/billing`.
2. Tìm mục **Spending Limit** (hoặc **Usage Limits**).
3. Đặt giới hạn cứng (Hard Limit) ở mức **25 USD / tháng** (thấp hơn mức 30 USD credit miễn phí) và nhấn **Save**.
4. Mục tiêu: Nếu có sự cố vòng lặp gọi API, Modal tự ngắt dịch vụ trước khi chạm ngưỡng phải trừ tiền thẻ.

### Bước 1.5 (Thủ công): Tạo Modal Volume v2 lưu trữ Model
Chạy lệnh tạo Volume phiên bản 2 (băng thông đọc cao, miễn phí tới 1 TiB/tháng):
```bash
uv run modal volume create gemma4-31b-crack-weights --version=2
```

### Bước 1.6 (Thủ công): Sinh API Key & Tạo Modal Secret
1. Sinh một chuỗi API Key ngẫu nhiên đủ mạnh ngay trên terminal (lưu tạm chuỗi này ra chỗ an toàn để điền vào `.env` ở Phase 4):
   ```bash
   uv run python -c "import secrets; print('sk-' + secrets.token_urlsafe(32))"
   ```
2. Tạo Modal Secret tên `chatbot-secrets` chứa key vừa sinh (thay `sk-YOUR_GENERATED_KEY` bằng chuỗi thật):
   ```bash
   uv run modal secret create chatbot-secrets CHATBOT_API_KEY="sk-YOUR_GENERATED_KEY"
   ```
   *(Nếu muốn gắn thêm Hugging Face Token để tải nhanh hơn ở Phase 2, thêm `HF_TOKEN="hf_xxx"` vào cùng lệnh trên.)*

### Verification Gate 1 (Dừng & Kiểm tra trước khi sang Phase 2)
Chạy lần lượt 4 lệnh kiểm tra:
```bash
uv run modal profile current
uv run modal volume list
uv run modal secret list
uv run python -c "import modal, openai, streamlit, httpx, dotenv; print('LOCAL_DEPS_OK')"
```
**Điều kiện Pass:**
- [ ] `modal profile current` in ra tên workspace Modal hợp lệ.
- [ ] `modal volume list` hiển thị `gemma4-31b-crack-weights` (version 2).
- [ ] `modal secret list` hiển thị `chatbot-secrets`.
- [ ] Python in ra `LOCAL_DEPS_OK` và không có lỗi import.
- [ ] Đã xác nhận bật Spending Limit 25 USD trên web Modal Dashboard.

---

## Phase 2: Tải Model trực tiếp từ Hugging Face vào Modal Volume v2

**Mục tiêu:** Chạy một container CPU-only trên Modal để tải trực tiếp file GGUF từ Hugging Face vào Volume `gemma4-31b-crack-weights`. Máy local tiêu tốn 0 MB băng thông tải model và 0 MB ổ cứng.

### Bước 2.1: Kiểm tra tên file chính xác trong repo Hugging Face
Trước khi chạy job tải, kiểm tra danh sách file `.gguf` hiện có trong repo `douyamv/Gemma-4-31B-JANG_4M-CRACK-GGUF` (đảm bảo tên file không bị thay đổi chữ hoa/thường trên Hugging Face). Script bên dưới sẽ hỗ trợ tự liệt kê file nếu cần và nhận tham số `--filename` linh hoạt.

### Bước 2.2: Viết file `modal_infra/download_model.py`
Triển khai `modal_infra/download_model.py` với đầy đủ các yêu cầu sau:
- **Image:** `modal.Image.debian_slim(python_version="3.12").pip_install("huggingface_hub[hf_transfer]").env({"HF_HUB_ENABLE_HF_TRANSFER": "1"})`.
- **Compute:** CPU-only (không khai báo `gpu=...`), `timeout=3600` (60 phút để tránh ngắt giữa chừng).
- **Storage:** Mount `modal.Volume.from_name("gemma4-31b-crack-weights")` tại `/models`.
- **Secrets:** Tùy chọn đọc `HF_TOKEN` từ `chatbot-secrets` nếu có (`os.environ.get("HF_TOKEN")`).
- **Logic chính:**
  1. Cho phép truyền `--repo-id` (mặc định `douyamv/Gemma-4-31B-JANG_4M-CRACK-GGUF`) và `--filename` (mặc định `gemma-4-31b-jang-crack-Q4_K_M.gguf`) hoặc cờ `--list-only` để in danh sách tất cả file `.gguf` trong repo.
  2. Kiểm tra nếu file đã tồn tại tại `/models/<filename>` thì báo đã có và thoát sớm.
  3. Gọi `hf_hub_download(repo_id=repo_id, filename=filename, local_dir="/models", token=hf_token)`.
  4. **Bắt buộc** gọi `vol.commit()` ngay sau khi tải xong để ghi bền vững dữ liệu xuống Modal Volume v2.
  5. In kích thước file (GB) và đường dẫn đầy đủ sau khi commit.

**Mã nguồn mẫu cho `modal_infra/download_model.py`:**
```python
import os
from pathlib import Path
import modal

VOLUME_NAME = "gemma4-31b-crack-weights"
MOUNT_DIR = "/models"
DEFAULT_REPO_ID = "douyamv/Gemma-4-31B-JANG_4M-CRACK-GGUF"
DEFAULT_FILENAME = "gemma-4-31b-jang-crack-Q4_K_M.gguf"

app = modal.App("gemma4-crack-downloader")
vol = modal.Volume.from_name(VOLUME_NAME, create_if_missing=False)

download_image = (
    modal.Image.debian_slim(python_version="3.12")
    .pip_install("huggingface_hub[hf_transfer]>=0.26.0")
    .env({"HF_HUB_ENABLE_HF_TRANSFER": "1"})
)


@app.function(
    image=download_image,
    volumes={MOUNT_DIR: vol},
    secrets=[modal.Secret.from_name("chatbot-secrets")],
    timeout=3600,
    cpu=4.0,
    memory=8192,
)
def fetch_gguf(repo_id: str, filename: str, list_only: bool = False) -> None:
    from huggingface_hub import HfApi, hf_hub_download

    hf_token = os.environ.get("HF_TOKEN") or None
    api = HfApi(token=hf_token)

    if list_only:
        files = [f for f in api.list_repo_files(repo_id=repo_id) if f.endswith(".gguf")]
        print(f"GGUF files in {repo_id}:")
        for f in files:
            print(f"  - {f}")
        return

    target_path = Path(MOUNT_DIR) / filename
    if target_path.exists():
        size_gb = target_path.stat().st_size / (1024**3)
        print(f"[SKIP] File already exists: {target_path} ({size_gb:.2f} GB)")
        return

    print(f"[START] Downloading {filename} from {repo_id} -> {MOUNT_DIR} ...")
    downloaded_path = hf_hub_download(
        repo_id=repo_id,
        filename=filename,
        local_dir=MOUNT_DIR,
        token=hf_token,
    )
    vol.commit()
    size_gb = Path(downloaded_path).stat().st_size / (1024**3)
    print(f"[DONE] Saved & committed: {downloaded_path} ({size_gb:.2f} GB)")


@app.local_entrypoint()
def main(
    repo_id: str = DEFAULT_REPO_ID,
    filename: str = DEFAULT_FILENAME,
    list_only: bool = False,
):
    fetch_gguf.remote(repo_id=repo_id, filename=filename, list_only=list_only)
```

### Bước 2.3: Thực thi Job tải Model (chạy 1 lần duy nhất)
1. Kiểm tra tên file chính xác trên Hugging Face:
   ```bash
   uv run modal run modal_infra/download_model.py --list-only
   ```
2. Chạy tải file `Q4_K_M` (thay `--filename` nếu tên file in ra ở bước 1 khác chữ hoa/thường):
   ```bash
   uv run modal run modal_infra/download_model.py --filename gemma-4-31b-jang-crack-Q4_K_M.gguf
   ```
   *Thời gian dự kiến:* 3–8 phút nhờ `hf_transfer`. *Chi phí dự kiến:* < 0.02 USD (CPU).

### Verification Gate 2 (Dừng & Kiểm tra trước khi sang Phase 3)
Chạy lệnh kiểm tra danh sách file trên cloud Volume:
```bash
uv run modal volume ls gemma4-31b-crack-weights
```
**Điều kiện Pass:**
- [ ] Output hiển thị file `.gguf` vừa tải với kích thước ~18 GB (cho bản `Q4_K_M`).
- [ ] Thư mục dự án trên máy local không chứa bất kỳ file `.gguf` nào (tổng dung lượng dự án local < 100 MB).

---

## Phase 3: Triển khai Inference Server (`llama-server` CUDA) trên Modal GPU

**Mục tiêu:** Expose OpenAI-compatible API (`/v1/chat/completions`, `/health`) chạy trên GPU L4 với cơ chế bảo mật Bearer Token và scale-to-zero tự động sau 120 giây.

### Bước 3.1: Viết file `modal_infra/serve_llm.py`
Triển khai `modal_infra/serve_llm.py` tuân thủ đúng các thông số trong `CHATBOT_SPEC.md`:
- **Base Image:** `modal.Image.from_registry("ghcr.io/ggml-org/llama.cpp:server-cuda", add_python="3.12")`.
- **GPU & Scaling:**
  - `gpu="L4"` (Profile A mặc định).
  - `min_containers=0`, `max_containers=1`, `scaledown_window=120`, `timeout=600`.
  - `@modal.concurrent(max_inputs=8)` (cho phép xử lý đồng thời `/health` và chat request trên cùng 1 GPU container mà không nhân bản thêm container mới).
- **Mount Volume:** `volumes={"/models": vol.read_only()}` (chế độ chỉ đọc để tránh ghi nhầm dữ liệu vào Volume).
- **Web Server Decorator:** `@modal.web_server(port=8000, startup_timeout=180)` (cấp đủ 3 phút cho cold-start đọc ~18 GB vào VRAM).
- **Khởi chạy tiến trình:** `subprocess.Popen` gọi `llama-server` với đầy đủ cờ bảo mật (`--api-key`), GPU offload (`-ngl 999`), Flash Attention (`--flash-attn on`), context window (`--ctx-size 8192`), và alias (`--alias gemma-4-31b-crack`).

**Mã nguồn mẫu cho `modal_infra/serve_llm.py`:**
```python
import os
import subprocess
import modal

APP_NAME = "gemma4-crack-chatbot"
VOLUME_NAME = "gemma4-31b-crack-weights"
MOUNT_DIR = "/models"

# Profile A (Default - Tiết kiệm): GPU="L4", FILE="gemma-4-31b-jang-crack-Q4_K_M.gguf", CTX=8192
# Profile B (Chất lượng cao):      GPU="L40S", FILE="gemma-4-31b-jang-crack-Q5_K_M.gguf", CTX=32768
GPU_TYPE = "L4"
MODEL_FILENAME = "gemma-4-31b-jang-crack-Q4_K_M.gguf"
CTX_SIZE = "8192"
MODEL_ALIAS = "gemma-4-31b-crack"
PORT = 8000

app = modal.App(APP_NAME)
vol = modal.Volume.from_name(VOLUME_NAME, create_if_missing=False)

llama_image = modal.Image.from_registry(
    "ghcr.io/ggml-org/llama.cpp:server-cuda",
    add_python="3.12",
)


@app.function(
    image=llama_image,
    gpu=GPU_TYPE,
    volumes={MOUNT_DIR: vol.read_only()},
    secrets=[modal.Secret.from_name("chatbot-secrets")],
    min_containers=0,
    max_containers=1,
    scaledown_window=120,
    timeout=600,
)
@modal.concurrent(max_inputs=8)
@modal.web_server(port=PORT, startup_timeout=180)
def serve():
    api_key = os.environ.get("CHATBOT_API_KEY")
    if not api_key:
        raise RuntimeError("Missing CHATBOT_API_KEY in Modal secret 'chatbot-secrets'.")

    model_path = f"{MOUNT_DIR}/{MODEL_FILENAME}"
    if not os.path.exists(model_path):
        raise FileNotFoundError(
            f"Model file not found at {model_path}. Run Phase 2 download_model.py first."
        )

    cmd = [
        "/app/llama-server",
        "-m", model_path,
        "--host", "0.0.0.0",
        "--port", str(PORT),
        "-ngl", "999",
        "--flash-attn", "on",
        "--ctx-size", CTX_SIZE,
        "--alias", MODEL_ALIAS,
        "--api-key", api_key,
        "--metrics",
    ]

    print(f"[BOOT] Launching llama-server on {GPU_TYPE} with {MODEL_FILENAME} (ctx={CTX_SIZE})")
    subprocess.Popen(cmd)
```

*(Lưu ý kỹ thuật: Đường dẫn binary trong image `ghcr.io/ggml-org/llama.cpp:server-cuda` thường là `/app/llama-server` hoặc nằm sẵn trong `PATH` với tên `llama-server`. Nếu khi test ở Bước 3.2 báo không tìm thấy `/app/llama-server`, đổi phần tử đầu của `cmd` thành `"llama-server"`.)*

### Bước 3.2: Chạy thử nghiệm tạm thời (Ephemeral Test)
Chạy lệnh sau để theo dõi trực tiếp log CUDA, lượng VRAM chiếm dụng và bắt sớm lỗi cú pháp (nếu có):
```bash
uv run modal serve modal_infra/serve_llm.py
```
- Modal sẽ in ra một URL tạm (`...-dev.modal.run`).
- Thử gửi 1 request `/health` bằng `curl` để kích hoạt container load model và quan sát log:
  - Xác nhận tất cả layers đã offload lên CUDA GPU (không báo OOM).
  - Bấm `Ctrl + C` để dừng bản dev sau khi kiểm tra ổn.

### Bước 3.3: Deploy chính thức lên Modal
Chạy lệnh deploy cố định để lấy URL ổn định:
```bash
uv run modal deploy modal_infra/serve_llm.py
```
- Ghi lại URL chính thức được in trên terminal (dạng `https://<your-workspace>--gemma4-crack-chatbot-serve.modal.run`).

### Verification Gate 3 (Dừng & Kiểm tra trước khi sang Phase 4)
Thay `<BASE_URL>` bằng URL vừa nhận (không có `/v1`) và `<API_KEY>` bằng key trong Secret, chạy 3 test sau từ terminal local:

1. **Test 1 — Kiểm tra Health & Cold Start:**
   ```bash
   curl -i "<BASE_URL>/health"
   ```
   *Kỳ vọng:* Chờ ~25–45 giây (nếu container đang ngủ), sau đó trả về `HTTP/2 200` với `{"status":"ok"}`.

2. **Test 2 — Kiểm tra Bảo mật (không gửi API key):**
   ```bash
   curl -i -X POST "<BASE_URL>/v1/chat/completions" \
     -H "Content-Type: application/json" \
     -d '{"model":"gemma-4-31b-crack","messages":[{"role":"user","content":"Hello"}]}'
   ```
   *Kỳ vọng:* Trả về **`401 Unauthorized`**.

3. **Test 3 — Kiểm tra Inference có API key & `repeat_penalty`:**
   ```bash
   curl -s -X POST "<BASE_URL>/v1/chat/completions" \
     -H "Content-Type: application/json" \
     -H "Authorization: Bearer <API_KEY>" \
     -d '{
       "model": "gemma-4-31b-crack",
       "messages": [{"role": "user", "content": "Chào bạn, hãy tự giới thiệu trong 2 câu bằng tiếng Việt."}],
       "temperature": 0.7,
       "top_p": 0.95,
       "repeat_penalty": 1.2,
       "max_tokens": 128
     }'
   ```
   *Kỳ vọng:* Trả về JSON hợp lệ chứa câu trả lời tiếng Việt mạch lạc, không lặp từ.

**Điều kiện Pass:**
- [ ] Cả 3 bài test `curl` đạt kết quả kỳ vọng.
- [ ] Mở Modal Dashboard → Apps → `gemma4-crack-chatbot` → Logs ghi nhận tốc độ sinh token (tokens/s) ổn định và không có cảnh báo OOM.

---

## Phase 4: Xây dựng Ứng dụng Chatbot Local (Client + Streamlit UI)

**Mục tiêu:** Tạo giao diện web chạy hoàn toàn trên máy local, kết nối mượt tới Modal API với streaming theo thời gian thực, xử lý cold-start thân thiện và cho phép tinh chỉnh tham số chat.

### Bước 4.1: Tạo file `.env` trên máy Local
Sao chép `.env.example` thành `.env` và điền thông số thật từ Phase 1 & Phase 3:
```bash
# macOS / Linux: cp .env.example .env
# Windows PS:    Copy-Item .env.example .env
```
Đảm bảo trong `.env`:
- `MODAL_API_URL` kết thúc bằng `/v1` (ví dụ: `https://myuser--gemma4-crack-chatbot-serve.modal.run/v1`).
- `CHATBOT_API_KEY` trùng khớp với Secret trên Modal.
- `MODEL_NAME=gemma-4-31b-crack`.

### Bước 4.2: Viết file `local_app/client.py`
Tạo file rỗng `local_app/__init__.py` và viết `local_app/client.py` đáp ứng các yêu cầu sau:
- Đọc cấu hình từ `.env` qua `python-dotenv`, báo lỗi rõ ràng nếu thiếu `MODAL_API_URL` hoặc `CHATBOT_API_KEY`.
- Khởi tạo `OpenAI(base_url=..., api_key=..., timeout=180.0, max_retries=1)` để không bị ngắt kết nối khi GPU đang cold-start.
- Cung cấp hàm `check_server_health()` gọi `GET <base_url_without_v1>/health` với timeout 150s để người dùng có thể bấm "Đánh thức GPU" chủ động nếu muốn.
- Cung cấp generator `stream_chat_completion(...)`:
  - Truyền mặc định `temperature=0.7`, `top_p=0.95`, `max_tokens=2048`, `stream=True`.
  - Truyền `extra_body={"repeat_penalty": repeat_penalty}` (mặc định `1.2`) theo đúng khuyến nghị trong `CHATBOT_SPEC.md`.
  - Yield từng mẩu văn bản (`delta.content`), bắt và chuyển hóa các lỗi `AuthenticationError`, `APITimeoutError`, `APIConnectionError` thành thông báo tiếng Việt dễ hiểu.

**Mã nguồn mẫu cho `local_app/client.py`:**
```python
import os
from typing import Generator
import httpx
from dotenv import load_dotenv
from openai import APIConnectionError, APITimeoutError, AuthenticationError, OpenAI

load_dotenv()


class ModalLLMClient:
    def __init__(self) -> None:
        self.base_url = os.getenv("MODAL_API_URL", "").strip().rstrip("/")
        self.api_key = os.getenv("CHATBOT_API_KEY", "").strip()
        self.model_name = os.getenv("MODEL_NAME", "gemma-4-31b-crack").strip()

        if not self.base_url or not self.api_key:
            raise ValueError(
                "Thiếu MODAL_API_URL hoặc CHATBOT_API_KEY trong file .env. "
                "Vui lòng kiểm tra lại cấu hình theo .env.example."
            )

        self.health_url = (
            self.base_url[:-3] + "/health"
            if self.base_url.endswith("/v1")
            else self.base_url + "/health"
        )

        self.client = OpenAI(
            base_url=self.base_url,
            api_key=self.api_key,
            timeout=180.0,
            max_retries=1,
        )

    def check_health(self, timeout: float = 150.0) -> tuple[bool, str]:
        try:
            resp = httpx.get(self.health_url, timeout=timeout)
            if resp.status_code == 200:
                return True, "GPU trên Modal đã sẵn sàng (200 OK)."
            return False, f"Server phản hồi mã {resp.status_code}: {resp.text}"
        except httpx.TimeoutException:
            return False, "Hết thời gian chờ khi đánh thức GPU (timeout)."
        except httpx.RequestError as exc:
            return False, f"Lỗi kết nối tới Modal: {exc}"

    def stream_chat(
        self,
        messages: list[dict[str, str]],
        temperature: float = 0.7,
        top_p: float = 0.95,
        repeat_penalty: float = 1.2,
        max_tokens: int = 2048,
    ) -> Generator[str, None, None]:
        try:
            stream = self.client.chat.completions.create(
                model=self.model_name,
                messages=messages,
                temperature=temperature,
                top_p=top_p,
                max_tokens=max_tokens,
                stream=True,
                extra_body={"repeat_penalty": repeat_penalty},
            )
            for chunk in stream:
                if not chunk.choices:
                    continue
                delta = chunk.choices[0].delta
                if delta and delta.content:
                    yield delta.content
        except AuthenticationError:
            yield "\n\n[LỖI 401] API Key không hợp lệ. Kiểm tra lại CHATBOT_API_KEY trong .env và Modal Secret."
        except APITimeoutError:
            yield "\n\n[LỖI TIMEOUT] Quá thời gian chờ phản hồi từ Modal GPU. Hãy thử gửi lại sau vài giây."
        except APIConnectionError as exc:
            yield f"\n\n[LỖI KẾT NỐI] Không thể kết nối tới Modal Endpoint: {exc}"
        except Exception as exc:
            yield f"\n\n[LỖI KHÔNG XÁC ĐỊNH] {exc}"
```

### Bước 4.3: Viết file `local_app/app.py` (Streamlit UI)
Triển khai `local_app/app.py` với trải nghiệm người dùng tối ưu cho serverless cold-start:
- **Sidebar:**
  - Ô nhập `System Prompt` (có mặc định thân thiện).
  - Các thanh trượt chỉnh: `temperature` (0.1–1.5, mặc định `0.7`), `top_p` (0.5–1.0, mặc định `0.95`), `repeat_penalty` (1.0–1.5, mặc định `1.2`), `max_tokens` (256–4096, mặc định `2048`).
  - Nút **"Đánh thức / Kiểm tra GPU"** gọi `client.check_health()`.
  - Nút **"Xóa lịch sử chat"** để reset `st.session_state.messages`, tránh tràn `--ctx-size 8192`.
  - Bộ đếm số lượt trao đổi hiện tại trong phiên chat.
- **Khung chat chính:**
  - Hiển thị lịch sử hội thoại bằng `st.chat_message`.
  - Khi người dùng gửi tin nhắn: hiển thị spinner *"Đang kết nối / đánh thức GPU trên Modal (lần đầu mất ~30–45 giây)..."* cho đến khi nhận chunk đầu tiên, sau đó stream chữ mượt ra màn hình bằng `st.write_stream` và lưu kết quả vào `st.session_state.messages`.

**Mã nguồn mẫu cho `local_app/app.py`:**
```python
import streamlit as st
from client import ModalLLMClient

st.set_page_config(
    page_title="Gemma 4 31B CRACK Chatbot (Modal)",
    page_icon="🤖",
    layout="centered",
)

st.title("Gemma 4 31B CRACK — Serverless Chatbot")
st.caption("Local UI + Modal.com GPU (Scale-to-Zero)")


@st.cache_resource
def get_client() -> ModalLLMClient:
    return ModalLLMClient()


try:
    llm_client = get_client()
except ValueError as err:
    st.error(str(err))
    st.stop()

if "messages" not in st.session_state:
    st.session_state.messages = []

with st.sidebar:
    st.header("Cấu hình Inference")
    system_prompt = st.text_area(
        "System Prompt",
        value="Bạn là một trợ lý AI thông minh, trả lời súc tích, chính xác và tự nhiên.",
        height=110,
    )
    temperature = st.slider("Temperature", 0.1, 1.5, 0.7, 0.05)
    top_p = st.slider("Top-P", 0.5, 1.0, 0.95, 0.01)
    repeat_penalty = st.slider("Repeat Penalty", 1.0, 1.5, 1.2, 0.05)
    max_tokens = st.slider("Max Output Tokens", 256, 4096, 2048, 128)

    st.divider()
    st.caption(f"Số tin nhắn trong phiên: **{len(st.session_state.messages)}**")

    if st.button("Đánh thức / Kiểm tra GPU", use_container_width=True):
        with st.spinner("Đang gọi /health trên Modal (tối đa ~45s nếu đang ngủ)..."):
            ok, msg = llm_client.check_health()
        if ok:
            st.success(msg)
        else:
            st.warning(msg)

    if st.button("Xóa lịch sử chat", type="secondary", use_container_width=True):
        st.session_state.messages = []
        st.rerun()

for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])

if prompt := st.chat_input("Nhập tin nhắn của bạn..."):
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    payload_messages = []
    if system_prompt.strip():
        payload_messages.append({"role": "system", "content": system_prompt.strip()})
    payload_messages.extend(st.session_state.messages)

    with st.chat_message("assistant"):
        stream_gen = llm_client.stream_chat(
            messages=payload_messages,
            temperature=temperature,
            top_p=top_p,
            repeat_penalty=repeat_penalty,
            max_tokens=max_tokens,
        )

        # Chờ chunk đầu tiên để hiển thị spinner rõ ràng lúc cold-start
        with st.spinner("Đang kết nối / đánh thức GPU trên Modal (~30–45 giây nếu đang ngủ)..."):
            first_chunk = next(stream_gen, "")

        def combined_stream():
            if first_chunk:
                yield first_chunk
            yield from stream_gen

        full_response = st.write_stream(combined_stream())

    st.session_state.messages.append({"role": "assistant", "content": full_response})
```

### Bước 4.4: Khởi chạy ứng dụng Local
Chạy lệnh từ thư mục gốc dự án:
```bash
uv run streamlit run local_app/app.py
```
Mở trình duyệt tại `http://localhost:8501`.

### Verification Gate 4 (Nghiệm thu End-to-End)
Thực hiện đủ 4 kiểm tra sau để đối chiếu với **Acceptance Criteria** trong `CHATBOT_SPEC.md`:
- [ ] **Test Cold Start & Streaming:** Bấm gửi tin nhắn đầu tiên khi GPU đang ngủ → spinner hiện rõ ràng → chữ stream ra mượt sau ~30–45 giây.
- [ ] **Test Hội thoại dài:** Chat liên tục 5–10 lượt (cả tiếng Việt lẫn bài toán suy luận) → kiểm tra tốc độ phản hồi nhanh (vì container đang warm) và không xuất hiện vòng lặp từ vô tận.
- [ ] **Test Reset Context:** Bấm **"Xóa lịch sử chat"** → giao diện trắng sạch và model không còn nhớ ngữ cảnh cũ.
- [ ] **Test Scale-to-Zero (Quan trọng nhất):** Dừng gửi tin nhắn và chờ **3 phút** (> 120 giây). Vào Modal Dashboard → Apps → `gemma4-crack-chatbot` xác nhận số lượng container đang chạy về **`0`**.

---

## Phase 5: Vận hành, Nâng cấp Profile & Xử lý Sự cố (Runbook)

### 5.1. Theo dõi ngân sách 30 USD/tháng
- Sau buổi sử dụng đầu tiên (~30–60 phút), mở `https://modal.com/settings/usage` để xem chính xác số credit đã trừ.
- **Tinh chỉnh `scaledown_window` trong `modal_infra/serve_llm.py`:**
  - Nếu bạn đọc câu trả lời lâu (2–3 phút mới hỏi tiếp): tăng `scaledown_window=180` để đỡ mất công cold-start lại.
  - Nếu chỉ hỏi vài câu ngắn rồi nghỉ: giảm `scaledown_window=60` để tiết kiệm tối đa từng giây GPU.
  - Sau khi sửa, chạy lại `uv run modal deploy modal_infra/serve_llm.py`.

### 5.2. Hướng dẫn nâng cấp nhanh sang Profile B (L40S + Q5_K_M / Q6_K + Context 32K)
Nếu muốn tăng độ thông minh và chiều dài hội thoại (chấp nhận ~15.4 giờ/tháng thay vì ~37.5 giờ/tháng):
1. Tải thêm file chất lượng cao vào cùng Volume đã có:
   ```bash
   uv run modal run modal_infra/download_model.py --filename gemma-4-31b-jang-crack-Q5_K_M.gguf
   ```
2. Mở `modal_infra/serve_llm.py`, sửa đúng 3 hằng số ở đầu file:
   ```python
   GPU_TYPE = "L40S"
   MODEL_FILENAME = "gemma-4-31b-jang-crack-Q5_K_M.gguf"
   CTX_SIZE = "32768"
   ```
3. Chạy `uv run modal deploy modal_infra/serve_llm.py`. Không cần sửa bất kỳ dòng nào ở `local_app/`.

### 5.3. Bảng xử lý sự cố thường gặp (Troubleshooting)

| Triệu chứng / Lỗi | Nguyên nhân phổ biến | Cách xử lý nhanh |
| :--- | :--- | :--- |
| `CUDA out of memory (OOM)` trên GPU L4 | `Q4_K_M` + KV cache ở `ctx-size 8192` chạm trần 24 GB VRAM. | Giảm `CTX_SIZE = "4096"` hoặc thêm cờ `"-ctk", "q8_0", "-ctv", "q8_0"` (nén KV-cache xuống 8-bit) vào `cmd` trong `serve_llm.py`, sau đó deploy lại. |
| `FileNotFoundError: /app/llama-server` | Đường dẫn binary trong bản cập nhật mới của Docker image thay đổi. | Đổi `"/app/llama-server"` thành `"llama-server"` trong `serve_llm.py`. |
| Lỗi cờ `--flash-attn on` không hợp lệ | Một số bản build `llama.cpp` cũ dùng cờ boolean `--flash-attn` không kèm tham số `on`. | Xóa `"on"` trong `cmd` (chỉ giữ `"--flash-attn"`), hoặc nâng tag image mới nhất. |
| Client báo `Timeout` ở tin nhắn đầu tiên | Cold-start đọc model + compile graph lần đầu mất > 180s. | Kiểm tra Modal Logs xem container có bị lỗi khởi động không; bấm nút **"Đánh thức / Kiểm tra GPU"** trước khi chat. |
| Model bị lặp cụm từ vô hạn | Thiếu `repeat_penalty` hoặc đặt `temperature = 0`. | Giữ `repeat_penalty >= 1.2` và `temperature` trong khoảng `0.6 – 0.8`. |