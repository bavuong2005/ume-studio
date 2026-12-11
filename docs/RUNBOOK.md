# Runbook — vận hành Chatbot và Twitch

Cập nhật ngày **07/12/2026** theo code hiện có. Cách dùng từng tính năng nằm trong [USER_GUIDE](USER_GUIDE.md); file này dành cho vận hành, dừng hệ thống, quản lý khóa và xử lý sự cố. Tất cả lệnh bên dưới chạy từ root dự án. Đây là hướng dẫn để chủ dự án tự thực hiện; lượt cập nhật tài liệu không chạy các lệnh Modal, OAuth hoặc worker thật.

## 1. Cấu hình đã chốt

| Thành phần | Cấu hình hiện hành |
|---|---|
| Model | `douyamv/Gemma-4-31B-JANG_4M-CRACK-GGUF` |
| File đang phục vụ | `gemma-4-31b-jang-crack-Q4_K_M.gguf` |
| Engine/GPU | `llama-server` CUDA, **L4** |
| Context / alias | `8192` / `gemma-4-31b-crack` |
| Modal App / Function | `gemma4-crack-chatbot` / `serve` |
| Model storage | Modal Volume **v2** `gemma4-31b-crack-weights`, mount read-only tại `/models` khi phục vụ |
| Autoscaling | `min_containers=0`, `max_containers=1`, `scaledown_window=120` |

Nguồn code: [serve_llm.py](../modal_infra/serve_llm.py). Không đổi GPU, engine, context, model hoặc scale-to-zero khi chưa được chủ dự án chấp thuận. Không tải trọng số GGUF về local. Volume lưu model là tài nguyên riêng với GPU container; **không xóa Volume để dừng compute**.

## 2. Các thành phần có vòng đời riêng

| Thành phần | Chạy ở đâu | Dừng bằng cách nào |
|---|---|---|
| FastAPI: AI Chatbot / Twitch V1 / Virtual Audience | Máy local | Ctrl+C ở terminal chạy FastAPI |
| Worker Twitch Assistant V1 | Tiến trình local riêng | Nút Dừng bot hoặc `python -m twitch_bot stop` |
| Worker Virtual Audience | Tiến trình local riêng | Nút Stop hoặc `python -m twitch_audience stop` |
| Endpoint Gemma / GPU container | Modal | Hết việc thì autoscaler về 0; muốn vô hiệu hóa deployment phải Stop App riêng |
| Model weights | Modal Volume | Giữ lại qua các lần dừng/redeploy |

Đóng browser, chuyển workspace hoặc tắt FastAPI **không dừng hai worker**. Dừng Virtual Audience không đồng nghĩa Twitch V1 đã dừng. Hai worker và Chatbot có thể cùng gọi endpoint; chỉ khởi động những chức năng đang cần dùng.

