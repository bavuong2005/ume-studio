# MIGRATION AUDIT — Phase 0

> **Tài liệu lịch sử — lưu trữ ngày 11/12/2026.** Nội dung phản ánh thiết kế hoặc kiểm chứng tại thời điểm triển khai, không phải đặc tả hiện hành. Các yêu cầu giữ Hacker/Matrix và chuyển Hacker ↔ Pastel đã được thay thế bởi [đặc tả giao diện hiện hành](../UI_SPEC.md).

Ngày khảo sát: 2026-12-08. Phạm vi: chỉ đọc code và tài liệu; chỉ tạo báo cáo này. Chưa triển khai Phase 1.

Nguồn yêu cầu thực tế: `docs/MIGRATION_SPEC.md`, `docs/MIGRATION_PLAN.md` (không nằm ở root). Đã đọc đầy đủ cả hai trước khi khảo sát. Báo cáo dựa trên static inspection, không chạy app, worker, OAuth, GPU hay kiểm thử tích hợp.

## 1. Cấu trúc hiện tại và lõi tái sử dụng

```text
root/
  local_app/
    app.py                 # entry Streamlit
    ui.py                  # theme, hero iframe, workspace transition
    audience_ui.py          # Virtual Audience Studio
    twitch_ui.py            # Twitch V1
    client.py               # ModalLLMClient, ChatbotError; không import Streamlit
    assets/
      hero.html, theme.css, theme.js, matrix.svg
      vendor/gsap.min.js, NOTICE.txt
  twitch_audience/
    config.py, auth.py, api.py, orchestrator.py, service.py, __main__.py
  twitch_bot/
    config.py, auth.py, api.py, engine.py, service.py, __main__.py
  modal_infra/download_model.py, serve_llm.py
  config/twitch_audience.json, twitch_bot.json (+ *.example.json)
  docs/                    # migration specs, guides và báo cáo trước đó
  tests/                   # unit/transport/service/auth/UI/browser verification
  artifacts/               # runtime và kết quả kiểm chứng trước đó
  .logs/, .secrets/, .streamlit/, .agents/, .tools/, .venv/
  .env, .env.example, .gitignore, pyproject.toml, uv.lock
  check_status.py, verify_phase3.py, verify_phase4.py, verify_phase4_idle.py
  prompt-temp.txt, __pycache__/
```

Cây tóm lược các nhóm hiện có, không bung dependencies/cache/runtime hoặc nội dung secrets. Chưa có `server.py` hay `web/` trong danh sách source. `pyproject.toml` có Streamlit, Modal, OpenAI, dotenv, httpx, websockets, filelock; chưa khai báo FastAPI/uvicorn. Dev có Playwright. Không tìm thấy AGENTS.md ở root, parent trực tiếp hoặc trong .agents qua các lượt liệt kê.

| Module | Logic giữ nguyên / dữ liệu |
|---|---|
| `local_app/client.py` | `ModalLLMClient.check_server_health`, `stream_chat_completion` (alias `check_health`, `stream_chat`); OpenAI-compatible stream, retry 503, thinking=false, timeout 180s; health tối đa 150s |
| `modal_infra/` | tải GGUF, triển khai llama-server Modal; không thay đổi hạ tầng ở migration UI |
| `twitch_audience/config.py` | `AudienceConfig`, `BotSlotConfig`, `load_config`, `save_config`, validation và atomic write |
| `twitch_audience/service.py` | `snapshot`, `read_feed`, `start_worker`, `pause_worker`, `resume_worker`, `stop_worker`, `submit_cue`; subprocess độc lập, khóa/marker |
| `twitch_audience/orchestrator.py` | `RoomBuffer`, `Orchestrator`, chọn slot, prompt, dry-run, lọc reply tối đa 350 ký tự |
| `twitch_audience/auth.py`, `api.py` | `AudienceAuth`, PKCE theo slot, Helix/MultiSlotHelix/EventSub; tái dùng auth Twitch |
| `twitch_bot/config.py`, `engine.py` | `BotConfig`, load/save; `BotEngine`, `format_reply`, blocklist, cooldown, queue và giới hạn |
| `twitch_bot/service.py` | `snapshot`, `start_worker`, `stop_worker`, subprocess chạy CLI riêng |
| `twitch_bot/auth.py`, `api.py` | `AuthSettings`, `AuthManager`, `TokenStore`, `TokenProvider`, TwitchAPI/EventSubReceiver |

