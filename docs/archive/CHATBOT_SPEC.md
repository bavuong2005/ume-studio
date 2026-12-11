# Technical Specification: Serverless Gemma 4 31B CRACK Chatbot (Modal.com + Local Client)

> **Tài liệu lịch sử — lưu trữ ngày 11/12/2026.** Nội dung phản ánh thiết kế hoặc kiểm chứng tại thời điểm triển khai, không phải đặc tả hiện hành. Các yêu cầu giữ Hacker/Matrix và chuyển Hacker ↔ Pastel đã được thay thế bởi [đặc tả giao diện hiện hành](../UI_SPEC.md).

- **Phiên bản tài liệu:** 1.0
- **Trạng thái:** Ready for Implementation
- **Ngày tạo:** 06/12/2026
- **Kiến trúc mục tiêu:** Hybrid Cloud-Local (Local UI/Logic + Modal.com Serverless GPU & Volume v2)

---

## 1. Tổng quan & Mục tiêu (Overview & Goals)

### 1.1. Bối cảnh bài toán
Người dùng muốn xây dựng một ứng dụng Chatbot cá nhân sử dụng mô hình **Gemma 4 31B CRACK** (phiên bản abliterated), nhưng máy tính cá nhân (Local) có cấu hình phần cứng hạn chế:
- Không có GPU đủ VRAM (cần tối thiểu 24 GB–48 GB VRAM).
- Không đủ dung lượng ổ cứng trống để chứa trọng số mô hình (18 GB–33 GB).

### 1.2. Mục tiêu hệ thống
1. **Zero Local Storage & Compute:** Toàn bộ trọng số model (~18–25 GB) được tải trực tiếp từ Hugging Face và lưu trữ trên **Modal Volume v2** (miễn phí tới 1 TiB/tháng). Máy local chỉ chạy giao diện và logic gọi API (< 100 MB dung lượng).
2. **Serverless GPU Inference:** Triển khai Inference Server tương thích chuẩn OpenAI API trên **Modal.com** với cơ chế **scale-to-zero** (tự tắt khi không dùng, tính tiền theo giây).
3. **Tối ưu ngân sách miễn phí:** Vận hành hoàn toàn trong hạn mức **$30 credit miễn phí/tháng** của gói Modal Starter, có cơ chế khóa trần chi phí (Hard Spending Limit) để không phát sinh phí ngoài ý muốn.

### 1.3. Phạm vi (Scope)
- **In-Scope:**
  - Job tải model trực tiếp từ Hugging Face vào Modal Volume v2.
  - Inference API (`POST /v1/chat/completions`, hỗ trợ SSE Streaming, `GET /health`) được bảo vệ bằng Bearer Token.
  - Ứng dụng Chatbot Local (Streamlit Web UI) quản lý hội thoại, system prompt, tham số sampling và xử lý độ trễ cold-start.
- **Out-of-Scope:**
  - Fine-tuning / LoRA training.
  - Multi-tenant production với hàng chục người dùng truy cập đồng thời.
  - Duy trì container chạy 24/7 (`min_containers > 0`).

---

## 2. Phân tích tương thích Model & Quyết định kỹ thuật (ADR)

### 2.1. Vấn đề tương thích của repo gốc
- Repo gốc `dealignai/Gemma-4-31B-JANG_4M-CRACK` sử dụng định dạng nén **JANG v2 mixed-precision MLX** (Attention 8-bit + MLP 4-bit).
- Định dạng này phụ thuộc vào kiến trúc **Apple Silicon (Metal / vMLX)** và **không thể chạy trực tiếp** trên hạ tầng **Linux + NVIDIA CUDA** của Modal.com.

