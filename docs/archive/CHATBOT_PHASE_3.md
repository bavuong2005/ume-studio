# Phase 3 — triển khai và Verification Gate 3

> **Tài liệu lịch sử — lưu trữ ngày 11/12/2026.** Nội dung phản ánh thiết kế hoặc kiểm chứng tại thời điểm triển khai, không phải đặc tả hiện hành. Các yêu cầu giữ Hacker/Matrix và chuyển Hacker ↔ Pastel đã được thay thế bởi [đặc tả giao diện hiện hành](../UI_SPEC.md).

## Deployment

Base URL: https://vule2552005--gemma4-crack-chatbot-serve.us-east.modal.run
OpenAI base URL: https://vule2552005--gemma4-crack-chatbot-serve.us-east.modal.run/v1
App: ap-KaFSv711mCKd1uh6eBDTx8

Cấu hình giữ nguyên: L4 + Q4_K_M, context 8192, min_containers=0,
max_containers=1, scaledown_window=120, timeout=600, max_inputs=8.
Volume gemma4-31b-crack-weights mount read-only tại /models.
llama-server CUDA dùng CHATBOT_API_KEY từ chatbot-secrets; không hardcode key.
Xóa ENTRYPOINT gốc của image để Modal khởi động worker Python; bật -lv 4 để
xác minh offload/timing. Không thay engine/model/GPU hoặc chính sách scale.

## Kết quả kiểm tra thực tế

- Dev: /health ban đầu 503 Loading model, sau đó 200; đã dừng app dev.
- URL chính thức: health 200, lần cold start đo 26.81 giây.
- Thiếu key: 401; sai key: 401.
- Log: NVIDIA L4, offloaded 61/61 layers to GPU, model loaded; không có OOM.
- Sinh token khoảng 11.86–11.91 token/giây trong các request đã kiểm tra.
- Tiếng Việt: có câu trả lời hoàn chỉnh sau khi tắt thinking cho request ngắn.
- SSE tiếng Anh: 17 content chunks, nhận [DONE].

### Khác biệt cần lưu ý với test mẫu của CHATBOT_PLAN.md

Request gốc max_tokens=128 mặc định bật thinking: HTTP 200 nhưng content rỗng,
finish_reason=length; hết token trong reasoning. Vì vậy bài test gốc chưa đạt
kỳ vọng câu trả lời hiển thị. Kiểm tra bổ sung vẫn max_tokens=128 và giữ nguyên
sampling, thêm chat_template_kwargs={"enable_thinking": false}, đã trả content
bình thường, finish_reason=stop. Đây là tham số request, không sửa mặc định server.

Kết luận: triển khai và kiểm tra API hoạt động; Gate 3 đạt với điều chỉnh request
như trên, không tuyên bố test mẫu nguyên văn đã pass. Client ở Phase 4 cần truyền
chat_template_kwargs.enable_thinking=false cho chế độ trả lời trực tiếp, hoặc
cấp đủ token nếu muốn dùng reasoning. Chưa triển khai Phase 4.

## File tạo

- modal_infra/serve_llm.py
- verify_phase3.py
- PHASE_3_CHECKS.json
- PHASE_3_SERVER.log
- CHATBOT_PHASE_3.md

## Kiểm tra lại (sẽ dùng credit GPU nếu gọi endpoint)

```powershell
$env:PYTHONUTF8='1'
.\.venv\Scripts\python.exe verify_phase3.py
```

Chỉ đọc log, không kích hoạt GPU inference:

```powershell
$env:PYTHONUTF8='1'
.\.venv\Scripts\modal.exe app logs gemma4-crack-chatbot --tail 100
```

Không cần bước deploy thủ công. Không có trọng số model local.
DỪNG tại Verification Gate 3; chờ xác nhận trước Phase 4.