Đường dẫn runtime được xác định từ source: Audience dùng `artifacts/audience/{status.json,events.jsonl,feed.json,cue.jsonl,worker.lock,launch.lock,cue.lock,stop.marker,pause.marker}` và `.logs/audience/worker.log`. Twitch dùng `artifacts/twitch/{status.json,events.jsonl,stop.marker}`, `.logs/twitch/{worker.lock,launch.lock,worker.log}`. OAuth: `.secrets/twitch_tokens.json` cho V1; `.secrets/twitch_slot_1.json` đến `twitch_slot_3.json` cho Audience. Đây là đường dẫn theo mã, không khẳng định mọi file đã tồn tại. Không đọc nội dung `.env` hoặc `.secrets/`.

## 2. Kiểm kê Sidebar và AI Chatbot

| Widget / chức năng | Hàm hoặc nguồn xử lý |
|---|---|
| Sidebar mở/thu gọn; brand và thông tin model | Streamlit shell, `app.py:set_page_config` |
| Radio 3 workspace | `app.py`, `reset_audience_consent`; chuyển workspace xóa consent Audience |
| Theme hacker/pastel-os, lưu `ui_theme` | `ui.render_theme_toggle`, `assets/theme.js`; hiện là bridge iframe cập nhật parent |
| Toggle Mưa mã Matrix (mặc định true) | `ui.set_matrix_visibility`, `render_hero`; Matrix hiện dùng asset SVG/CSS |
| Cuộc trò chuyện mới; số lượt local | `app.py`: xóa `messages`, `draft_prompt`; đếm assistant |
| Expander tham số: Temperature 0.1–1.5 / mặc định 0.7 / bước .05; Top-P .5–1 / .95 / .01 | `app.py` → `ModalLLMClient.stream_chat_completion` |
| Repeat Penalty 1–1.5 / 1.2 / .05; Max Output Tokens 256–4096 / 2048 / 128 | Cùng request chat, độc lập Twitch |
| Expander System Prompt, textarea | `app.py`: thêm system message nếu không rỗng |
| Kiểm tra / Đánh thức GPU; spinner, kết quả lần gần nhất | `get_client().check_server_health`; lưu `health_result`; không polling |
| Hero Phát lại, Dừng/Tiếp tục | `ui.render_hero`, JS trong `hero.html`: timeline và userPaused |
| Hero pills Code / Phân tích / Sáng tạo | JS `hero.html`: chỉ đổi preview, không gửi request hoặc thay inference preset |
| 3 gợi ý: Viết & review code / Phân tích ý tưởng / Giải thích dễ hiểu | `app.py`: gán `draft_prompt`, không tự gửi |
| Textarea soạn từ gợi ý + Gửi tin nhắn; chat input Enter | `app.py`: chung luồng prompt → client |
| Lịch sử markdown/code và stream token | `st.chat_message`, `st.markdown`, `st.write_stream`; chỉ lưu cặp user/assistant khi thành công; lỗi không lưu, finally đóng generator |

Hiện chỉ có lịch sử trong session RAM, không thấy kho nhiều chat session hoặc nút Stop stream riêng. API sessions/reset và Stop stream là yêu cầu mới theo spec, không được báo là tính năng sẵn có.

## 3. Virtual Audience (3 AI)

Tất cả UI dưới `local_app/audience_ui.py:render_audience`.