### 2.2. Quyết định kiến trúc (Architecture Decision)
- **Model thay thế tương đương:** Sử dụng bản chuyển đổi GGUF trực tiếp từ trọng số gốc tại repository **`douyamv/Gemma-4-31B-JANG_4M-CRACK-GGUF`**.
- **Inference Engine:** Sử dụng **`llama.cpp` (`llama-server` bản biên dịch CUDA)** đóng gói sẵn trong container chính thức `ghcr.io/ggml-org/llama.cpp:server-cuda`.
- **Lý do chọn `llama-server`:** Hỗ trợ native định dạng GGUF, quản lý VRAM và KV-cache hiệu quả (hỗ trợ Flash Attention), tích hợp sẵn chuẩn OpenAI API, nhẹ và thời gian khởi động (cold start) nhanh hơn vLLM khi đọc từ Volume.

---

## 3. Kiến trúc hệ thống (System Architecture)

```text
+-----------------------------------+
|      LOCAL MACHINE (Client)       |
|  - Zero GPU / Zero Model Weights  |
|  - Streamlit Web UI (app.py)      |
|  - OpenAI Python SDK (client.py)  |
+-----------------+-----------------+
                  |
                  | HTTPS (POST /v1/chat/completions)
                  | Header: Authorization: Bearer <API_KEY>
                  | Stream: Server-Sent Events (SSE)
                  v
+-----------------------------------+          +------------------------------------+
|    MODAL.COM (Inference Layer)    |          |     MODAL.COM (Storage Layer)      |
|  - @modal.web_server(port=8000)   |  Mount   |  - Modal Volume v2                 |
|  - Image: llama.cpp:server-cuda   |<-------->|  - Name: gemma4-31b-crack-weights  |
|  - GPU: L4 (24GB) hoặc L40S (48GB)| (RO)     |  - Mount path: /models             |
|  - Scale: min=0, max=1            |          |  - Chứa file .gguf (~18-25 GB)     |
+-----------------------------------+          +------------------------------------+
                                                                 ^
                                                                 | (Chạy 1 lần duy nhất)
                                               +------------------------------------+
                                               |   MODAL.COM (CPU Download Job)     |
                                               |  - huggingface_hub + hf_transfer   |
                                               |  - Tải thẳng từ HF -> Volume v2    |
                                               +------------------------------------+
```

---

## 4. Thông số Phần cứng, Model & Chi phí

### 4.1. Hai cấu hình triển khai đề xuất (Profiles)

| Thông số | Profile A: Tiết kiệm (Mặc định) | Profile B: Chất lượng cao |
| :--- | :--- | :--- |
| **File GGUF** | `gemma-4-31b-jang-crack-Q4_K_M.gguf` (~18 GB) | `gemma-4-31b-jang-crack-Q5_K_M.gguf` (~21 GB) hoặc `Q6_K` (~25 GB) |
| **Modal GPU** | **NVIDIA L4 (24 GB VRAM)** | **NVIDIA L40S (48 GB VRAM)** |
| **Đơn giá GPU** | ~$0.80 / giờ (~$0.000222 / giây) | ~$1.95 / giờ (~$0.000542 / giây) |
| **Thời lượng tối đa ($30/tháng)** | **~37.5 giờ / tháng** | **~15.4 giờ / tháng** |
| **Context Window (`--ctx-size`)** | `8192` tokens (an toàn VRAM) | `32768` tokens (thoải mái KV-cache) |
| **Tốc độ ước tính** | ~12–18 tokens/giây | ~25–35 tokens/giây |

### 4.2. Cấu hình Runtime `llama-server`
- `--n-gpu-layers 999`: Đẩy toàn bộ các lớp mạng lên GPU.
- `--flash-attn on`: Bật Flash Attention để giảm tiêu thụ VRAM của KV-cache và tăng tốc xử lý prompt dài.
- `--host 0.0.0.0 --port 8000`: Lắng nghe nội bộ để Modal proxy chuyển tiếp ra HTTPS.
- `--alias gemma-4-31b-crack`: Định danh tên model trả về cho OpenAI SDK.

