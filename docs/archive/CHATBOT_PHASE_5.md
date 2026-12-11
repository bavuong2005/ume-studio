# Phase 5 — bàn giao vận hành

> **Tài liệu lịch sử — lưu trữ ngày 11/12/2026.** Nội dung phản ánh thiết kế hoặc kiểm chứng tại thời điểm triển khai, không phải đặc tả hiện hành. Các yêu cầu giữ Hacker/Matrix và chuyển Hacker ↔ Pastel đã được thay thế bởi [đặc tả giao diện hiện hành](../UI_SPEC.md).

Đã đọc và thực hiện phạm vi runbook Phase 5 của CHATBOT_PLAN.md:
- Tạo RUNBOOK.md: ngân sách, cách xem usage, kiểm tra trạng thái không gọi GPU,
  hướng dẫn nâng profile có điều kiện, troubleshooting và lệnh chạy local.
- Tạo check_status.py: chỉ đọc Modal control-plane, không gọi health/inference.
- Không đổi GPU, context, scaledown_window; không deploy hoặc chạy thêm compute.
- Kiểm tra hiện tại: endpoint deployed, 0 container và 0 input đang chạy.
- Kiểm tra repo: chưa có Q5_K_M/Q6_K, nên không chạy các lệnh nâng cấp ví dụ.
- Đối chiếu Modal Docs: phân biệt Usage Limit với Spend Limit; sửa hiểu nhầm
  ban đầu về Spend Limit=25. Đề xuất Usage Limit=25 và Spend Limit=0 để phù hợp
  mục tiêu không trả thêm; người dùng kiểm tra dashboard, agent không tự chỉnh.

File tạo: RUNBOOK.md, check_status.py, PHASE_5_CHECKS.json, CHATBOT_PHASE_5.md.
Đã kiểm tra cú pháp script và chạy đọc trạng thái thật. Chưa xem được số dư credit,
chi phí tích lũy, hoặc giá trị limit riêng tư trong dashboard; cần kiểm tra thủ công.
Các lần test của Phase 2–4 đã dùng compute, không khẳng định chưa trừ credit.

Hoàn tất phần runbook/công cụ Phase 5. Profile B và thay đổi scale là tùy chọn,
chưa được thực thi. Giữ hệ thống ở profile mặc định đã chốt.