| Widget / trạng thái | Hàm xử lý / điều kiện |
|---|---|
| Header, trạng thái worker/mode/kênh và bộ đếm | `_header_html`, `service.snapshot`; thông báo config lỗi, worker lỗi |
| Start | `_draft(live=...)`, `save_config`, `start_worker(listen=...,allow_live=...)`; dùng cả draft chưa Save; disabled khi running/config lỗi |
| Pause / Resume | `pause_worker` / `resume_worker`; disabled khi chưa chạy hoặc starting/stopping |
| Stop | `stop_worker`; cooperative, chờ request hiện tại, reset consent |
| LIVE CHAT MONITOR, 15 tin local, autoscroll | `_monitor`, `read_feed`, `render_chat_html`; fragment hiện cập nhật 2s khi running |
| Quick Cue: Tình huống vừa xảy ra (600 ký tự), Gửi, clear-on-submit | `submit_cue`; chỉ khi running, từ chối chuỗi rỗng |
| Control Deck tabs Tài khoản (3), Nhân vật & Kênh, Nhịp & Chi phí | `st.tabs`; cần lưu tab đích trong AppState |
| 3 thẻ slot: login/status local, Kết nối OAuth hoặc Ngắt kết nối, link Mở Twitch | `_accounts`, `local_auth_snapshot`, `auth_manager`, `AudienceAuth.start_oauth_flow` / `disconnect_slot`; khóa khi running |
| Cập nhật tài khoản | rerun đọc local; không phải remote refresh token |
| Target Channel Username ≤25, Game ≤200, Title ≤500 | `_personas`, `_draft`; Live/Listen hiển thị game/title worker lấy từ Twitch |
| Mỗi nhân vật: checkbox tham gia, tên ≤60, color picker, tính cách ≤2000, trọng số 0–100 bước .1 | `_personas` → `BotSlotConfig`; validation yêu cầu weight >0, tắt bằng enabled=false |
| Blocklist textarea ≤20000 | `_draft`: tách dòng, validation tối đa 200 mục, mỗi mục ≤100 |
| Burst range slider 1–20; khoảng cách range 15–3600 giây; Rest range 2–120 phút | `_cost`, `_draft`; cả ba là cặp min/max, không phải slider một giá trị |
| Tối đa tin/phiên 1–200; phút/phiên 1–1440 | `_cost`; mặc định model config 60 tin / 90 phút |
| Checkbox Nghe chat trong dry-run; checkbox Live Mode | `_cost`; offline mặc định không gọi mạng, listen chỉ đọc Twitch; Live phải xác nhận riêng mỗi Start |
| Progress số tin và thời lượng; Rest countdown, paused, inflight, next-turn | `_progress`; tỷ lệ từ trạng thái thật |
| Lưu cấu hình | `_draft(live=False)`, `save_config`; lưu dry-run, reset consent; cấu hình và OAuth khóa khi chạy |

Giá trị config không có widget riêng vẫn cần bảo toàn: `max_reply_chars` (≤350), `llm_max_tokens` (≤90); dùng dataclasses.replace để không mất field. Consent bị tiêu thụ dù Start thất bại, reset khi Save/Stop/chuyển workspace.

## 4. Twitch V1 (1 tài khoản)

Nguồn: `local_app/twitch_ui.py:render_twitch`.

| Widget / chức năng | Hàm xử lý |
|---|---|
| Metrics Worker, Dry-run/LIVE, tài khoản; message/notice | `service.snapshot` |
| Cập nhật trạng thái, Dừng bot | rerun / `stop_worker` |
| Expander kết nối: login, trạng thái OAuth, Chuẩn bị đăng nhập, link Twitch, Hủy đăng nhập/Xóa local | `auth_manager` → `AuthManager.snapshot`, `begin`, `disconnect`; prepare/disconnect khóa khi worker chạy |
| Form: tên kênh, lệnh gọi ≤21, cá tính ≤2000, FAQ ≤4000, allow @mention checkbox, blocklist nhiều dòng | `load_config`, `replace`, `save_config` |
| Output tokens 32–300; dry-run checkbox | Cùng form; mặc định tokens=150 |
| Cooldown toàn kênh và mỗi người 0–3600s; yêu cầu/giờ 1–120; model/phiên 1–60 | Cùng form; lưu cho lần chạy kế tiếp, không thay worker đang chạy |
| Lưu cấu hình Twitch | `save_config`, xóa `live_confirmed` |
| Expander offline: câu hỏi thử, Xem preview offline, output code | `format_reply('[DRY-RUN] ...')`; không mạng/GPU |
| Checkbox cho phép gửi công khai/gọi GPU; Bắt đầu bot | load config đã lưu + validate; kiểm tra local OAuth; LIVE cần ack, lưu live_confirmed rồi `start_worker` |
| Thống kê JSON, preview, 20 sự kiện metadata gần nhất với giờ | snapshot `stats`, `preview`, `events`; giữ thông báo giới hạn/blocklist hiện tại |

