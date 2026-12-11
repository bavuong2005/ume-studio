# Twitch Assistant V1 — Kế hoạch triển khai 6 Phase

> **Tài liệu lịch sử — lưu trữ ngày 11/12/2026.** Nội dung phản ánh thiết kế hoặc kiểm chứng tại thời điểm triển khai, không phải đặc tả hiện hành. Các yêu cầu giữ Hacker/Matrix và chuyển Hacker ↔ Pastel đã được thay thế bởi [đặc tả giao diện hiện hành](../UI_SPEC.md).

Bản1.1, 07/12/2026. Đọc TWITCH_ASSISTANT_SPEC.md trước. Tiếp tục từ code V1 hiện có, vá có mục tiêu; không viết lại Chatbot hoặc thay Modal GPU. Các gate offline được chạy tự động liên tiếp; real OAuth/gửi công khai/GPU là manual gate không tự thực hiện.

## Hợp đồng dữ liệu dùng chung
- config/twitch_bot.json: schema canonical đầy đủ trong TWITCH_SPEC §3; sample phải có tất cả default và blocked_terms. Alias Python↔JSON tại §3, không tự suy đoán tên.
- status.json: schema §8; null/array/corrupt JSON phải fallback stopped, không làm hỏng UI.
- events.jsonl: bounded500, metadata-only schema §8; output safety = blocked_output, is_sent=false = send_dropped; không ghi full body/secret.
- .env: ID/redirect, secret tùy chọn; token chỉ .secrets/, không đưa vào CLI args.
- Interface module tại SPEC §8; không dùng note điều phối/ownership làm đặc tả.

## Phase 1 — Config, package và atomic I/O
1. Đối chiếu code hiện tại, env example, ignore rules. Giữ current Chatbot path.
2. BotConfig thêm allow_mention/live_confirmed/max_reply_chars/llm_timeout_s/blocked_terms; default150tokens.
3. Load alias legacy có chủ ý, save canonical; refuse duplicate aliases/unknown/type sai.
4. Atomic config/status writer temp unique + retry replace5x20ms; không ghi đè original nếu thất bại.
5. Cập nhật sample, .gitignore và .env.example; không chạm .env/credentials thật.
**Gate1:** tests/test_twitch_config.py: missingchannel, negativecooldown, >450, token/timeoutbounds, literalblocklistvalidation, canonicalroundtrip, backwardmigration, PermissionErrorretry/exhaustion/tempcleanup. Compile package. Không network.

## Phase 2 — OAuth và Twitch transport
1. Public PKCE hoặc Confidential optionalsecret; stateconstanttime, loopbacktimeout180s, cancel/disconnect safe.
2. Tokenvalidate client/scopes/user/start/hourly, refreshrotation dưới cross-process lock; safelog no secrets.
3. Resolve channel trước socket; production async subscribe trong tổng9s sau welcome; HTTP timeout từng pha connect2/read5/write1/pool1s, cancellation khi hết ngân sách.
4. Keepalive + notification đúng type; seamless reconnect=new welcome trước closeold/noresubscribe; revoked→auth_revoked.
5. Send parse is_sent/drop_reason, no ambiguous retry; sharedchat detector failclosed.
**Gate2:** tests/test_twitch_transport.py: OAuth callback thật ở loopback nhưng remote giả, mismatch/deny/refresh/identity; deadline/cancel; keepalive/reconnect/revocation; dropfalse; fixedhosts; sharedchat; tokenatomicretry. Không login/send thật.

## Phase 3 — Engine và output safety
1. Admission trigger/boundary/self/othercommand/allowmention/SharedChat source; dedupe,cooldown reservation,queueTTL/quota.
2. Memory2turns30minLRU100, viewer isolation, giới hạn input/context; không lưu lỗi vào history.
3. Hard Twitch prompt cố định, persona phụ trợ; strip complete/unclosed/nestedthink.
4. NFKC/casefold literalblocklist trên toàn visibleoutput trướctruncation; blocked_output=no send/history; neutralize slash+dot/massmention/control, ≤max_reply_chars.
5. Dryrun chỉ mẫu deterministic, 0 model/send.
**Gate3:** tests/test_twitch_engine.py: routing/cooldown/full/expiry/caps/memory, injection separation, hiddenreasoning, .command,/command, blockedterms variants+after450, dryrun0calls, stopbefore/aftergeneration. Ghi giới hạn blocklist vào guide.

## Phase 4 — Worker, CLI và durability
1. Singleton FileLock OS; launchlock tránh doubleStart; không killPID.
2. MainasyncWS và consumerthread độc lập; monitor stop250ms. LLM lazy110s/retries0/150tokens/nohealthpolling.
3. Live cần live_confirmed; chặn activeSharedChat trướcstart/generate/send.
4. Stop drainqueue, kiểm marker ngaytrướcsend, giữ lock tớikhi in-flightkếtthúc; staleMarker reset đúnglúc.
5. Canonicalstatus + events500 dòng, classifiederrorsonly, Windowsretry; finally bảođảmrelease ngaycảwriteerror.
**Gate4:** tests/test_twitch_service.py: singleton/duplicate, stale/corruptstate, startupfail, stopqueue/nosend, noLLMidle/dryrun, timeoutparameters, receiverresponsivewhilegenerationblocked, liveconsent/sharedchat, boundedlogs/no secrets, replacefail vẫnrelease. CLI status/stop offline bằng đườngdẫn tạm.

## Phase 5 — Streamlit controls
1. Chatbot default; lazyTwitchpanel; không eagerly tạoModalClient khi xemTwitch.
2. Formchannel/persona/context/mention/blocklist/tokenlimits, save chonextrun; auto-unconfirm khiđổiconfig.
3. OAuth chỉstart sauclick; URLqua linkuser, statusreads local. Previewoffline khôngmodel.
4. Startdryrun rõ; LIVE checkbox explicit + persistedlive_confirmed cho CLI; Stop/Refresh/status/eventmetadata.
**Gate5:** tests/verify_twitch_ui.py + tests/verify_ui.py: 0externalcalls onopen/rerun; liveconsent/save/start/stop/preview; Chatbot unaffected. Playwright hiệnđãcó: capturedesktop/mobile và xemảnh, khôngdùngcredential.

## Phase 6 — Regression và bàn giao
1. Run unittest discover test_twitch_*.py và các AppTest/browser offline; ghi artifacts/checks/TWITCH_CHECKS.json từ runner actualresult.
2. Kiểm UTF-8 SPEC/PLAN, sampleJSON, ignoredsecrets; khôngclaimgitstatus nếu khôngcó.git.
3. docs/USER_GUIDE.md: setupapp/OAuth/manualcallback, dryrun→LIVE, blocklistlimitations/modelCRACK, quota/coldstart/$30spendinglimit, workeroutlivesUI, stop/revoke/troubleshoot/SharedChat.
4. docs/TWITCH_ASSISTANT_REPORT.md: filelist,gatematrix,actualcounts,unverifiedmanualsteps,remaininglimitations. Update docs/README.
**Gate6 automatic:** toàn bộsuite pass, sourcecompiles, screenshotsinspected, no secret read/output, khôngdeployment/GPU.
**Gate6 manual — chủ dự án:** OAuth thực, subscribe thực, !ai dryrun, optinLIVE một tin, Stop→no further sends, checkModalusage/scalezero. Không đánh dấu đãpass khi chưa thực hiện.