Deployment tồn tại riêng với số container: một App vẫn có thể được deploy trong khi Function không có container chạy. Modal mô tả vòng đời này trong [Apps và deployed Functions](https://modal.com/docs/guide/apps).

## 3. Bắt đầu phiên

Đọc trạng thái local trước khi tạo phiên mới:

```powershell
.venv-fastapi\Scripts\python.exe -m twitch_bot status
.venv-fastapi\Scripts\python.exe -m twitch_audience status
```

Hai lệnh `status` này đọc trạng thái local; không xác thực OAuth, kết nối Twitch, gọi health hay inference. File lock còn trên đĩa chưa chứng minh worker còn chạy; dùng trạng thái/OS lock, không tự xóa lock để vượt singleton.

Mở UI local khi muốn dùng:

```powershell
.\run.bat
```

AI Chatbot là trang mặc định. Mở trang không tạo request Modal mới. Đối chiếu chế độ trước khi bấm Start:

| Thao tác | Kết nối Twitch mới | Request Modal mới |
|---|---|---|
| Mở UI, sửa slider, xóa lịch sử, đổi workspace | Không | Không |
| Chatbot: gửi câu hỏi / bấm Kiểm tra GPU | Không | Có thể đánh thức GPU |
| Twitch V1: Xem preview offline | Không | Không |
| Twitch V1: Start với `dry_run=true` | Có | Không; không gửi chat công khai |
| Virtual Audience: Start mặc định offline | Không | Không; dùng hội thoại mô phỏng |
| Virtual Audience: bật Listen rồi Start trong dry-run | Có | Không; không gửi chat công khai |
| Twitch V1 / Virtual Audience: Start LIVE đã xác nhận | Có | Có thể gọi model và gửi chat khi tới lượt/yêu cầu hợp lệ |

OAuth chỉ được bắt đầu bằng thao tác Kết nối. LIVE cần chủ động kiểm tra đúng kênh/tài khoản, blocklist, giới hạn phiên và Shared Chat. Xem [hướng dẫn chung](USER_GUIDE.md), không lấy việc mở UI hoặc tick checkbox làm bằng chứng worker đã khởi động.

## 4. Kết thúc phiên và xác nhận GPU idle

1. Dùng Stop ở các worker đang chạy. Nếu không còn UI, gửi lệnh local:

   ```powershell
   .venv-fastapi\Scripts\python.exe -m twitch_audience stop
   .venv-fastapi\Scripts\python.exe -m twitch_bot stop
   .venv-fastapi\Scripts\python.exe -m twitch_audience status
   .venv-fastapi\Scripts\python.exe -m twitch_bot status
   ```

2. Chờ worker báo `stopped` và không còn chạy; V1 dùng trường `phase`, Virtual Audience dùng `state` và `running`. `stopping` là đang đợi request đã bắt đầu kết thúc. Stop chặn công việc mới khi tín hiệu được kiểm tra, không thu hồi request/tin đã gửi hoặc chi phí đã dùng. Pause Virtual Audience vẫn tính thời lượng phiên và không phải kết thúc phiên.
3. Tắt FastAPI bằng Ctrl+C sau khi các worker dừng. Không kill toàn bộ Python, xóa lock đang dùng hoặc Start thêm instance để né trạng thái stopping.
4. Nếu giữ deployment sẵn sàng cho lần sau, để autoscaler hiện có xử lý idle; không gọi `/health` lặp để theo dõi.
5. Khi cần, tự chạy snapshot control plane một lần:

   ```powershell
   .venv-fastapi\Scripts\python.exe check_status.py
   ```

`check_status.py` **có gọi mạng tới Modal control plane** bằng quyền CLI hiện có, nhưng code không gửi request health/inference và không gọi Function để tạo GPU container. `containers=0` chỉ cho biết lúc lấy snapshot không có runner của Function chatbot này; không phải số dư credit, hóa đơn hoặc trạng thái mọi App trong workspace. Nếu App đã bị Stop/xóa, lookup có thể lỗi thay vì trả `containers=0`.

Muốn endpoint không nhận request nữa, chủ dự án tự **Stop App `gemma4-crack-chatbot` trong Modal Dashboard** sau khi đã dừng các nguồn request. Stop deployment khác với idle scale-to-zero: endpoint sau Stop có thể trả 404; xem mục khôi phục bên dưới. Không xóa model Volume.

## 5. Chi phí và ngân sách

Không có request mới từ UI không có nghĩa GPU đã tắt: request đang xử lý, thời gian giữ ấm hoặc client/worker khác vẫn có thể giữ GPU hoạt động. Lưu trữ và các hạng mục khác được tính riêng; xem [Modal Billing](https://modal.com/docs/guide/billing) và [bảng giá hiện hành](https://modal.com/pricing), không suy tổng phí từ một mức giá GPU.

**Workspace budget / usage limit** giới hạn tổng usage **trước credit**. **Spend limit** giới hạn khoản phải trả **sau credit**; đây là hai mức khác nhau. Tự xem kỳ thanh toán, credit áp dụng, usage và net charges trong Usage & Billing. Không suy số dư từ container hoặc token, và không tự thay các limit đã đặt. Đối chiếu [Modal Budgets](https://modal.com/docs/guide/budgets).

Runbook không cố định mức limit, số dư, số giờ miễn phí hoặc đơn giá đã chép từ lần trước. Giới hạn tin/phút của bot chỉ giảm tần suất; không thay spending limit. Burst/Rest cho phép autoscaler nghỉ khi không có request khác, không chứng minh GPU đã về 0. Không điều chỉnh `scaledown_window=120` để xử lý một vấn đề UI.

## 6. Khóa API và các loại credential

`CHATBOT_API_KEY` là **khóa truy cập riêng của endpoint Gemma trên Modal** trong kiến trúc dự án. Máy local chạy UI/worker; model chạy từ Volume trên GPU Modal nên hai bên cần giao tiếp qua API. Khóa local phải khớp khóa server:

| Credential | Mục đích / nơi dùng |
|---|---|
| `CHATBOT_API_KEY` | `.env` local gửi xác thực; Modal Secret `chatbot-secrets` cung cấp cùng giá trị để `llama-server --api-key` kiểm tra |
| `MODAL_API_URL` | URL endpoint của chính dự án; client yêu cầu HTTPS và kết thúc `/v1` |
| Quyền đăng nhập Modal CLI | Quản lý App, Secret, Volume và đọc control plane; không phải khóa chat |
| `HF_TOKEN` nếu cần | Quyền tải model từ Hugging Face trong luồng downloader; không phải khóa chat |
| `TWITCH_CLIENT_ID` / client secret nếu dùng | Cấu hình Twitch OAuth của ứng dụng local |
| Twitch access/refresh tokens | Danh tính tài khoản chat: V1 ở `.secrets/twitch_tokens.json`; ba slot ở `.secrets/twitch_slot_{1,2,3}.json` |

[Client của dự án](../local_app/client.py) khởi tạo SDK với `base_url=MODAL_API_URL`; [server](../modal_infra/serve_llm.py) đọc khóa từ Secret. Với URL trỏ đúng Modal của dự án, việc dùng thư viện `OpenAI` không làm request tự đi tới OpenAI/Gemini. Tiền tố `sk-` tự nó không chứng minh khóa do nhà cung cấp nào cấp. Không nhập URL lạ rồi gửi khóa vào đó.

Modal Secret được tiêm vào container dưới dạng biến môi trường theo [Modal Secrets](https://modal.com/docs/guide/secrets). `llama-server` dùng `--api-key` để xác thực, nhưng tài liệu upstream ghi **`/health` là public, không kiểm API key**. Vì vậy health 200 không kiểm chứng khóa chat, và khóa không chặn mọi request có thể đánh thức endpoint. Xem [llama-server authentication và health](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md?plain=1).

<a id="key-rotation"></a>
## 7. Thay khóa khi đã chia sẻ hoặc nghi bị lộ — thao tác thủ công

Khóa đã được dán vào hội thoại nên được thay trước khi tiếp tục dùng endpoint. Không chép lại khóa cũ vào tài liệu, ảnh, command line hoặc log. Lượt cập nhật này không tự sửa `.env`, Secret hay deployment.

1. Stop cả hai worker, chờ request đang chạy kết thúc rồi tắt FastAPI. Ngừng các client khác dùng endpoint.
2. Nếu cần thu hồi quyền truy cập cũ ngay trong quy trình bảo trì, tự Stop App trên Modal Dashboard và xác nhận container cũ đã dừng. Endpoint sẽ tạm không phục vụ; **không coi việc chỉ Save Secret là thu hồi khóa trong tiến trình cũ**.
3. Tạo khóa ngẫu nhiên mới bằng công cụ lưu mật khẩu hoặc bộ sinh bí mật đáng tin cậy, giữ riêng trên máy. Không gửi khóa mới vào chat.
4. Trong Modal Dashboard → Secrets → `chatbot-secrets`, sửa **chỉ `CHATBOT_API_KEY`**. Giữ các biến khác, ví dụ `HF_TOKEN` nếu đang có. Cập nhật cùng giá trị trong `.env` local. Không thay toàn bộ Secret bằng một file `.env` hoặc lệnh force có thể làm mất biến cũ.
5. Tự deploy/khởi động lại theo mục 8 để server mới nạp khóa mới. `serve_llm.py` đọc khóa lúc khởi động và đưa nó vào argv của `llama-server`; thay file/Secret không thay argv của process đang chạy. Chờ container cũ kết thúc trước khi coi khóa cũ đã hết tác dụng. Modal có thể chuyển phiên bản theo rolling deployment, giữ container cũ xử lý request đã nhận; xem [Updating deployments](https://modal.com/docs/guide/managing-deployments#updating-deployments).
6. Mở lại FastAPI và Start các worker cần dùng bằng xác nhận mới. UI cache client; phải restart sau khi đổi môi trường. Client dùng `load_dotenv(..., override=False)`: biến đã export trong shell/OS có thể ưu tiên hơn `.env`, nên phải đồng bộ hoặc bỏ giá trị cũ ở nơi đó mà không in khóa ra màn hình.
7. Khi chủ động chấp nhận một request có thể dùng GPU, thử một câu chat đơn giản để xác nhận xác thực mới hoạt động. Health 200 một mình không đủ. Lượt cập nhật tài liệu không thực hiện kiểm tra mạng này.

## 8. Khôi phục sau khi Stop App hoặc đổi Secret

Không cần tải lại model nếu Volume vẫn còn. Kiểm tra đúng Modal workspace/environment, Secret `chatbot-secrets`, tên App và file model trong cấu hình trước khi redeploy. Lệnh sau thay deployment; **chỉ tự chạy khi đã sẵn sàng dùng hạ tầng/credit**:

```powershell
.venv\Scripts\modal.exe deploy modal_infra/serve_llm.py
```

Đối chiếu URL deployment trả về với `MODAL_API_URL` local, giữ đúng hậu tố `/v1`, tránh thêm hai lần. Restart UI nếu đổi `.env`. Lần gửi chat hoặc bấm kiểm tra GPU sau đó có thể cold start. Stop App làm endpoint không sẵn sàng; scale-to-zero vẫn giữ deployment để nhận request về sau. Quy trình deploy được mô tả trong [Managing deployments](https://modal.com/docs/guide/managing-deployments).

Không tự chạy `modal setup`, downloader, `modal run`, `modal deploy` hoặc một lượt LIVE để xử lý tài liệu hay kiểm tra offline. Đăng nhập trình duyệt, thay Billing/limit và thao tác compute phải do chủ dự án thực hiện hoặc chấp thuận riêng.

## 9. Xử lý sự cố

| Hiện tượng | Kiểm tra / hành động |
|---|---|
| HTTP 401 | So khóa local và Secret qua nơi lưu an toàn; kiểm tra biến shell ưu tiên `.env`. Restart client/UI và server mới sau rotation; không in khóa. |
| HTTP 404 khi Chat hoặc Check GPU | URL `/v1` sai hoặc deployment bị Stop/không tồn tại. Không phải lỗi OAuth Twitch; phục hồi deployment theo mục 8 nếu muốn dùng lại. |
| HTTP 503 / model đang nạp | Chatbot có đường chờ health rồi replay một lần trước stream cho 503. Đường Twitch dùng client timeout 110s, retries 0 và không health polling; không spam Start/health để ép khởi động. |
| Timeout / STOPPING lâu | Chatbot mặc định timeout 180s, health 150s; Twitch dùng HTTP timeout 110s. Đây không phải cam kết tổng thời gian tường. Chờ request đã bắt đầu kết thúc, không vượt lock bằng instance mới. |
| CUDA OOM | Đọc log; không tự nâng GPU hoặc đổi context. Phương án context/KV cache chỉ áp dụng sau khi chủ dự án chấp thuận và kiểm thử lại. |
| Không thấy binary / cờ flash-attn lỗi | Code thử `/app/llama-server` rồi PATH. Kiểm tra image và `--help` của đúng bản; không tự đổi engine/GPU. |
| Trả lời trống / thinking chiếm output | Client hiện dùng `enable_thinking=false`; không tự bật reasoning hoặc tăng token vượt thiết kế để chữa lỗi. |
| Hội thoại vượt context / lặp chữ | Xóa lịch sử hoặc giảm Max Output Tokens; Chatbot mặc định repeat penalty 1.2. Không tự tăng context/GPU. |
| Twitch connected nhưng không có tin công khai | Kiểm tra dry-run/Listen, cooldown/Rest/cap, đúng lệnh `!ai` hoặc mention với V1 và đúng tài khoản/kênh. Dry-run không gửi công khai. |
| `auth_error` / `auth_revoked` / tài khoản sai | Stop worker, OAuth lại đúng tài khoản/slot rồi xác nhận Start mới; không sửa token JSON hoặc bỏ kiểm tra danh tính. |
| Shared Chat / trùng tài khoản | Stop, kiểm tra Shared Chat và ba slot khác nhau. Không bỏ guard hoặc tự chuyển sang cách gửi khác. |
| `blocked_output` | Bỏ gửi là hành vi dự kiến; rà ngữ cảnh/blocklist, không tắt hết bộ lọc để ép gửi. |
| `send_dropped` / `is_sent=false` | Twitch có thể chặn do AutoMod/hạn chế kênh. HTTP 200 không bảo đảm đã gửi; không resend mù khi timeout không rõ kết quả. |
| Không có tin Virtual Audience | Kiểm tra Burst/Rest và caps; mô phỏng dùng nhịp thật. Cue có thể đánh thức Rest nhưng không bỏ cap. |
| PermissionError / config hỏng | Writer có retry ngắn. Kiểm tra quyền/antivirus sau khi dừng worker; không tự xóa Secret/lock hoặc ghi đè cấu hình chỉ để mở UI. |
| Port 8000 hoặc callback 8765 bận | Dùng đúng UI hiện có hoặc hủy flow OAuth cũ; không kill process lạ. Redirect/port phải khớp cấu hình Twitch. |
| Tưởng vẫn mất credit khi không chat | Kiểm tra cả hai worker và client khác, chờ idle rồi đọc control-plane snapshot và Usage & Billing; không dùng health làm monitor idle. |

## 10. Log, runtime và bảo trì

| Vị trí | Dùng để làm gì |
|---|---|
| `artifacts/twitch/status.json`, `events.jsonl` | Trạng thái và event metadata của Twitch V1 |
| `artifacts/audience/status.json`, `events.jsonl` | Trạng thái và tối đa 500 event metadata của Virtual Audience |
| `artifacts/audience/feed.json`, `cue.jsonl` | IPC chat/cue hữu hạn, không phải kho lịch sử: feed tối đa 15 tin, lọc TTL 10 phút; cue inbox tối đa 32 mục |
| `.logs/twitch/`, `.logs/audience/` | Log/lock runtime; không xóa lock đang dùng |
| `artifacts/checks/`, `artifacts/logs/`, `artifacts/screenshots/` | Bằng chứng test và ảnh giao diện |
| `.env`, `.secrets/` | Bí mật local; không commit/chia sẻ vào báo cáo |

Sau crash, snapshot chat có thể còn trên đĩa dù reader bỏ tin hết TTL. Stop sạch xóa feed của worker theo thiết kế. Không chia sẻ cả thư mục runtime để nhờ debug; chỉ gửi thông tin đã lọc, không token, password, API key hoặc raw exception.

Nếu cần đọc log deployment, chủ dự án tự mở Logs trong Modal Dashboard. Đọc log/control plane là hoạt động mạng quản trị, khác với gọi inference; vẫn kiểm tra và che dữ liệu nhạy cảm trước khi chia sẻ.

Giữ `uv.lock` để tái lập môi trường. Backup code và cấu hình mẫu; loại `.env`, `.secrets/`, runtime, `.logs/`, `.venv/`, `.tools/` khỏi bản chia sẻ. Cấu hình thật nếu cần backup phải lưu riêng tư. Không tải model về ổ cứng local để backup.

## 11. Nâng profile và kiểm tra lại

Chỉ xem xét profile khác khi chủ dự án yêu cầu. Kiểm tra metadata/tên file thực tế của repo Hugging Face trước; không coi bảng ví dụ Q5/Q6 trong tài liệu cũ là bằng chứng file hiện có. Chốt GPU, quant, context và chi phí trước khi sửa code hoặc tải vào Modal Volume. Không tự đổi sang vLLM, tải model local hoặc thay API key chỉ vì đổi profile.

Kiểm tra hồi quy offline hiện hành:

```powershell
.venv-fastapi\Scripts\python.exe tests/run_backend_regression.py
```

Các báo cáo Phase là lịch sử kiểm thử; xem [báo cáo Virtual Audience Phase 5](archive/VIRTUAL_AUDIENCE_PHASE_5.md) và [hướng dẫn chung](USER_GUIDE.md#verification). Các script root `verify_phase3.py`, `verify_phase4.py`, `verify_phase4_idle.py` là kiểm tra LIVE có thể dùng GPU, không thuộc gate offline và không được lập lịch lặp để monitor.

Sau thay dependency/image/engine hoặc cấu hình inference, chọn lại các gate phù hợp trong [kế hoạch Chatbot](archive/CHATBOT_PLAN.md) và [kế hoạch Virtual Audience](archive/VIRTUAL_AUDIENCE_PLAN.md). OAuth thật, Twitch thật, một lượt LIVE và Usage/scale-to-zero là nghiệm thu thủ công riêng. Lượt cập nhật runbook không đăng nhập tài khoản, xác nhận số dư, gọi inference hoặc kiểm chứng GPU/billing thật.

## Nguồn đối chiếu

Các quy tắc nền tảng đã đối chiếu tài liệu công khai chính thức ngày **07/12/2026**; không phải kết quả đọc tài khoản riêng:

- [Modal Apps / deployed Functions](https://modal.com/docs/guide/apps)
- [Modal Secrets](https://modal.com/docs/guide/secrets)
- [Managing deployments và chuyển phiên bản](https://modal.com/docs/guide/managing-deployments)
- [Modal Budgets / spend limits](https://modal.com/docs/guide/budgets)
- [Modal Billing](https://modal.com/docs/guide/billing) và [Pricing](https://modal.com/pricing)
- [llama-server: API-key authentication và public health](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md?plain=1)