Field config ẩn cần giữ: queue_limit=3, queue_ttl=90s, history_turns=2, max_reply_chars=450, llm_timeout_s=110. Giữ mapping disk `DISK_NAMES` (channel_login, bot_prefix, persona_prompt, llm_max_tokens, v.v.), không tự đổi schema.

## 5. Phụ thuộc Streamlit / state cần tách

- `app.py`: cache `get_client`; session `messages`, `draft_prompt`, `health_result`, `workspace`, `matrix_motion`; inference/system prompt do widget quản lý.
- `ui.py`: `workspace_transition_previous`, `gemma_entrance_played`; đọc asset và inject CSS/JS, components/iframe.
- `audience_ui.py`: cache `auth_manager(max_entries=1)`; `audience_auth_manager`, `audience_oauth_url`, `audience_error`, `audience_reset_consent`; draft channel/game/title, burst/interval/rest, limits, blocklist, listen/live_ack, từng slot name/color/personality/enabled/weight và cue.
- `twitch_ui.py`: cache `auth_manager`; `twitch_notice`, `twitch_auth_url`, `twitch_offline_preview`; widget keys `tw_channel`, `tw_dry`, `tw_preview_q`, `tw_live_ack` cùng form fields chưa đặt key.
- Không tìm thấy `st.secrets` trong source Python đã quét; credentials đọc dotenv/env và TokenStore. Các module nghiệp vụ trên không import Streamlit. Fragment/rerun/stop/form-clear/disabled conditions cần thay bằng state và API, không chỉ thay tên widget.

## 6. Sakuga VFX — biến CSS thực tế và workflow

