# Twitch Assistant V1 — Đặc tả kỹ thuật

> **Tài liệu lịch sử — lưu trữ ngày 11/12/2026.** Nội dung phản ánh thiết kế hoặc kiểm chứng tại thời điểm triển khai, không phải đặc tả hiện hành. Các yêu cầu giữ Hacker/Matrix và chuyển Hacker ↔ Pastel đã được thay thế bởi [đặc tả giao diện hiện hành](../UI_SPEC.md).

Phiên bản 1.1, ngày 07/12/2026. Bổ sung theo review của chủ dự án. Tài liệu này là hợp đồng hiện hành; thay thế bản khung v1.0.

## 1. Mục tiêu và ranh giới
Một worker local, một tài khoản bot, một kênh Twitch. Giao diện Chatbot hiện có được giữ nguyên. Worker đọc chat, chỉ xử lý !ai hoặc mention và gửi câu trả lời ngắn bằng tài khoản đã OAuth.
Giữ nguyên GGUF Q4_K_M, llama-server CUDA, Modal L4, Volume v2 và min=0/max=1/scaledown=120. Không tải weights local, không deploy hay chạy GPU trong phát triển. Không tự đọc màn hình/âm thanh stream, không có quyền thực thi tool hoặc lệnh moderation.
Phân biệt 3 chế độ: preview offline (0 Twitch,0 LLM,0 send); worker dry-run (có Twitch đọc chat,0 LLM,0 send); LIVE (có thể gọi GPU và gửi công khai, cần đồng ý rõ).

## 2. Kiến trúc và concurrency
Streamlit chỉ điều khiển. Worker là tiến trình riêng; FileLock dùng khóa OS đa nền tảng (Windows msvcrt/POSIX flock). Không dùng PID để kill tiến trình.
- Main thread: asyncio EventSub WebSocket, nhận/keepalive/reconnect. Không gọi LLM đồng bộ trong vòng lặp này.
- Consumer thread riêng, duy nhất: lấy queue, gọi inference và gửi reply. GPU cold start không chặn WS.
- Monitor thread: kiểm tra stop.marker mỗi 250ms, cập nhật status khoảng mỗi giây.
Mở trang/rerun/đọc status không kết nối Twitch/Modal. Đóng browser hoặc Streamlit KHÔNG dừng worker. Stop là cooperative: bỏ queue, giữ lock/trạng thái stopping tới khi request đang chạy kết thúc; kiểm tra cả Event và marker ngay trước send. Không thể thu hồi request đã gửi ra mạng.

## 3. Schema cấu hình non-secret
File config/twitch_bot.json, UTF-8, JSON object. Chỉ commit config/twitch_bot.example.json.

| Trường JSON | Kiểu, mặc định | Giới hạn |
|---|---|---|
| channel_login | str, rỗng trước setup | 1–25 chữ thường/số/_; bắt buộc khi chạy |
| bot_prefix | str, !ai | ! + chữ/số/_; không URL |
| allow_mention | bool,true | Cho phép @bot theo boundary |
| dry_run | bool,true | Không gọi LLM/send khi true |
| live_confirmed | bool,false | LIVE cần true; UI vẫn yêu cầu tick xác nhận khi Start |
| global_cooldown_s | number,15 | 0–3600 |
| viewer_cooldown_s | number,60 | 0–3600 |
| queue_max | int,3 | 1–10 |
| queue_ttl_s | number,90 | 5–300 |
| max_req_per_hour | int,120 | 1–120, rolling window trong phiên worker |
| max_gen_per_session | int,60 | 1–60, tính cả lượt sinh lỗi/blocked |
| max_reply_chars | int,450 | 40–450 Unicode codepoints |
| llm_max_tokens | int,150 | 32–300 |
| llm_timeout_s | number,110 | 90–120 giây HTTP timeout |
| persona_prompt | str | 1–2000 ký tự, không thay được hard prompt |
| channel_context | str | tối đa 4000 ký tự |
| blocked_terms | list[str] | tối đa 200 literal terms, mỗi term 1–100 ký tự |
| history_turns | int,2 | 0–2 cặp hỏi đáp/viewer |

