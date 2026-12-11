# Hướng dẫn sử dụng Ume Studio

Một hướng dẫn chung cho **AI Chatbot**, **Twitch Assistant một tài khoản** và **Virtual Audience ba tài khoản**. Các lệnh bên dưới chạy từ thư mục gốc dự án trên Windows. Chi tiết triển khai, khôi phục deployment, đổi khóa và vận hành Modal nằm riêng trong [RUNBOOK](RUNBOOK.md).

## Mục lục

- [Bắt đầu nhanh](#quick-start)
- [Cấu hình và ý nghĩa API key](#configuration)
- [Thiết lập OAuth Twitch dùng chung](#twitch-oauth)
- [AI Chatbot](#chatbot)
- [Twitch Assistant — một tài khoản](#twitch-assistant)
- [Virtual Audience — ba tài khoản](#virtual-audience)
- [Worker và CLI](#worker-cli)
- [Chi phí và dừng hệ thống](#cost-and-shutdown)
- [File dữ liệu và quyền riêng tư](#data-and-privacy)
- [Xử lý lỗi](#troubleshooting)
- [Kiểm tra offline và nghiệm thu thật](#verification)

<a id="quick-start"></a>
## Bắt đầu nhanh

Giao diện và worker chạy trên máy bạn; model GGUF **Q4_K_M** chạy bằng **llama-server CUDA trên Modal L4**. Model nằm trong Modal Volume v2, không cần tải trọng số về máy local. Cấu hình hiện tại dùng context 8192, tối thiểu 0/tối đa 1 container và cửa sổ scale-down 120 giây.

1. Dùng môi trường `.venv-fastapi` đã tạo trong dự án; xem lệnh đồng bộ dependency trong [README](../README.md). Nếu cần khôi phục môi trường, xem [RUNBOOK](RUNBOOK.md); không tải model GGUF về local để sửa môi trường UI.
2. Kiểm tra `.env` theo [mục cấu hình](#configuration), không in khóa ra terminal/chat. Để thử Virtual Audience offline, chưa cần OAuth Twitch hay API key Modal.
3. Tự mở giao diện khi muốn dùng:

```powershell
Set-Location D:\study\personal-things\gemma4-modal-chatbot
.\run.bat
```

4. Mở địa chỉ FastAPI hiện trong terminal, thường là `http://127.0.0.1:8000`. Nếu cổng đã có đúng ứng dụng này, dùng cửa sổ đang chạy; không khởi động thêm hoặc tắt tiến trình lạ.
5. Chọn tính năng ở đầu sidebar:

| Không gian | Dùng khi | Hành động đầu tiên phù hợp |
|---|---|---|
| **AI Chatbot** — mặc định | Chat văn bản trực tiếp với Gemma, viết/review code, hỏi đáp | Soạn câu hỏi; chỉ gửi khi đã sẵn sàng gọi GPU |
| **Twitch V1 · 1 tài khoản** | Một trợ lý chỉ trả lời khi được gọi bằng lệnh hoặc mention | Dùng **Xem preview offline** trước |
| **Virtual Audience (3 AI)** | Điều phối tối đa ba nhân vật trong một phòng chat | Giữ LIVE và Listen đều tắt, bấm **Start** để mô phỏng offline |

Mở trang, đổi workspace hoặc chỉnh giao diện không tự Start worker, kết nối chat Twitch hay gửi yêu cầu inference mới. Một worker/GPU đã hoạt động từ trước vẫn có thể tiếp tục chạy. Đọc [cách dừng](#cost-and-shutdown) trước khi kết thúc phiên.

<a id="configuration"></a>
## Cấu hình và ý nghĩa API key

### Local và Modal kết nối với nhau thế nào?

```text
Trình duyệt → FastAPI/worker trên máy bạn
           → HTTP API của llama-server trên Modal → Gemma trên GPU L4
```

“Chạy local” ở đây là giao diện và chương trình điều khiển. Phần suy luận vẫn ở Modal nên local cần gửi request qua API tới server của chính dự án.

`CHATBOT_API_KEY` là **khóa dùng chung để bảo vệ endpoint Gemma trên Modal**. Server lấy nó từ Modal Secret `chatbot-secrets` và truyền vào `llama-server --api-key`; client local đọc cùng giá trị từ `.env`. Đây không phải yêu cầu mua hay điền key tài khoản OpenAI/Gemini. Tiền tố `sk-` trong một chuỗi cũng không tự xác định nhà phát hành khóa.

Code sử dụng SDK `OpenAI` như một client cho giao thức tương thích, với `base_url=MODAL_API_URL`. Theo cấu hình chuẩn của dự án, request đi tới URL Modal đã deploy, không tới dịch vụ OpenAI chỉ vì tên thư viện là `OpenAI`. Chi phí sử dụng hạ tầng này được theo dõi ở Modal.

### Những biến cần biết

| Biến trong `.env` | Mục đích |
|---|---|
| `MODAL_API_URL` | URL HTTPS của deployment, phải kết thúc bằng `/v1` |
| `CHATBOT_API_KEY` | Khóa riêng của endpoint; phải trùng giá trị trong Modal Secret `chatbot-secrets` |
| `MODEL_NAME` | Alias model, hiện là `gemma-4-31b-crack` |
| `TWITCH_CLIENT_ID` | Client ID của Twitch Application; cần cho OAuth/đọc hoặc gửi Twitch thật |
| `TWITCH_REDIRECT_URI` | Callback loopback đã đăng ký, mặc định `http://localhost:8765/callback` |
| `TWITCH_CLIENT_SECRET` | Secret nếu loại ứng dụng Twitch/flow đang dùng yêu cầu; giữ kín, không thay thế bằng token tài khoản |

Chỉ dùng `.env.example` làm mẫu. Nếu chưa có `.env`, có thể tạo bản local bằng lệnh sau; lệnh không ghi đè file đã tồn tại:

```powershell
if (-not (Test-Path -LiteralPath .env)) { Copy-Item -LiteralPath .env.example -Destination .env }
```

Điền các giá trị thật bằng trình soạn thảo local, giữ nguyên các thiết lập đang hoạt động. Không đưa `.env`, token hoặc khóa thật vào source, Git hay câu hỏi gửi chatbot. Khi đổi cấu hình môi trường, dừng và khởi động lại FastAPI/worker liên quan để bỏ client và thiết lập đã cache.

Nếu khóa từng bị dán vào chat hoặc chia sẻ ra ngoài, nên đổi đồng thời ở local và Modal. Làm theo [quy trình thay khóa trong RUNBOOK](RUNBOOK.md#key-rotation); thay khóa/deploy không phải bước cần làm chỉ để mở UI hay mô phỏng offline.

<a id="twitch-oauth"></a>
## Thiết lập OAuth Twitch dùng chung

Không cần mục này để chat riêng với Gemma hoặc chạy Virtual Audience offline. Chỉ thực hiện khi bạn chủ động muốn kết nối Twitch thật.

### Chuẩn bị một lần

1. Chuẩn bị tên kênh dạng username, ví dụ `ten_kenh`; không nhập URL, `@` hoặc `#` vào ô tên kênh. Dùng tài khoản bot đúng với danh tính bạn muốn hiển thị khi gửi chat.
2. Mở **[Twitch Developer Console → Applications](https://dev.twitch.tv/console/apps)**, đăng nhập và đăng ký một ứng dụng. Hoàn tất các điều kiện mà Console yêu cầu cho tài khoản/loại ứng dụng của bạn.
3. Đăng ký callback chính xác `http://localhost:8765/callback`, hoặc một địa chỉ loopback khác được cấu hình giống hệt ở cả Console và `.env`.
4. Lưu Client ID vào `TWITCH_CLIENT_ID`. Dự án dùng luồng OAuth 2.0 với PKCE; trường `TWITCH_CLIENT_SECRET` phụ thuộc cấu hình ứng dụng. Không tự xóa secret của một app Confidential để ép đăng nhập. Nếu Twitch từ chối flow, đối chiếu loại app/cấu hình trong [RUNBOOK](RUNBOOK.md) trước khi thử lại.
5. Khởi động lại FastAPI sau khi đổi `.env`. Không nhập mật khẩu Twitch, access token hoặc refresh token vào form của app.

Một Twitch Application được dùng chung, nhưng **bốn nơi lưu đăng nhập là độc lập**: một tài khoản cho Twitch Assistant V1 và ba slot cho Virtual Audience. Kết nối ở V1 không tự cấp đăng nhập cho Slot 1. Không copy token JSON giữa các nơi này.

App chỉ chuẩn bị callback khi bạn bấm nút kết nối. Sau đó bạn tự mở liên kết Twitch, kiểm tra tài khoản trên trang Twitch chính thức và Authorize quyền chat. Flow chờ tối đa 180 giây; hết hạn hoặc sai state thì bắt đầu flow mới, không sửa URL để bỏ kiểm tra.

OAuth từng tài khoản theo thứ tự. Không bắt đầu đồng thời flow V1 và các slot khi cùng dùng cổng 8765. Bắt đầu slot mới có thể hủy flow slot cũ còn chờ. Dùng cửa sổ riêng tư/đổi tài khoản trên trình duyệt khi cần cấp quyền cho danh tính khác.

<a id="chatbot"></a>
## AI Chatbot

### Chat và lịch sử

1. Chọn **AI Chatbot** ở sidebar.
2. Nhập câu hỏi ở ô chat rồi nhấn Enter. Với gợi ý **Viết & review code**, **Phân tích ý tưởng** hoặc **Giải thích dễ hiểu**, app chỉ soạn bản nháp; bạn có thể sửa rồi bấm **Gửi tin nhắn**.
3. Khi gửi, client gọi endpoint Modal và hiển thị câu trả lời theo stream. Lần đầu sau khi GPU đã nghỉ có thể cần chờ nạp model; không bấm gửi lại liên tục.
4. Các lượt thành công được giữ trong lịch sử phiên để câu hỏi sau có ngữ cảnh. Chuyển sang Studio rồi quay lại không chủ động xóa lịch sử này. Đây không phải kho hội thoại lưu bền qua mọi lần restart hoặc phiên trình duyệt mới.
5. Bấm **＋ Cuộc trò chuyện mới** để xóa lịch sử/bản nháp local và bắt đầu ngữ cảnh mới. Thao tác này không gọi GPU và không dừng một worker Twitch đang chạy.

Nếu một lượt gặp lỗi, app không thêm lượt lỗi đó vào lịch sử thành công. Kiểm tra thông báo rồi tự quyết định gửi lại; không tạo vòng retry bằng cách bấm liên tục.

### Chỉ dẫn và tham số

**Chỉ dẫn hệ thống** đặt vai trò, ngôn ngữ, độ dài hay cách trả lời cho Chatbot. Nó độc lập với persona/FAQ của các tính năng Twitch. Prompt mặc định trả lời theo ngôn ngữ tin nhắn mới nhất, ưu tiên yêu cầu ngôn ngữ cụ thể; ngôn ngữ giao diện không quyết định ngôn ngữ trả lời.

| Điều khiển | Mặc định | Khoảng UI | Cách hiểu |
|---|---:|---:|---|
| Temperature | 0.7 | 0.1–1.5 | Điều chỉnh độ biến thiên khi sinh câu trả lời |
| Top-P | 0.95 | 0.5–1.0 | Điều chỉnh tập lựa chọn token theo xác suất |
| Repeat Penalty | 1.2 | 1.0–1.5 | Giảm xu hướng lặp từ/cụm từ |
| Max Output Tokens | 2048 | 256–4096 | Trần token của một câu trả lời, không phải số ký tự |

Đổi slider không gửi request. Lịch sử + system prompt + câu hỏi + phần trả lời phải nằm trong context 8192 token của server; tăng Max Output Tokens không tự tăng context. Nếu hội thoại quá dài, xóa lịch sử hoặc giảm độ dài đầu ra. Thinking được tắt trong request hiện tại; UI chưa có công tắc bật reasoning riêng.

### GPU và hiệu ứng giao diện

**Kiểm tra / Đánh thức GPU** chủ động gọi endpoint `/health`; nó có thể đánh thức GPU hoặc kéo dài thời gian container còn hoạt động. Kết quả hiển thị là lần kiểm tra gần nhất, không phải theo dõi liên tục và không phải số dư credit. Nếu cần biết container đã về 0 mà không gọi inference/health, xem [RUNBOOK](RUNBOOK.md).

**Sáng/Tối** chuyển giữa Pastel sáng (Light) và Midnight tối (Dark), lưu lựa chọn qua F5. Giao diện hiện tại không còn Hacker hoặc Mưa mã Matrix. Công tắc **Hiệu ứng nền** và các nút Dừng/Phát lại trong phần giới thiệu chỉ điều khiển hiệu ứng local, không gửi câu hỏi tới model. Đổi workspace hoặc Light/Dark giữ nội dung đang nhập và luồng chat.

<a id="twitch-assistant"></a>
## Twitch Assistant — một tài khoản

Chọn **Twitch V1 · 1 tài khoản**. Đây là trợ lý phản hồi khi viewer gọi bằng lệnh (mặc định `!ai`) hoặc `@mention` nếu được bật. Nó không tự tham gia mọi lượt trò chuyện như Virtual Audience.

### Kết nối tài khoản và lưu thiết lập

1. Hoàn tất [thiết lập OAuth chung](#twitch-oauth).
2. Trong **1 / Kết nối tài khoản bot**, bấm **Chuẩn bị đăng nhập Twitch** rồi **Mở Twitch để đăng nhập bằng tài khoản BOT**.
3. Authorize đúng tài khoản, quay lại bấm **Cập nhật trạng thái** và kiểm tra login hiển thị.
4. Trong **2 / Kênh, cá tính và giới hạn**, nhập kênh, lệnh gọi bot, persona, **Thông tin kênh / FAQ**, blocklist và các giới hạn. Chỉ đưa thông tin dự định dùng công khai vào FAQ/persona.
5. Giữ **Dry-run** bật và bấm **Lưu cấu hình Twitch**. Form này chỉ lưu khi bấm nút; Start đọc cấu hình đã lưu, không tự lấy những chỉnh sửa còn chưa Submit.

Các thiết lập mới có hiệu lực ở phiên worker tiếp theo. Dừng worker trước khi đổi cấu hình hoặc đổi tài khoản. **Hủy đăng nhập / Xóa kết nối local** xóa token local khi worker đã dừng; muốn thu hồi quyền phía Twitch thì thực hiện trong phần Connections của tài khoản Twitch.

### Phân biệt hai kiểu thử

| Chế độ | Cần OAuth/mạng Twitch? | Gọi Gemma? | Gửi chat công khai? |
|---|---|---|---|
| **Xem preview offline** | Không | Không | Không |
| **Bắt đầu bot** với Dry-run bật | Có; đọc Twitch thật | Không | Không |
| Worker LIVE | Có | Có thể, khi nhận yêu cầu hợp lệ | Có, nếu đầu ra qua lọc và Twitch xác nhận gửi |

**Preview offline** chỉ tạo mẫu xác định từ câu hỏi thử; nó không chứng minh Gemma hiểu FAQ. Với worker dry-run, dùng một tài khoản viewer khác bot để gửi trên kênh:

```text
!ai lịch stream là lúc nào?
@tenbot giải thích luật chat giúp mình
```

Bot bỏ qua tin nhắn của chính nó. Ở dry-run, không thấy phản hồi công khai là đúng; xem trạng thái/preview để kiểm tra routing.

### Bật LIVE

1. Bấm **Dừng bot**, cập nhật đến khi worker `stopped`.
2. Kiểm tra đúng kênh, persona/FAQ, blocklist và tắt **Shared Chat**. Deployment Modal phải sẵn sàng để nhận request.
3. Bỏ chọn **Dry-run**, bấm **Lưu cấu hình Twitch**.
4. Tick **Tôi cho phép bot gửi câu trả lời công khai...**, rồi bấm **Bắt đầu bot**.
5. Dùng account viewer gửi một câu đơn giản; chờ phản hồi rồi dừng nếu mới đang nghiệm thu. Số `sent` chỉ tăng khi Twitch báo `is_sent=true`; HTTP 200 riêng lẻ không đảm bảo tin đã gửi.

LIVE gửi tự động, không có người duyệt từng câu. Blocklist literal và prompt chỉ giảm rủi ro, không thay thế việc đánh giá nội dung phù hợp với kênh. Worker từ chối LIVE khi phát hiện Shared Chat, kiểm tra lại trước generate/send và bỏ tin từ nguồn kênh khác; không bật Shared Chat giữa phiên.

### Giới hạn mặc định V1

- Cooldown toàn kênh **15 giây**, từng viewer **60 giây**; queue **3** yêu cầu, TTL **90 giây**. Yêu cầu hết hạn không gọi GPU.
- Tối đa **120** yêu cầu được nhận/giờ và **60** lượt sinh/phiên. Lượt sinh lỗi hoặc bị chặn đầu ra vẫn tính; restart worker reset các quota của phiên.
- Mặc định **150 output token**, trần câu trả lời **450 ký tự**, HTTP timeout **110 giây**, không health polling trên đường Twitch.
- Memory theo viewer: tối đa **2 cặp hội thoại thành công**, TTL **30 phút**, tối đa **100 viewer**; restart mất memory. Bot đọc chat chữ, không xem hoặc nghe video stream.

Quota và cooldown không phải giới hạn tiền. Xem [chi phí và dừng hệ thống](#cost-and-shutdown) cùng [RUNBOOK](RUNBOOK.md) khi dùng LIVE.

<a id="virtual-audience"></a>
## Virtual Audience — ba tài khoản

Chọn **Virtual Audience (3 AI)** để mở Twitch Dark Studio. Worker điều phối tối đa ba nhân vật, dùng chung ngữ cảnh phòng chat. Khi có từ hai slot đang bật, engine tránh để cùng một bot nói hai lượt liên tiếp. Tên/màu persona là thiết lập nhân vật; tin LIVE vẫn được gửi bằng tài khoản Twitch thật đã cấp OAuth cho slot tương ứng.

### Các khu vực trong Studio

| Khu vực | Dùng để |
|---|---|
| Header | Xem kênh, trạng thái và bộ đếm; điều khiển **Start / Pause / Resume / Stop** |
| **Live Chat Monitor** — cột 65% | Xem tối đa 15 tin mới nhất trong khung 460px tự cuộn; timestamp, màu nick, reply context và badge Streamer |
| **Quick Cue** | Báo nhanh tình huống cho lượt tiếp theo, tối đa 600 ký tự |
| **Tài khoản (3)** — cột 35% | Kết nối hoặc ngắt OAuth riêng cho Slot 1, 2, 3 |
| **Nhân vật & Kênh** | Đặt kênh, Game/Title, tên/màu/tính cách, bật/tắt từng slot, trọng số nói và blocklist |
| **Nhịp & Chi phí** | Chỉnh Burst/Rest/cap; xem tiến độ tin/thời lượng; chọn Listen hoặc LIVE |

Trọng số phải lớn hơn 0; muốn tắt nhân vật, bỏ chọn **Cho nhân vật tham gia**. Trọng số cao hơn ảnh hưởng lựa chọn lượt, không tự tăng quota. Trong lúc worker chạy, chỉnh cấu hình/OAuth bị khóa; Stop rồi đổi. Fragment cập nhật UI khoảng 2 giây/lần bằng file local, không gọi mạng để polling GPU.

### Thử hoàn toàn offline

1. Để **Bật Live Mode** và **Nghe chat Twitch trong dry-run** đều tắt. Không cần OAuth, không cần kênh thật hoặc khóa Modal.
2. Chỉnh nhân vật/ngữ cảnh nếu muốn, rồi bấm **Start**. Worker tạo hội thoại mô phỏng ở local: **0 request Modal, 0 tin gửi Twitch**.
3. Chờ theo nhịp thật. Mặc định mỗi Burst có **3–6 tin**, cách **20–45 giây/tin**, rồi Rest **4–8 phút**. RESTING không có nghĩa ứng dụng bị treo.
4. Nhập Quick Cue như “Vừa thắng boss, cả đội còn 1 HP” rồi bấm **Gửi**. Cue được đưa vào ngữ cảnh cho lượt tiếp theo, có thể đánh thức Rest; nó không bỏ qua cap hoặc biến thành một tin nhắn gửi thẳng lên Twitch.
5. Dùng **Pause**, **Resume** hoặc **Stop**. Thời lượng phiên vẫn tính trong lúc Pause.

**Lưu cấu hình** luôn ghi bản nháp `dry_run=true`, `live_confirmed=false`. **Start** lưu và dùng toàn bộ thiết lập hiện tại, kể cả chỉnh sửa chưa bấm Lưu. Đây là điểm khác với form cấu hình V1. Mở trang không tự ghi đè file cấu hình cũ.

### OAuth ba slot

1. Dùng [Twitch Application đã chuẩn bị](#twitch-oauth).
2. Trong **Tài khoản (3)**, bấm **Kết nối OAuth** ở Slot 1, rồi tự mở **Mở Twitch · Slot 1** và Authorize đúng tài khoản bot.
3. Quay lại bấm **Cập nhật tài khoản**. Thẻ `@login` cho biết danh tính lưu local; quyền vẫn được xác minh với Twitch khi Start chế độ kết nối.
4. Làm lần lượt Slot 2/3 bằng những tài khoản khác nhau. Muốn ba nhân vật gửi thật, kết nối và bật đủ cả ba; worker cũng hỗ trợ ít slot hơn. Không dùng cùng một tài khoản cho nhiều slot; worker kiểm tra danh tính trùng.
5. **Ngắt kết nối** khi worker đã dừng để xóa token local của riêng slot. Không sửa/copy token JSON bằng tay.

### Chỉ nghe Twitch hoặc gửi LIVE

| Chế độ được chọn trước Start | Kết nối Twitch | Gọi Gemma | Gửi chat |
|---|---|---|---|
| LIVE tắt, Listen tắt | Không; mô phỏng offline | Không | Không |
| LIVE tắt, **Nghe chat Twitch trong dry-run** bật | Có; chat và Game/Title thật | Không | Không |
| **Bật Live Mode** bật | Có | Có thể, khi tới lượt LIVE | Có thể, sau lọc và xác nhận của Twitch |

Listen/LIVE cần username kênh hợp lệ và ít nhất một slot đang bật/đã OAuth. Trong lúc kết nối, Game/Title được tự điền trong bộ nhớ UI từ snapshot local; cập nhật đó không tự ghi file JSON. Worker cập nhật metadata stream định kỳ; bot không tự xem hình ảnh hoặc nghe âm thanh.

Muốn LIVE, kiểm tra đúng các tài khoản, kênh, cap/nhịp, blocklist, tắt Shared Chat rồi tick checkbox vàng **Bật Live Mode (Gửi tin thật lên Twitch)** và bấm **Start**. Việc chỉ tick checkbox chưa gọi mạng; Start mới bắt đầu worker.

Xác nhận LIVE chỉ dành cho lần Start kế tiếp, bị bỏ chọn sau cả thành công lẫn thất bại, và khi Lưu, Stop hoặc đổi workspace. Cấu hình từng chạy LIVE không tự bật lại checkbox. Một phiên đang LIVE không tự trở thành dry-run chỉ vì bạn đổi trang; muốn kết thúc phải **Stop**.

### Nhịp, memory và cap

Mặc định cap **60 tin/phiên** hoặc **90 phút**; chạm ngưỡng thì worker dừng. Các attempt/lỗi/đầu ra bị chặn cũng có giới hạn bảo vệ, nên phiên có thể dừng trước khi bộ đếm tin thành công đạt 60. UI cho phép điều chỉnh nhịp và cap trong biên được validate; cap tin không thay spending limit Modal.

Room buffer giữ tối đa **15 tin**, hết hạn sau **10 phút**. Mặc định LLM có **90 output token**, câu trả lời tối đa **350 ký tự**, được gộp một dòng, bỏ phần thinking, kiểm blocklist và các mẫu lệnh/mention bị chặn. Không có bộ lọc nào bảo đảm mọi ngữ cảnh đều phù hợp; xem lại persona và nội dung dự định dùng công khai.

Rest tạo khoảng nghỉ không gọi model. Tin mới phù hợp/Quick Cue có thể làm phiên thức sớm; request từ Chatbot hoặc worker khác cũng có thể giữ cùng GPU hoạt động. Không suy ra GPU đã tắt chỉ từ nhãn RESTING.

<a id="worker-cli"></a>
## Worker và CLI

Cả hai loại bot dùng worker local riêng ngoài FastAPI. Các bộ điều khiển V1 và Virtual Audience độc lập; dừng một worker không dừng worker còn lại. Tránh vô tình chạy cả hai khi chưa chủ động chọn cách phối hợp.

### Virtual Audience

Mô phỏng foreground bằng sample dry-run, không cần OAuth/Twitch/Modal:

```powershell
.\.venv-fastapi\Scripts\python.exe -m twitch_audience run --config config/twitch_audience.example.json
```

Giữ terminal mở; Ctrl+C yêu cầu dừng. Trong terminal khác, các lệnh sau chỉ làm việc với runtime local:

```powershell
.\.venv-fastapi\Scripts\python.exe -m twitch_audience status
.\.venv-fastapi\Scripts\python.exe -m twitch_audience pause
.\.venv-fastapi\Scripts\python.exe -m twitch_audience cue "Vừa thắng màn đấu, cả nhóm ăn mừng nhẹ nhé"
.\.venv-fastapi\Scripts\python.exe -m twitch_audience resume
.\.venv-fastapi\Scripts\python.exe -m twitch_audience stop
```

`status` không health-check Twitch/Modal. Quick Cue cần worker đang chạy và tối đa 600 ký tự. Singleton OS lock ngăn worker Audience thứ hai; file lock còn tồn tại không chứng minh process còn sống. Không xóa lock để vượt guard.

Hai lệnh dưới đây **có kết nối thật**, chỉ tự chạy sau khi đã OAuth và kiểm tra cấu hình:

```powershell
# Đọc Twitch thật; file phải vẫn dry_run=true nếu muốn chỉ nghe.
.\.venv-fastapi\Scripts\python.exe -m twitch_audience run --config config/twitch_audience.json --listen
```

```powershell
# Cho phép LIVE đã được lưu/xác nhận; có thể gọi GPU và gửi chat.
.\.venv-fastapi\Scripts\python.exe -m twitch_audience run --config config/twitch_audience.json --live
```

LIVE CLI cần đồng thời `dry_run=false`, `live_confirmed=true` trong file và cờ `--live` của lần chạy. Cờ này không tự sửa cấu hình hoặc bỏ qua OAuth/Shared Chat. Với người dùng giao diện, dùng checkbox LIVE và Start thay vì chỉnh JSON bằng tay.

Nếu dùng tùy chọn nâng cao `--root`, đặt nó trước subcommand và dùng cùng root cho cả run/status/stop; mặc định không cần tùy chọn này.

### Twitch Assistant V1

```powershell
.\.venv-fastapi\Scripts\python.exe -m twitch_bot status
.\.venv-fastapi\Scripts\python.exe -m twitch_bot stop
```

`python -m twitch_bot run` chạy foreground theo cấu hình đã lưu: dry-run vẫn kết nối Twitch, và cấu hình LIVE đã xác nhận có thể gọi GPU/gửi chat. Đây không phải lệnh preview offline; chỉ tự chạy khi đã kiểm tra chế độ.

<a id="cost-and-shutdown"></a>
## Chi phí và dừng hệ thống

| Thao tác | Có tạo request GPU mới? |
|---|---|
| Mở UI, chuyển workspace, đổi slider, Light/Dark hoặc hiệu ứng nền, xóa lịch sử | Không |
| Preview V1 hoặc mô phỏng Audience offline | Không |
| OAuth hoặc worker chỉ nghe Twitch/dry-run | Không gọi Modal |
| Gửi Chatbot hoặc bấm **Kiểm tra / Đánh thức GPU** | Có thể đánh thức/giữ GPU hoạt động |
| Worker LIVE nhận yêu cầu/đến lượt hợp lệ | Có thể gọi GPU và gửi chat |
| CLI status/stop/pause/resume/cue | Chỉ tín hiệu/file local; Cue có thể làm worker LIVE sinh lượt tiếp theo |

Mở UI không tạo phí inference mới, nhưng không dừng một GPU/worker đang chạy. Loading model, xử lý và thời gian giữ ấm đều có thể tính vào usage. Volume lưu trữ và các hạng mục khác tách khỏi compute; xem giá/credit/limit hiện tại trong Modal thay vì suy ra từ số tin nhắn.

**Trước khi nghỉ hoặc tắt máy:**

1. Bấm **Stop** trong Studio và **Dừng bot** trong V1 nếu chúng đang chạy. Hoặc gửi cả hai lệnh stop ở [mục CLI](#worker-cli).
2. Kiểm tra đúng từng worker đến `stopped`. STOPPING có thể cần chờ request đang chạy; Stop không thu hồi tin đã gửi hoặc chi phí đã dùng. Pause không thay thế Stop.
3. Dừng FastAPI bằng Ctrl+C ở terminal của nó nếu không dùng nữa. Chỉ đóng tab không dừng worker riêng.
4. Để deployment về 0 khi không còn request; không bấm `/health` liên tục để kiểm tra idle. Dùng quy trình control-plane/Usage trong [RUNBOOK](RUNBOOK.md).

Cửa sổ scale-down hiện tại là 120 giây, không phải cam kết đúng 120 giây sau một lần bấm Stop là hóa đơn ngừng tăng: request đã bắt đầu hoặc client khác có thể còn hoạt động. **Stop app trên Modal** khác **scale-to-zero**; Stop app có thể làm endpoint trả 404 và cần deploy lại. Không xóa Volume để dừng compute.

<a id="data-and-privacy"></a>
## File dữ liệu và quyền riêng tư

| File/thư mục | Nội dung |
|---|---|
| `.env` | URL, khóa endpoint và cấu hình Twitch Application local |
| `.secrets/twitch_tokens.json` | OAuth token riêng của V1 |
| `.secrets/twitch_slot_1.json` đến `twitch_slot_3.json` | Ba bộ token riêng của Audience |
| `config/twitch_bot.json` | Cấu hình V1 được UI lưu; sample ở `config/twitch_bot.example.json` |
| `config/twitch_audience.json` | Cấu hình Audience được UI lưu; sample ở `config/twitch_audience.example.json` |
| `artifacts/twitch/` | Status và tối đa 500 metadata event của V1 |
| `artifacts/audience/` | Status, tối đa 500 metadata event, `feed.json`, `cue.jsonl`, marker và worker lock |
| `.logs/twitch/`, `.logs/audience/` | Log/lock runtime; không xóa khi worker đang giữ lock |
| `artifacts/checks/`, `artifacts/logs/`, `artifacts/screenshots/` | Bằng chứng và log/ảnh kiểm thử |

Token JSON là lưu trữ bí mật local, không phải kho mã hóa. Giữ thư mục cá nhân và quyền truy cập máy phù hợp; không chia sẻ cả `.secrets/`, `.env` hoặc thư mục runtime khi báo lỗi.

Audience `events.jsonl` chỉ giữ metadata, không chứa toàn bộ chat/prompt/token. `feed.json` là snapshot chat công khai tối đa 15 tin, reader lọc TTL 10 phút và dọn feed khi dừng sạch; sau crash dữ liệu cũ vẫn có thể còn trên đĩa dù reader bỏ qua. Inbox `cue.jsonl` tối đa 32 cue, TTL 10 phút; đừng nhập mật khẩu/API key vào Cue. Đây không phải kho lịch sử lâu dài.

<a id="troubleshooting"></a>
## Xử lý lỗi

| Hiện tượng | Việc cần kiểm tra |
|---|---|
| Chatbot báo thiếu URL/key | Điền `.env` theo cấu hình chuẩn và restart app; không dán key vào chat để hỏi lỗi |
| HTTP 401 | Khóa local và Modal Secret có trùng không? Theo [quy trình thay khóa](RUNBOOK.md#key-rotation), không in giá trị thật |
| Chat và Check GPU cùng HTTP 404 | URL sai hoặc deployment Modal đã Stop; nút GPU chỉ đánh thức deployment còn hoạt động. Xem [RUNBOOK](RUNBOOK.md) để khôi phục có chủ ý |
| 503/loading hoặc cold start | Chờ server nạp model; không liên tục gửi lại/health-poll hoặc tự tăng GPU |
| Hội thoại vượt context | Xóa lịch sử Chatbot hoặc giảm Max Output Tokens; không tự đổi context/GPU |
| Thiếu Twitch Client ID | Hoàn tất `.env` cho Twitch rồi restart UI; mô phỏng Audience/preview V1 không cần đăng nhập |
| Callback 8765 đang dùng | Hoàn tất/hủy flow cũ; nếu đổi port, sửa giống nhau ở Console và `.env`; không kill tiến trình lạ |
| OAuth expired/state mismatch | Bắt đầu flow mới; không tái dùng hoặc sửa URL callback để bỏ kiểm tra |
| OAuth hiện sai tài khoản | Stop worker, ngắt kết nối local rồi Authorize lại đúng account bot |
| V1 connected nhưng không chat | Có đang dry-run/cooldown/quota? Gửi đúng `!ai` hoặc mention từ account khác bot, kiểm tra kênh và cập nhật trạng thái |
| Audience không có tin mới | Kiểm tra PAUSED/RESTING, cap, slot đang bật và thời gian chờ nhịp thật; đừng Start trùng |
| `blocked_output` | Tin bị hủy theo bộ lọc; xem lại nội dung/persona/blocklist, không bỏ mọi bảo vệ để chữa lỗi |
| `send_dropped`/`is_sent=false` | Twitch có thể hạn chế tin; HTTP 200 không đồng nghĩa gửi thành công. Không retry mù khi trạng thái timeout chưa rõ |
| Shared Chat hoặc quyền bị thu hồi | Stop, kiểm tra đúng kênh/quyền và OAuth lại nếu cần; không bỏ guard trong code |
| STOPPING lâu | Đợi request đang chạy kết thúc; không xóa lock hoặc mở instance khác để vượt singleton |
| File lock còn nhưng status stopped | Không kết luận process còn sống từ tên file/PID; xem trạng thái OS lock qua service/CLI |
| PermissionError/config lỗi | Kiểm tra quyền ghi/antivirus, giữ bản sao an toàn trước khi sửa; không xóa secret hoặc lock của process đang chạy |

UI hiển thị lỗi đã lọc. Khi báo lỗi, gửi mã lỗi, thao tác và chế độ đang dùng; không gửi token, API key hay toàn bộ `.env`/runtime. Những thao tác deploy, đổi GPU, thay cửa sổ scale-down và Billing nằm trong [RUNBOOK](RUNBOOK.md), không phải bước sửa tự động ở đây.

<a id="verification"></a>
## Kiểm tra offline và nghiệm thu thật

Gate hiện hành kiểm tra toàn bộ unit suite và hồi quy UI với HTTP/WebSocket/LLM giả lập; browser chỉ dùng server loopback:

```powershell
.\.venv-fastapi\Scripts\python.exe tests/run_backend_regression.py
```

Có thể kiểm tra riêng tính năng khi cần:

```powershell
.\.venv-fastapi\Scripts\python.exe tests/verify_migration_phase5.py
.\.venv-fastapi\Scripts\python.exe tests/verify_twitch.py
.\.venv-fastapi\Scripts\python.exe tests/run_backend_regression.py
```

Không dùng `tests/verify_audience_phase4.py` làm aggregate hiện hành: runner lịch sử có assertion UI Studio chưa tồn tại. Unit test config/auth/engine/worker vẫn được Gate 5 bao gồm. Các script gốc `verify_phase3.py`, `verify_phase4.py`, `verify_phase4_idle.py` là kiểm tra LIVE, có thể gọi GPU và dùng credit; không lập lịch chúng như monitor miễn phí.

Mock/ảnh UI PASS không chứng minh OAuth, EventSub, gửi chat hoặc Billing thật đã pass. Khi chủ động nghiệm thu thật: OAuth → Listen/dry-run nhận chat thật → opt-in LIVE thử một câu/lượt → Stop → đối chiếu Usage và scale-to-zero. Chỉ thực hiện sau khi đã sẵn sàng cho kết nối/cost thật.

Thiết kế và bằng chứng chi tiết nằm trong [CHATBOT_SPEC](archive/CHATBOT_SPEC.md), [TWITCH_ASSISTANT_SPEC](archive/TWITCH_ASSISTANT_SPEC.md), [VIRTUAL_AUDIENCE_SPEC](archive/VIRTUAL_AUDIENCE_SPEC.md), [báo cáo Studio](archive/VIRTUAL_AUDIENCE_PHASE_5.md) và [chỉ mục tài liệu](README.md). Hướng dẫn này dùng cho vận hành tính năng hiện tại; các báo cáo Phase giữ bối cảnh và kết quả tại thời điểm kiểm tra.