Đã đọc toàn bộ [SKILL.md](https://sakuga-vfx.vercel.app/skills/sakuga-vfx/SKILL.md). Web tool bị lỗi HTTP 400; đọc thành công qua Invoke-WebRequest. Không cài skill hoặc tải vendor vào repo. Đã đọc qua HTTP nguyên bản 10 JS component vào bộ nhớ và trích tất cả tên `--sk-*`, không sửa mã.

Nguồn mỗi file: `https://sakuga-vfx.vercel.app/{component}/{component}.js`, với component = button, radio, slider, tabs, input, toggle, checkbox, progress, toast, tooltip. Cả 10 cùng chứa bộ core:

```css
--sk-card
--sk-ink
--sk-dim
--sk-soft
--sk-pri
--sk-pri-ink
--sk-acc
--sk-track
--sk-r
--sk-bw
--sk-sh
--sk-btn-sh
--sk-btn-line
--sk-alt-sh
--sk-alt-line
--sk-tick
--sk-fill
--sk-on-pri
```

Biến riêng thực tế: slider có `--sk-slider-width`; input có `--sk-input-width`; progress có `--sk-progress-width`. Tổng cộng 21 tên duy nhất trong 10 file. `--sk-r`/`--sk-bw` là hình học; `--sk-sh`, `--sk-btn-sh`, `--sk-alt-sh` là CSS shadow, không phải màu đơn.

Ánh xạ dự kiến để Phase 4 đối chiếu: ink/pri-ink/btn-line/alt-line/tick → #3B235A; card/on-pri → #FAF6EB; dim → #6E5494; soft/pri/track → nhóm tím #B892FF/#C7A8FF/#D7C4FA; acc/fill → #F2A2C6; có thể dùng #9EC5FE cho nhấn phụ. Phải kiểm tra palette canvas thực tế, không giả định chỉ override host là đủ.

Component có chức năng thật: button hành động; radio workspace; slider inference và range Audience (cần kiểm tra khả năng range, giữ đủ hai đầu min/max); tabs Control Deck; input các ô ngắn; toggle các boolean phù hợp; **checkbox cần tải** vì cả Audience và Twitch có checkbox; progress cho tác vụ/tiến trình thật; toast kết quả; tooltip trợ giúp. Rating không có công năng. Textarea/color picker/number input vẫn cần control HTML phù hợp.

Wire it in: từng JS nguyên bản, script thường không module, core chung tái dùng window.SakugaFX; properties/attributes cho state, change/input cho value, click cho button, sakuga:done cho progress. Button.done chỉ sau thành công API theo spec; progress không demo. Chừa slider 30px trên, progress 70px trên/~110px dưới; không cắt canvas bằng wrapper.

Check it để Phase 4 thực hiện: pointer/touch thật qua DevTools, keyboard Tab và phím điều khiển, desktop + 390px không cuộn ngang, FormData của value controls; frame inspection bằng look.mjs phân biệt với xem realtime. Core khai báo reduced-motion; phải xác minh cả hai theme, state vẫn thay đổi. Phase 0 chưa kiểm tra trình duyệt và chưa tuyên bố VFX đạt chuẩn.

## 7. Rủi ro / bổ sung API cần giữ parity

1. Health endpoint hiện có thể cold-start GPU. GET status mới cần trả cached/unknown local, không dùng health như polling. Chỉ wake/chat được gọi Modal.
2. Client sync và subprocess/lock có thể block event loop. SSE cần thread/cancellation an toàn, đóng stream khi client abort; không đóng generator từ thread khác khi đang chạy. Giữ quy tắc lỗi không commit history; định nghĩa partial/stop rõ ở Phase 1.
3. Session Streamlit từng trình duyệt không tương đương global singleton. Cần session isolation cho chat/draft; worker và OAuth manager shared phải thread-safe, giữ callback sống qua request. Không trả token trong JSON/static/log.
4. OAuth Audience và V1 dùng redirect/cổng 8765; cần xử lý tranh chấp pending flow theo logic hiện có, không khởi tạo callback chỉ vì GET state.
5. Worker phải sống độc lập với web tab và reload server; giữ OS locks, marker và file paths. Snapshot Twitch có kiểm tra lock/tạo thư mục local, không đồng nghĩa hoàn toàn không ghi đĩa, nhưng không gọi mạng.
6. Bổ sung mapping endpoint ngoài danh sách tối thiểu: VA resume, disconnect/{slot}; Twitch GET/POST config, offline preview; cập nhật tài khoản chỉ đọc lại local (khác refresh token remote). GET state/feed phải trả đủ metrics/progress/errors/context/events đã kiểm kê.
7. VA Start dùng draft chưa Save; Twitch Start dùng config đã lưu. Không hợp nhất semantics. Consent không được biến thành checkbox persist tự cấp quyền khi đổi theme/reload.
8. Dữ liệu nháp, active tab, textarea, slider range, focus và streaming không được mất khi switch theme. Theme toggle chỉ đổi presentation, không mount lại workspace hoặc restart request.
9. Hiện hero có GSAP và iframe parent bridge, Matrix SVG/CSS; chưa có Dual-Motion native DOM. Cần lifecycle kill tweens/rAF, không để canvas Sakuga còn vẽ khi sang hacker; reduced motion và tải core chung phải được kiểm chứng sau.
10. Màu nick Audience mặc định có xanh neon; giữ config nghiệp vụ nhưng cần chiến lược hiển thị pastel để đáp ứng zero-neon, không âm thầm sửa config. Markdown/chat/feed phải giữ escaping và tránh HTML injection khi chuyển sang innerHTML.
11. Tests UI cũ phụ thuộc Streamlit; giữ làm tài liệu parity, chuyển verification theo từng Phase sau. Không dọn Streamlit trước Phase 5.

## Stop & Verify Gate 0

- [x] Tạo `docs/MIGRATION_AUDIT.md`, kiểm kê Sidebar và đủ 3 workspace với hàm Python, state, Sakuga tokens và rủi ro.
- [x] Chưa sửa file code chạy nào; thao tác ghi duy nhất của Phase 0 là báo cáo này.
- [x] Chưa chạy worker/OAuth/GPU, chưa cài dependency, chưa tạo backend/frontend/vendor.
- **DỪNG tại Phase 0. Chờ người dùng duyệt trước Phase 1.**