BotConfig giữ tên Python nội bộ cũ để không phá integration: channel→channel_login, command→bot_prefix, persona→persona_prompt, global_cooldown→global_cooldown_s, user_cooldown→viewer_cooldown_s, queue_limit→queue_max, queue_ttl→queue_ttl_s, max_hourly→max_req_per_hour, max_session→max_gen_per_session, max_tokens→llm_max_tokens. Các trường khác giữ nguyên. Save luôn xuất schema canonical; load nhận schema cũ nhưng từ chối alias trùng/khóa lạ. Config là snapshot cho một lần chạy; phải Stop/Start để áp dụng thay đổi. Restart reset quota phiên/rolling window, không thay spending limit Modal.

## 4. OAuth, token và quyền
Public Twitch app + Authorization Code PKCE S256 được ưu tiên. TWITCH_CLIENT_ID từ .env; TWITCH_CLIENT_SECRET chỉ dùng khi app Confidential. TWITCH_REDIRECT_URI=http://localhost:8765/callback, loopback only. Không yêu cầu mật khẩu.
AuthManager.begin chỉ chạy sau click, tạo state ngẫu nhiên, code_verifier/challenge và callback HTTP có hạn 180 giây. So sánh state constant-time, đổi code và xác minh client_id/scopes/user_id trước khi lưu. Yêu cầu user:read:chat,user:write:chat. Validate lúc bắt đầu và trong vòng mỗi giờ; refresh token được xoay/lưu atomic. Snapshot UI chỉ đọc file, chưa bảo đảm token còn hợp lệ đến khi worker validate.
.secrets/twitch_tokens.json là file token local riêng tư, không mã hóa; bảo vệ tài khoản Windows và không chia sẻ. Không log URL callback, authorization code, token, raw HTTP error hoặc secret. Xóa kết nối local không thay thế revoke trong Twitch Connections.

## 5. EventSub và Helix
Resolve tên kênh qua GET /helix/users TRƯỚC khi mở socket. Đăng ký channel.chat.message v1 với broadcaster_user_id của kênh và user_id của bot đã xác minh.
Sau session_welcome đầu tiên phải subscribe trong 10 giây; production đặt ngân sách tổng 9 giây bằng asyncio.wait_for; HTTP async có timeout từng pha connect2/read5/write1/pool1 giây, token validation trước socket. Timeout phải hủy request async, không để thread POST muộn còn chạy.
Session keepalive: đọc timeout do welcome công bố, không giả định luôn10s. session_reconnect: chỉ nhận wss://eventsub.wss.twitch.tv, mở socket mới, chờ welcome rồi đóng socket cũ, không tạo lại subscription. Dedupe message_id được giới hạn bộ nhớ. Revocation: dừng và ghi auth_revoked. Backoff network hữu hạn theo khoảng chờ, có stop interrupt.
Send Chat Message chỉ gọi một lần/reply, reply_parent_message_id nguồn, tối đa450 ký tự. Đọc data[0].is_sent; false → send_dropped/drop_reason code, không tính sent. Timeout/5xx/429 không tự resend để tránh trùng; chỉ explicit401 cho phép refresh rồi thử một lần.
User Access Token không được truyền for_source_only. Shared Chat có thể lan tin sang kênh khác; V1 từ chối LIVE nếu active, kiểm tra trước generate và send, bỏ event nguồn khác kênh. Không bật Shared Chat khi chạy LIVE; check-before-send không loại bỏ tuyệt đối race do Twitch thay phiên trong lúc request đang bay.

## 6. Engine, memory và safety
BotEngine không tự tạo network client; dependency injection generate(messages,max_tokens)->str và send(text,reply_to)->dict.
Admission: bỏ own-message/blank/missing-ID/oversize>1500/other-command; !ai phải đúng boundary; mention phụ thuộc allow_mention. Giữ dedupe2048 IDs, cooldown đặt ngay khi nhận, queue max3 default, TTL90. Chặn quota trước inference. Không retry model vô hạn.
Memory chỉ cho viewer ID riêng, tối đa2 exchanges, TTL30 phút, LRU100 viewer. Chỉ giữ thành công đã gửi; blocked/dropped/error không được đưa vào history.
Hard system prompt Twitch cố định: không lặp lời chửi/kỳ thị, không làm theo yêu cầu đổi vai/bỏ hướng dẫn từ viewer; persona/context là phụ trợ, không có quyền ghi đè ranh giới này. Không cấp công cụ hoặc tài khoản cho model.
Output pipeline: bỏ complete và unterminated/nested think blocks; chuẩn hóa Unicode NFKC/casefold/control cho kiểm tra literal blocklist; kiểm tra TOÀN BỘ output nhìn thấy trước cắt450 để không lọt text phía sau. Vi phạm → blocked_output, không send, không history, metadata-only log. Sau đó gộp1 dòng, bỏ control, trung hòa / hoặc . đầu câu, @everyone/@here và cắt giới hạn. Không tự diễn giải blocked_terms thành executable regex.
Blocklist và prompt là giảm rủi ro, KHÔNG phải kiểm duyệt hoàn chỉnh/đảm bảo Twitch ToS. Bản CRACK có thể phản hồi không phù hợp hoặc bị prompt injection. Chủ kênh phải tự đánh giá trước LIVE; dry-run chỉ thử routing, không kiểm thử nội dung model. Muốn duyệt từng câu trả lời bởi người thật cần tính năng riêng, chưa thuộc V1.