### 4.3. Tham số Sampling khuyến nghị (Model-Specific)
Theo đặc tính của dòng Gemma 4 31B CRACK:
- `repeat_penalty`: **`1.2`** (Bắt buộc truyền qua `extra_body` để tránh hiện tượng lặp vô hạn trong quá trình suy luận).
- `temperature`: **`0.7`** (Tránh đặt `0.0` nếu bật chế độ suy luận/thinking).
- `top_p`: **`0.95`**

---

## 5. Đặc tả API & Bảo mật (API Contract & Security)

### 5.1. Endpoint & Authentication
- **Base URL:** `https://<modal-workspace>--gemma4-crack-chatbot-serve.modal.run/v1`
- **Cơ chế xác thực:** Bearer Token được kiểm tra trực tiếp bởi cờ `--api-key` của `llama-server`.
- **Quản lý Secret:** API Key được lưu trong **Modal Secret** (tên: `chatbot-secrets`, biến: `CHATBOT_API_KEY`) và file `.env` (bị ignore bởi Git) trên máy local. Tuyệt đối không hardcode key trong mã nguồn.

### 5.2. Danh sách Endpoints
1. `GET /health`
   - Trả về `200 OK` (`{"status": "ok"}`) khi model đã load xong vào VRAM.
   - Trả về `503 Service Unavailable` trong quá trình đang load model.
2. `POST /v1/chat/completions`
   - Tuân thủ chuẩn OpenAI Chat Completions API.
   - Bắt buộc hỗ trợ `"stream": true` để giảm thời gian chờ cảm nhận (TTFT - Time To First Token).

---

## 6. Kiểm soát Chi phí & Độ tin cậy (Cost Control & Reliability)

### 6.1. Cơ chế chống đốt Credit
- `min_containers = 0`: Không giữ container chạy ngầm khi không sử dụng.
- `max_containers = 1`: Chặn hoàn toàn rủi ro nhân bản nhiều GPU song song nếu bị spam request hoặc client retry lỗi.
- `scaledown_window = 120`: Giữ container ấm trong 120 giây (2 phút) sau request cuối cùng để người dùng chat liên tục không bị cold-start, sau đó tự động tắt hẳn.
- **Billing Hard Limit:** Thiết lập giới hạn chi tiêu tối đa trên Modal Dashboard ở mức **$25/tháng** (thấp hơn $30 credit miễn phí) để đảm bảo hóa đơn thẻ tín dụng luôn là $0.

### 6.2. Xử lý Cold Start trên Client
- Thời gian Cold Start ước tính: **25 – 45 giây** (gồm thời gian cấp phát GPU + đọc ~18 GB từ Modal Volume v2 vào VRAM với băng thông ~2.5 GB/s).
- Client local bắt buộc đặt `timeout >= 180.0` giây và hiển thị trạng thái chờ rõ ràng cho người dùng khi gửi tin nhắn đầu tiên.

---

## 7. Tiêu chí nghiệm thu (Acceptance Criteria)

Hệ thống được coi là triển khai thành công khi thỏa mãn toàn bộ các điều kiện sau:
- [ ] **AC1 (Storage):** Máy local không chứa bất kỳ file `.gguf` nào; tổng dung lượng thư mục dự án trên máy local < 100 MB.
- [ ] **AC2 (Cloud Volume):** `modal volume ls gemma4-31b-crack-weights` hiển thị đầy đủ file `.gguf` với dung lượng khớp 100% với Hugging Face.
- [ ] **AC3 (Security):** Gọi API không có header `Authorization` hoặc sai key trả về mã lỗi `401 Unauthorized`.
- [ ] **AC4 (Functionality):** Giao diện Chatbot local gửi tin nhắn và nhận được phản hồi streaming mượt mà (tiếng Việt & tiếng Anh), không bị lặp chữ.
- [ ] **AC5 (Scale-to-Zero):** Sau khi ngừng chat quá 120 giây, kiểm tra Modal Dashboard xác nhận số lượng container đang chạy về `0` và không tiếp tục trừ credit.