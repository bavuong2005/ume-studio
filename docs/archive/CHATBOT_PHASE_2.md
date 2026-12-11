# Phase 2 — kết quả tại Verification Gate 2

> **Tài liệu lịch sử — lưu trữ ngày 11/12/2026.** Nội dung phản ánh thiết kế hoặc kiểm chứng tại thời điểm triển khai, không phải đặc tả hiện hành. Các yêu cầu giữ Hacker/Matrix và chuyển Hacker ↔ Pastel đã được thay thế bởi [đặc tả giao diện hiện hành](../UI_SPEC.md).

Đã tạo modal_infra/download_model.py và chạy thành công job CPU-only:
- CPU 4, RAM 8192 MiB, timeout 3600; không khai báo GPU.
- Image Python 3.12 + huggingface_hub[hf_transfer] (giữ nhánh <1.0 để dùng hf_transfer).
- Mount Volume gemma4-31b-crack-weights tại /models; HF_TOKEN tùy chọn từ Secret.
- Hỗ trợ --repo-id, --filename, --list-only; kiểm tra kích thước file có sẵn trước khi skip.
- Tải theo revision cố định của metadata; gọi vol.commit() sau download.

## Kết quả

Repo: douyamv/Gemma-4-31B-JANG_4M-CRACK-GGUF
Revision: ed3a8120d4da414573688d0130f061d3b4130372
File: /models/gemma-4-31b-jang-crack-Q4_K_M.gguf
Kích thước: 18,687,057,344 byte (17.40 GiB), khớp metadata Hugging Face.
Log xác nhận [DONE] Saved & committed; CLI kết thúc exit code 0 / App completed.
CLI có cảnh báo timeout chờ final app logs sau khi job đã hoàn tất.
Kiểm tra độc lập modal volume ls xác nhận file tồn tại trên Volume.
Run: https://modal.com/apps/vule2552005/main/ap-LhcF4qYUliotyEthat2rzT

## Verification Gate 2

- [x] GGUF trên cloud Volume, kích thước khớp Hugging Face.
- [x] Không có GGUF local (quét toàn bộ thư mục dự án).
- [ ] Tổng thư mục local <100 MB: chưa đạt; đo được 867,783,392 byte
      gồm .venv, .tools và dependencies. Đây là chênh lệch đã báo từ Phase 1.

Gate 2 chưa PASS toàn bộ theo nguyên văn CHATBOT_PLAN.md vì tiêu chí dung lượng local.
Không tự di chuyển hoặc xóa môi trường đang hoạt động để che chênh lệch.
Cần thống nhất xử lý tiêu chí này trước khi tiếp tục Phase 3.

Lệnh kiểm tra từ thư mục dự án (PowerShell):

```powershell
$env:PYTHONUTF8='1'
.\.venv\Scripts\modal.exe volume ls gemma4-31b-crack-weights
Get-ChildItem -Recurse -Force -File -Filter *.gguf
```

Chưa tạo serve_llm.py, chưa deploy, chưa cấp GPU. Giữ nguyên L4 + Q4_K_M.
DỪNG tại Verification Gate 2.

Cập nhật: người dùng đã chấp nhận dung lượng môi trường local và xác nhận workspace; Phase 2 hoàn tất theo xác nhận trước khi bắt đầu Phase 3.