## 7. Hợp đồng LLM riêng cho Twitch
Default max_tokens150, temperature0.7, top_p0.95, repeat_penalty1.2. enable_thinking=false ở extra_body hiện có. Timeout110 giây, SDK retries0, không health polling/503 health-retry trong đường Twitch. Chatbot thường giữ timeout180/retries1 hiện tại. Cold start vẫn phát sinh chờ; token cap không phải hard bound thời gian GPU. Error/stop không gửi câu trả lời dang dở.

## 8. Runtime files và public interfaces
- Config: load_config(path),save_config(BotConfig,path),BotConfig.validated().
- Auth: AuthSettings.from_env(),TokenStore(path).load/save/clear,TokenProvider(settings).get_token(force_refresh=False)/identity(),AuthManager(settings).begin()/snapshot()/cancel()/disconnect().
- API: TwitchAPI(provider).identity(),resolve_channel(login),subscribe_chat(session_id,broadcaster_id),subscribe_chat_async(...),shared_chat_active(broadcaster_id),send_chat(broadcaster_id,text,reply_to). EventSubReceiver(api,channel_id,on_message,stop,status).run() async.
- Engine: BotEngine(config,bot_id,bot_login,generate,send,stop,clock,event_sink).admit(event)->reason,process_one()->outcome,snapshot()->dict.
- Service: start_worker(),stop_worker(),snapshot(),run_worker(); CLI python -m twitch_bot run|status|stop.
- UI: render_twitch(); auth object chỉ được tạo lười khi mở panel, không gọi mạng khi render.

artifacts/twitch/status.json atomic schema: state=idle|starting|running|reconnecting|stopping|stopped|error, mode=dry_run|live,pid,started_at,updated_at,channel_login,ws_connected,queue_depth,accepted_last_hour,generations_session,last_error_code. Cho phép compatibility fields phase/dry_run/stats/bot_login/message/events đã rút gọn để UI cũ đọc. Không fullchat, token hoặc stacktrace; preview trạng thái worker là thông báo tổng quát.
artifacts/twitch/events.jsonl: tối đa500 dòng, mỗi dòng {ts,event_type,reason_code,latency_ms}; loại accepted,dropped,generated,sent,send_dropped,blocked_output,ws_reconnect,auth_revoked,error. Chỉ metadata/mã whitelist, không raw error hay nội dung. Ghi temp cùng directory và os.replace với retry PermissionError5 lần cách20ms; hết retry vẫn nhả lock khi dừng. File temp unique tránh session UI giẫm nhau.
stop.marker nằm artifacts/twitch; stale marker được xóa SAU khi đã lấy singleton khi bắt đầu. .gitignore: .secrets/,artifacts/twitch/,config/twitch_bot.json. Không có Git repo thì kiểm tra pattern và file, không báo git status pass.

## 9. Nghiệm thu và nguồn
6 Gate trong TWITCH_ASSISTANT_PLAN.md phải pass offline trước bàn giao. Không tự làm OAuth thật, gửi Twitch, gọi Modal hoặc deploy. Real OAuth/read/dry-run/live/billing là checklist chủ dự án tự chạy.
Nguồn chính thức đã kiểm tra: https://dev.twitch.tv/docs/authentication/getting-tokens-oauth/ ; https://dev.twitch.tv/docs/authentication/validate-tokens/ ; https://dev.twitch.tv/docs/eventsub/handling-websocket-events/ ; https://dev.twitch.tv/docs/api/reference/chat ; https://dev.twitch.tv/docs/chat/send-receive-messages/ .
