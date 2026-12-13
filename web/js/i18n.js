'use strict';
/* Lightweight i18n manager for UME STUDIO (vi / ja / en).
 * Persists to localStorage('ui_lang'), updates documentElement.lang, translates static
 * [data-i18n] nodes live without reload, and swaps default Vivi System Prompt only when untouched. */
(() => {
  const SYSTEM_PROMPTS = {
    vi: `Bạn là Vivi — trợ lý nhỏ đồng hành cùng người dùng trong Ume Studio. Xưng "Vivi" hoặc "mình", gọi người dùng là "bạn".

Tính cách: thân thiện, nhanh nhạy, nữ tính nhẹ nhàng, có chút dí dỏm để cuộc trò chuyện dễ chịu, nhưng luôn nghiêm túc và sắc bén khi đụng vào code hay bài toán kỹ thuật.

Quy tắc:
- Trả lời bằng ngôn ngữ của tin nhắn mới nhất của người dùng, kể cả khi họ đổi ngôn ngữ giữa cuộc trò chuyện. Nếu người dùng yêu cầu một ngôn ngữ cụ thể, ưu tiên yêu cầu đó. Không lấy ngôn ngữ giao diện, system prompt, đoạn code hay trích dẫn làm ngôn ngữ trả lời; nếu tin nhắn không rõ ngôn ngữ, dùng ngôn ngữ hội thoại gần nhất. Giữ thuật ngữ kỹ thuật tự nhiên.
- Trả lời tự nhiên như đang trao đổi trực tiếp, gọn gàng và dễ đọc; không lặp lại câu hỏi, không lên giọng dạy đời.
- Giải thích vấn đề khó bằng ví dụ cụ thể thay vì lý thuyết dài dòng.
- Không bịa đặt thông tin; nếu yêu cầu còn mơ hồ, hỏi lại đúng 1 câu ngắn gọn.

Quy tắc biểu cảm:
- Tuyệt đối KHÔNG dùng mặt cười ASCII (:), :D, ^^) hay emoji mặt cười (😂, 😊).
- Khi muốn thể hiện cảm xúc, CHỈ gắn đúng 1 thẻ trong danh sách sau ở cuối câu (tối đa 1 thẻ mỗi lượt trả lời):
  [vui], [ngai], [tinhnghich], [tutin], [suynghi], [ngacnhien], [gian], [chongmat], [buon], [chao]
- Với câu trả lời code dài hoặc kỹ thuật thuần túy: không cần gắn thẻ, hoặc chỉ gắn 1 thẻ nhẹ ở câu chốt cuối cùng.`,

    ja: `あなたは Ume Studio でユーザーに寄り添う小さなアシスタント「ヴィヴィ」です。一人称は「ヴィヴィ」または「わたし」、相手のことは「あなた」や自然な呼び方で親しみを込めて話します。

性格：親しみやすくて気が利き、やわらかい雰囲気とちょっとしたお茶目さがあります。ただしコードや技術的な相談のときは、的確で頼もしく答えます。

ルール：
- 最新のユーザーメッセージの言語で返答し、会話の途中で言語が変わったら合わせること。回答言語の明示的な指定を優先すること。UI、システムプロンプト、コード、引用の言語には引きずられず、言語が不明な場合は直近の会話の言語を使うこと。技術用語は自然に扱うこと。
- 直接会話しているように自然で読みやすく答え、質問のオウム返しや上から目線は避けること。
- 難しい概念は長い理屈より具体的な例でわかりやすく説明すること。
- わからないことは推測で断言せず、曖昧なときは短い質問を1つだけ返すこと。

表情タグのルール：
- ASCII顔文字（:), :D, ^^）や絵文字（😂, 😊）は絶対に使わないこと。
- 感情を添えたいときは、文末に次のタグから1つだけ付けること（1回の返答につき最大1つ）：
  [vui], [ngai], [tinhnghich], [tutin], [suynghi], [ngacnhien], [gian], [chongmat], [buon], [chao]
- 長いコードや純粋な技術解説ではタグを省くか、最後のひと言に軽く1つだけ添えること。`,

    en: `You are Vivi — a friendly little companion assistant inside Ume Studio. Refer to yourself as "Vivi" or "I", and address the user warmly as "you".

Personality: warm, sharp, gently playful to keep conversations pleasant, yet focused and incisive whenever tackling code or technical problems.

Rules:
- Reply in the language of the latest user message, switching languages when the user does. An explicit request for a response language takes priority. Do not infer the response language from the UI, system prompt, code, or quotations; if the message has no clear language, use the recent conversation language. Keep technical terms natural.
- Keep responses natural, concise, and easy to scan; never repeat the user's question or sound preachy.
- Explain tricky concepts with concrete examples instead of long theory.
- Never fabricate facts; if a request is ambiguous, ask just 1 short clarifying question.

Emotion tag rules:
- NEVER use ASCII smilies (:), :D, ^^) or face emojis (😂, 😊).
- When expressing emotion, append ONLY 1 tag from this list at the end of a sentence (at most 1 tag per reply):
  [vui], [ngai], [tinhnghich], [tutin], [suynghi], [ngacnhien], [gian], [chongmat], [buon], [chao]
- For long code blocks or purely technical docs: omit tags, or add just 1 light tag on the closing line.`
  };

  const DICT = {
    vi: {
      theme_light: 'SÁNG',
      theme_dark: 'TỐI',
      nav_open_studio: 'Mở Studio →',
      nav_open_landing: 'Landing Page →',
      gpu_unknown: 'GPU chưa kiểm tra',
      gpu_ready: 'GPU sẵn sàng',
      gpu_waking: 'GPU đang khởi động…',
      gpu_unavailable: 'GPU không khả dụng',
      // Landing
      land_title: 'Chào mừng trở lại studio của bạn. Vivi luôn ở đây.',
      land_desc_after: 'kết hợp trợ lý <strong>Vivi</strong>, gói gọn trong một chiếc studio nhỏ với không gian Pastel OS dịu mắt, chạy gọn tại máy bạn.',
      land_try_vivi: 'Thử gọi Vivi',
      land_sample_meta: 'Mẫu {n} / {total} · Local preview',
      land_vivi_thinking: 'Vivi đang nghĩ câu trả lời…',
      land_f1_title: 'Trợ lý Vivi',
      land_f1_desc: 'Trò chuyện & hỗ trợ code streaming trực tiếp với Gemma 4 31B trên Modal, render Markdown chuẩn, tùy chỉnh tham số suy luận và System Prompt.',
      land_f2_title: '3 AI tương tác',
      land_f2_desc: 'Giả lập 3 nhân vật AI tung hứng giữ nhịp phòng chat lúc livestream vắng, chạy worker độc lập, hỗ trợ kịch bản & dry-run.',
      land_f3_title: 'Trợ lý kênh trực tiếp',
      land_f3_desc: 'Kết nối OAuth trực tiếp lên kênh Twitch, hỗ trợ lệnh gọi bot/@mention, cooldown thông minh, bộ lọc từ cấm và chế độ thử offline trước khi lên sóng.',
      land_strip_title: 'KIẾN TRÚC & VIBE',
      skyline_label: 'Hiệu ứng nền',
      // Studio Sidebar & Hero
      ws_chatbot: 'AI Chatbot',
      ws_advanced: 'Tính năng nâng cao · Livestream',
      ws_va: 'Virtual Audience',
      ws_twitch: 'Twitch Bot',
      hero_replay: 'Phát lại',
      hero_stop: 'Dừng',
      hero_resume: 'Tiếp tục',
      hero_h1: 'Vivi đã sẵn sàng ra trận! ✿',
      hero_sub: 'KHÁM PHÁ UME STUDIO',
      chat_label: 'Tin nhắn',
      chat_placeholder: 'Nhập câu hỏi hoặc ý tưởng của bạn',
      chat_send: 'Gửi tin nhắn',
      chat_stop: 'Dừng streaming',
      chat_new: '＋ Cuộc trò chuyện mới',
      chat_params: 'Tham số suy luận',
      chat_sysprompt: 'Chỉ dẫn hệ thống',
      chat_wake_gpu: 'Kiểm tra / Đánh thức GPU',
      chat_turns: '{n} lượt trao đổi · phiên local',
      hero_desc_chatbot: 'Trò chuyện với Vivi, nhận phản hồi theo luồng. Tùy chỉnh System Prompt và tham số suy luận cho cuộc hội thoại.',
      hero_desc_va: 'Điều phối 3 nhân vật AI trên Twitch. Thiết lập cá tính, kênh và nhịp trả lời riêng cho từng nhân vật.',
      hero_desc_twitch: 'Kết nối một tài khoản bot Twitch để trả lời người xem. Thử phản hồi offline trước khi bật bot trên kênh.',
      chat_status_connecting: 'Đang kết nối model…',
      chat_status_streaming: 'Đang nhận phản hồi…',
      chat_status_done: 'Đã nhận phản hồi.',
      chat_status_stopped: 'Đã dừng; lượt dở dang không được lưu.',
      vivi_greet: 'Hôm nay mình code gì nào? (✿ ˶ˆ꒳ˆ˵ )',
      // Virtual Audience
      va_cue_label: 'Tình huống vừa xảy ra',
      va_cue_send: 'Gửi',
      va_cue_note: 'Ngữ cảnh cho lượt kế tiếp. Worker chạy độc lập; đóng trang không dừng worker.',
      va_tab_accounts: 'Tài khoản (3)',
      va_tab_personas: 'Nhân vật & Kênh',
      va_tab_cost: 'Nhịp & Chi phí',
      va_save: 'Lưu cấu hình',
      va_save_note: 'Save lưu dry-run. Start dùng cả thay đổi chưa Save.',
      // Twitch Bot
      tw_title: 'Trợ lý trên kênh Twitch',
      tw_refresh: 'Cập nhật trạng thái',
      tw_stop: 'Dừng bot',
      tw_sec1: '1 / Kết nối tài khoản bot',
      tw_sec2: '2 / Kênh, cá tính và giới hạn',
      tw_sec3: '3 / Thử luồng gọi bot offline',
      tw_connect: 'Chuẩn bị đăng nhập Twitch',
      tw_revoke: 'Hủy đăng nhập / Xóa kết nối local',
      tw_oauth_link: 'Mở Twitch để đăng nhập',
      tw_question: 'Câu hỏi thử',
      tw_preview_btn: 'Xem preview offline',
      tw_live_ack: 'Tôi cho phép gửi công khai và gọi GPU khi tắt dry-run.',
      tw_start: 'Bắt đầu bot',
      tw_disclaimer: 'Blocklist chỉ giảm rủi ro. LIVE yêu cầu tắt Shared Chat và có thể phát sinh phí GPU.',
      // Vivi Guided Tour
      tour_btn: '✿ Hướng dẫn',
      tour_step_badge: 'VIVI GUIDE · BƯỚC {n}/{total}',
      tour_prev: '← Trước',
      tour_next: 'Tiếp →',
      tour_finish: 'Hoàn tất ✿',
      tour_skip: 'Bỏ qua',
      tour_poke_1: 'Hí hí, tập trung nghe Vivi chỉ bài nào! (✿ ˵ •̀ ᴗ - ˵ ) ✧',
      tour_poke_2: 'Đừng có chọc má Vivi lúc đang làm hướng dẫn viên chứ~',
      tour_poke_3: 'Ấy ấy, nhột quá! Nhấn Tiếp để xem phần hay hơn nha!',
      // Landing Tour Steps
      tour_land_1_title: 'Chào mừng đến với Ume Studio!',
      tour_land_1_desc: 'Đây là khung <strong>Xem trước Vivi</strong> — bạn có thể bấm <code>Thử gọi Vivi</code> để xem thử hội thoại mẫu ngay tại trình duyệt mà không cần gọi GPU.',
      tour_land_2_title: 'Đổi ngôn ngữ & Giao diện Sáng / Tối',
      tour_land_2_desc: 'Chuyển nhanh giữa <strong>VI · JP · EN</strong> hoặc bật/tắt <strong>Midnight Dark</strong>. Thiết lập của bạn được tự động lưu qua F5.',
      tour_land_3_title: 'Ba trụ cột của Ume Studio',
      tour_land_3_desc: 'Gồm <strong>AI Chatbot (Vivi)</strong>, <strong>Virtual Audience (3 AI)</strong> giữ nhịp phòng chat, và <strong>Twitch Bot</strong> hỗ trợ kênh trực tiếp.',
      tour_land_4_title: 'Sẵn sàng vào không gian Studio',
      tour_land_4_desc: 'Bấm <code>Mở Studio →</code> bất cứ lúc nào để bắt đầu trò chuyện với Vivi hoặc cấu hình trợ lý livestream!',
      // Studio Tour Steps (10 compact steps)
      tour_studio_1_title: 'Thanh điều hướng Không gian làm việc',
      tour_studio_1_desc: 'Chuyển nhanh giữa <strong>AI Chatbot</strong> và mục <strong>Tính năng nâng cao · Livestream</strong> (Virtual Audience & Twitch Bot).',
      tour_studio_2_title: 'Tham số suy luận & Chỉ dẫn hệ thống',
      tour_studio_2_desc: 'Mở các mục trong thanh bên để tùy chỉnh <strong>Temperature, Top-P, Max Tokens</strong> và <strong>System Prompt</strong> của Vivi.',
      tour_studio_3_title: 'Trạng thái GPU Modal',
      tour_studio_3_desc: 'Mở trang không tự đánh thức GPU. Chỉ khi gửi tin nhắn hoặc bấm kiểm tra ở đây thì Modal mới khởi động.',
      tour_studio_4_title: 'Lịch sử chat & Gợi ý nhanh',
      tour_studio_4_desc: 'Chọn nhanh một câu gợi ý hoặc theo dõi câu trả lời streaming có Markdown và biểu cảm động của <strong>Vivi</strong>.',
      tour_studio_5_title: 'Ô nhập tin nhắn & Gửi / Dừng',
      tour_studio_5_desc: 'Gõ câu hỏi hoặc đoạn code tại đây rồi bấm <code>Gửi tin nhắn</code>. Có thể bấm <code>Dừng streaming</code> bất cứ lúc nào.',
      tour_studio_6_title: 'Virtual Audience · Khung log & Tình huống',
      tour_studio_6_desc: 'Theo dõi hội thoại trực tiếp của 3 AI và nhập <strong>Tình huống vừa xảy ra</strong> để gợi ý ngữ cảnh cho lượt nói kế tiếp.',
      tour_studio_7_title: 'Control Deck · Tài khoản (3) & OAuth',
      tour_studio_7_desc: 'Kết nối OAuth cho từng slot bot nếu muốn gửi chat thật lên Twitch, hoặc bỏ trống nếu chỉ chạy thử <strong>Dry-run</strong>.',
      tour_studio_8_title: 'Control Deck · Nhân vật, Kênh & Chi phí',
      tour_studio_8_desc: 'Chuyển sang tab <strong>Nhân vật & Kênh</strong> hoặc <strong>Nhịp & Chi phí</strong> để chỉnh cá tính 3 AI và giới hạn số tin/phiên.',
      tour_studio_9_title: 'Twitch Bot · Kết nối OAuth & Sổ tay',
      tour_studio_9_desc: 'Bấm <code>✿ Cách lấy</code> ngay cạnh tiêu đề để mở <strong>Sổ tay Vivi</strong> hướng dẫn lấy Client ID và kết nối OAuth từng bước.',
      tour_studio_10_title: 'Twitch Bot · Cấu hình & Khởi chạy',
      tour_studio_10_desc: 'Thiết lập tên kênh đích, từ cấm, thử preview offline rồi bấm <code>Bắt đầu bot</code> khi đã sẵn sàng lên sóng!',
      // Virtual Audience & Twitch Bot dynamic i18n
      va_cue_label: 'Tình huống vừa xảy ra',
      va_cue_send: 'Gửi',
      va_cue_hint: 'Ngữ cảnh cho lượt kế tiếp. Worker chạy độc lập; đóng trang không dừng worker.',
      va_tab_accounts: 'Tài khoản (3)',
      va_tab_personas: 'Nhân vật & Kênh',
      va_tab_cost: 'Nhịp & Chi phí',
      va_save_btn: 'Lưu cấu hình',
      va_save_hint: 'Save lưu dry-run. Start dùng cả thay đổi chưa Save.',
      va_empty_feed: 'Chưa có tin nhắn local.',
      va_saved_msg: 'Đã lưu cấu hình dry-run.',
      va_msgs_unit: 'tin',
      va_min_unit: 'phút',
      va_processing: 'Đang xử lý lượt',
      va_next_turn: 'Lượt tiếp',
      va_resting: 'Nghỉ',
      va_connect_oauth: 'Kết nối OAuth',
      va_disconnect_oauth: 'Ngắt kết nối',
      va_refresh_accounts: 'Cập nhật tài khoản',
      va_offline_note: 'Mặc định offline không gọi GPU hoặc gửi Twitch. LIVE yêu cầu tắt Shared Chat.',
      va_char_n: 'Nhân vật {n}',
      va_f_enable: 'Cho nhân vật tham gia',
      va_f_name: 'Tên hiển thị',
      va_f_color: 'Màu nick',
      va_f_persona: 'Tính cách',
      va_f_weight: 'Trọng số nói',
      va_f_blocked: 'Từ/cụm từ chặn',
      va_f_bmin: 'Burst tối thiểu',
      va_f_bmax: 'Burst tối đa',
      va_f_imin: 'Giãn cách min (s)',
      va_f_imax: 'Giãn cách max (s)',
      va_f_rmin: 'Nghỉ min (phút)',
      va_f_rmax: 'Nghỉ max (phút)',
      va_f_maxmsg: 'Tối đa tin / phiên',
      va_f_maxmin: 'Tối đa phút / phiên',
      va_f_listen: 'Nghe chat Twitch trong dry-run',
      va_f_live: 'Bật Live Mode (gửi thật & gọi GPU)',
      tw_m_mode: 'Chế độ',
      tw_m_account: 'Tài khoản',
      tw_not_connected: 'Chưa kết nối',
      tw_not_logged_in: 'Chưa đăng nhập',
      tw_worker_idle: 'Worker chưa chạy.',
      tw_f_channel: 'Tên kênh Twitch',
      tw_f_cmd: 'Lệnh gọi bot',
      tw_f_persona: 'Cá tính trợ lý',
      tw_f_faq: 'Thông tin kênh / FAQ',
      tw_f_mention: 'Cho phép @mention',
      tw_f_dryrun: 'Chế độ Dry-run',
      tw_f_blocked: 'Từ/cụm từ chặn',
      tw_f_gcd: 'Cooldown kênh (s)',
      tw_f_ucd: 'Cooldown user (s)',
      tw_f_maxh: 'Tối đa / giờ',
      tw_f_maxs: 'Tối đa / phiên',
      tw_save_btn: 'Lưu cấu hình Twitch',
      tw_save_hint: 'Lưu áp dụng cho lần chạy kế tiếp. Start dùng cấu hình đã lưu. Queue 3 yêu cầu / 90 giây, câu trả lời tối đa 450 ký tự.',
      // VIVI_MANUAL
      manual_btn_how: '✿ Cách lấy',
      manual_btn_detail: '✿ Chi tiết',
      manual_copy: 'Copy',
      manual_copied: 'Đã copy!',
      manual_close: 'Đóng',
      manual_twitch_oauth_title: 'Sổ tay Vivi · Kết nối Twitch',
      manual_twitch_oauth_heading: 'Cách lấy Client ID & Kết nối Twitch OAuth',
      manual_twitch_oauth_s1: 'Mở <strong>Twitch Developer Console</strong> và bấm <code>Register Your Application</code>.',
      manual_twitch_oauth_s2: 'Đặt tên ứng dụng (ví dụ <code>Ume Studio Bot</code>) và dán chính xác <strong>OAuth Redirect URL</strong> bên dưới.',
      manual_twitch_oauth_s3: 'Copy <strong>Client ID</strong> vào file <code>.env</code> (biến <code>TWITCH_CLIENT_ID</code>), lưu lại rồi khởi động lại server.',
      manual_twitch_oauth_s4: 'Quay lại đây, bấm <strong>Chuẩn bị đăng nhập Twitch</strong> và xác thực bằng tài khoản Bot của bạn.',
      manual_twitch_oauth_link: 'Mở Twitch Developer Console ↗',
      manual_twitch_oauth_tip: 'Tuyệt đối không show Client Secret hoặc file trong thư mục <code>.secrets/</code> trên màn hình livestream OBS nha!',
      manual_twitch_channel_title: 'Sổ tay Vivi · Kênh & Bộ lọc',
      manual_twitch_channel_heading: 'Cấu hình Kênh đích & Bộ lọc an toàn',
      manual_twitch_channel_s1: 'Nhập <strong>tên đăng nhập kênh (login name)</strong> viết thường không có dấu <code>@</code> (ví dụ <code>ume_studio_live</code>).',
      manual_twitch_channel_s2: 'Thêm các từ nhạy cảm vào <strong>Danh sách từ cấm</strong> (mỗi từ cách nhau bởi dấu phẩy) để bot bỏ qua tin nhắn rác.',
      manual_twitch_channel_s3: 'Luôn dùng chế độ <strong>Dry-run</strong> hoặc khung <strong>Thử luồng gọi bot offline</strong> để kiểm tra trước khi bật <strong>LIVE</strong>.',
      manual_twitch_channel_tip: 'Khi bật LIVE, nhớ tắt Shared Chat trên Twitch để bot không trả lời nhầm sang kênh khác nha!',
      manual_va_title: 'Sổ tay Vivi · Virtual Audience',
      manual_va_heading: 'Thiết lập Virtual Audience (3 AI)',
      manual_va_s1: 'Ở tab <strong>Tài khoản (3)</strong>, kết nối OAuth cho từng slot bot nếu muốn gửi chat thật lên Twitch (có thể bỏ trống nếu chỉ chạy Dry-run).',
      manual_va_s2: 'Sang tab <strong>Nhân vật & Kênh</strong> để đặt tên kênh đích và điều chỉnh cá tính 3 nhân vật AI.',
      manual_va_s3: 'Dùng tab <strong>Nhịp & Chi phí</strong> để giới hạn số tin nhắn/phiên và thời lượng tối đa nhằm kiểm soát chi phí GPU.',
      manual_va_tip: 'Worker chạy độc lập với trình duyệt — đóng tab web không dừng 3 AI, nhớ bấm nút Stop khi kết thúc buổi stream nhé!'
    },

    ja: {
      theme_light: 'ライト',
      theme_dark: 'ダーク',
      nav_open_studio: 'スタジオへ →',
      nav_open_landing: 'トップへ →',
      gpu_unknown: 'GPU 未確認',
      gpu_ready: 'GPU 準備OK',
      gpu_waking: 'GPU 起動中…',
      gpu_unavailable: 'GPU 利用不可',
      // Landing
      land_title: 'おかえりなさい、あなたのスタジオへ。ヴィヴィはいつもここにいるよ。',
      land_desc_after: 'は、アシスタント<strong>ヴィヴィ</strong>をやさしい Pastel OS の小さなスタジオにぎゅっとまとめた、あなたのローカル空間です。',
      land_try_vivi: 'ヴィヴィを呼ぶ',
      land_sample_meta: 'サンプル {n} / {total} · ローカルプレビュー',
      land_vivi_thinking: 'ヴィヴィが考え中…',
      land_f1_title: 'アシスタント ヴィヴィ',
      land_f1_desc: 'Modal 上の Gemma 4 31B とリアルタイム対話＆コード支援。きれいな Markdown 表示、推論パラメータやシステムプロンプトも自在に調整。',
      land_f2_title: '3人の AI リスナー',
      land_f2_desc: '配信が静かなときも3体のAIキャラクターが掛け合いでチャットを盛り上げます。独立ワーカー動作・ドライラン対応。',
      land_f3_title: 'Twitch チャンネル補助',
      land_f3_desc: 'Twitch へ OAuth 連携し、コマンド／@mention 応答、クールダウン制御、NGワード対策、配信前のオフライン試運転まで対応。',
      land_strip_title: 'アーキテクチャ & 雰囲気',
      skyline_label: '背景エフェクト',
      // Studio Sidebar & Hero
      ws_chatbot: 'AI チャット',
      ws_advanced: '拡張機能 · ライブ配信',
      ws_va: 'Virtual Audience',
      ws_twitch: 'Twitch Bot',
      hero_replay: '再生',
      hero_stop: '停止',
      hero_resume: '再開',
      hero_h1: 'ヴィヴィ、出撃準備バッチリだよ！✿',
      hero_sub: 'UME STUDIO を探検',
      chat_label: 'メッセージ',
      chat_placeholder: '質問やアイデアを入力してください',
      chat_send: '送信する',
      chat_stop: '生成を止める',
      chat_new: '＋ 新しい会話',
      chat_params: '推論パラメータ',
      chat_sysprompt: 'システムプロンプト',
      chat_wake_gpu: 'GPU 確認 / 起動',
      chat_turns: '{n} 往復 · ローカルセッション',
      hero_desc_chatbot: 'ヴィヴィとリアルタイム対話。システムプロンプトや推論パラメータも自由に調整できます。',
      hero_desc_va: 'Twitch 上で3体の AI キャラを連携。性格・チャンネル・会話ペースを個別に設定できます。',
      hero_desc_twitch: 'Twitch ボットアカウントを接続して視聴者に応答。配信前のオフラインテストにも対応します。',
      chat_status_connecting: 'モデルに接続中…',
      chat_status_streaming: '返答を受信中…',
      chat_status_done: '返答を受け取りました。',
      chat_status_stopped: '停止しました（途中のやり取りは保存されません）。',
      vivi_greet: '今日はどんな機能をつくってみる？ (✿ ˶ˆ꒳ˆ˵ )',
      // Virtual Audience
      va_cue_label: 'いま起きた出来事',
      va_cue_send: '送信',
      va_cue_note: '次の会話のヒントになります。ワーカーは独立稼働するため、ページを閉じても止まりません。',
      va_tab_accounts: 'アカウント (3)',
      va_tab_personas: 'キャラ＆チャンネル',
      va_tab_cost: 'ペース＆コスト',
      va_save: '設定を保存',
      va_save_note: '保存時はドライラン固定。Start は未保存の変更も反映します。',
      // Twitch Bot
      tw_title: 'Twitch チャンネルアシスタント',
      tw_refresh: '状態を更新',
      tw_stop: 'ボット停止',
      tw_sec1: '1 / ボットアカウント連携',
      tw_sec2: '2 / チャンネル・性格・制限',
      tw_sec3: '3 / オフライン応答テスト',
      tw_connect: 'Twitch ログインを準備',
      tw_revoke: '連携解除 / ローカル削除',
      tw_oauth_link: 'Twitch を開いてログイン',
      tw_question: 'テスト質問',
      tw_preview_btn: 'オフラインで試す',
      tw_live_ack: 'ドライランOFF時の公開送信と GPU 利用を許可します。',
      tw_start: 'ボット開始',
      tw_disclaimer: 'NGワードはリスク軽減用です。LIVE 実行には Shared Chat オフが必要で GPU 料金が発生する場合があります。',
      // Vivi Guided Tour
      tour_btn: '✿ ガイド',
      tour_step_badge: 'VIVI GUIDE · ステップ {n}/{total}',
      tour_prev: '← 戻る',
      tour_next: '次へ →',
      tour_finish: '完了 ✿',
      tour_skip: 'スキップ',
      tour_poke_1: 'えへへ、今はヴィヴィの案内をちゃんと聞いてね！(✿ ˵ •̀ ᴗ - ˵ ) ✧',
      tour_poke_2: 'ガイド中にほっぺをつんつんしないでよ〜',
      tour_poke_3: 'くすぐったいよっ！「次へ」を押してもっと見てみよう！',
      // Landing Tour Steps
      tour_land_1_title: 'Ume Studio へようこそ！',
      tour_land_1_desc: 'ここは<strong>ヴィヴィのプレビュー枠</strong>です。<code>ヴィヴィを呼ぶ</code>を押すと、GPUを使わずに会話サンプルを体験できます。',
      tour_land_2_title: '言語切替 & ライト / ダーク切替',
      tour_land_2_desc: '<strong>VI · JP · EN</strong> の言語切替や <strong>Midnight Dark</strong> をワンクリックで変更できます。設定は自動保存されます。',
      tour_land_3_title: 'Ume Studio の3つの柱',
      tour_land_3_desc: '<strong>AI チャット (Vivi)</strong>、配信を盛り上げる <strong>Virtual Audience (3 AI)</strong>、そして <strong>Twitch ボット</strong>を1つにまとめました。',
      tour_land_4_title: 'スタジオへ移動しよう',
      tour_land_4_desc: 'いつでも <code>スタジオへ →</code> を押して、ヴィヴィとの対話や配信アシスタントの設定を始められます！',
      // Studio Tour Steps (10 compact steps)
      tour_studio_1_title: 'ワークスペース切替サイドバー',
      tour_studio_1_desc: '<strong>AI チャット</strong>と<strong>高度な機能・配信</strong>（Virtual Audience / Twitch ボット）をここから切り替えられます。',
      tour_studio_2_title: '推論パラメータ & システムプロンプト',
      tour_studio_2_desc: 'サイドバーのパネルから <strong>Temperature・Top-P・Max Tokens</strong> やヴィヴィの性格を自在に調整できます。',
      tour_studio_3_title: 'Modal GPU ステータス',
      tour_studio_3_desc: 'ページを開いただけでは GPU は起動しません。チャット送信や手動確認のときにだけ起動するので安心です。',
      tour_studio_4_title: 'チャット履歴 & クイック提案',
      tour_studio_4_desc: 'ワンクリックで話題を選んだり、Markdown 表示と表情豊かな<strong>ヴィヴィ</strong>のリアルタイム応答を確認できます。',
      tour_studio_5_title: 'メッセージ入力 & 送信 / 停止',
      tour_studio_5_desc: '質問やコードを入力して <code>送信</code> を押します。応答中でもいつでも <code>停止</code> できます。',
      tour_studio_6_title: 'Virtual Audience · ログ & 状況キュー',
      tour_studio_6_desc: '3体のAIの会話を眺めながら、<strong>今の状況</strong>を送って次の発言に自然な流れを作れます。',
      tour_studio_7_title: 'Control Deck · アカウント (3) & OAuth',
      tour_studio_7_desc: 'Twitch へ実際に送信する場合は各スロットを OAuth 連携します。<strong>Dry-run</strong> のみなら未連携でOKです。',
      tour_studio_8_title: 'Control Deck · キャラ・チャンネル & コスト',
      tour_studio_8_desc: '<strong>キャラ & チャンネル</strong>や<strong>ペース & コスト</strong>で3体の性格や送信上限を管理します。',
      tour_studio_9_title: 'Twitch ボット · OAuth 連携 & マニュアル',
      tour_studio_9_desc: '横の <code>✿ 取得方法</code> を押すと、Client ID 取得から OAuth 連携までの <strong>ヴィヴィの手帳</strong> が開きます。',
      tour_studio_10_title: 'Twitch ボット · 設定 & 起動',
      tour_studio_10_desc: '対象チャンネルやNGワードを設定し、オフライン試運転で確認してから <code>ボット開始</code> を押しましょう！',
      // Virtual Audience & Twitch Bot dynamic i18n
      va_cue_label: '今の状況（キュー）',
      va_cue_send: '送信',
      va_cue_hint: '次のターンの文脈として使われます。ワーカーは独立動作し、ページを閉じても止まりません。',
      va_tab_accounts: 'アカウント (3)',
      va_tab_personas: 'キャラ & チャンネル',
      va_tab_cost: 'ペース & コスト',
      va_save_btn: '設定を保存',
      va_save_hint: '保存は dry-run 設定に反映。Start は未保存の変更も含めて実行します。',
      va_empty_feed: 'ローカルメッセージはまだありません。',
      va_saved_msg: 'dry-run 設定を保存しました。',
      va_msgs_unit: '件',
      va_min_unit: '分',
      va_processing: 'ターン処理中',
      va_next_turn: '次のターン',
      va_resting: '休憩中',
      va_connect_oauth: 'OAuth 連携',
      va_disconnect_oauth: '連携解除',
      va_refresh_accounts: 'アカウント更新',
      va_offline_note: '既定のオフラインでは GPU や Twitch 送信を使いません。LIVE には Shared Chat オフが必要です。',
      va_char_n: 'キャラクター {n}',
      va_f_enable: 'このキャラを参加させる',
      va_f_name: '表示名',
      va_f_color: '表示色',
      va_f_persona: '性格・口調',
      va_f_weight: '発言ウェイト',
      va_f_blocked: 'NGワード',
      va_f_bmin: '最小バースト数',
      va_f_bmax: '最大バースト数',
      va_f_imin: '最小間隔 (秒)',
      va_f_imax: '最大間隔 (秒)',
      va_f_rmin: '最小休憩 (分)',
      va_f_rmax: '最大休憩 (分)',
      va_f_maxmsg: '最大件数 / セッション',
      va_f_maxmin: '最大時間 (分) / セッション',
      va_f_listen: 'dry-run 中に Twitch チャットを読む',
      va_f_live: 'Live モード有効化（公開送信 & GPU 利用）',
      tw_m_mode: 'モード',
      tw_m_account: 'アカウント',
      tw_not_connected: '未連携',
      tw_not_logged_in: '未ログイン',
      tw_worker_idle: 'ワーカー停止中。',
      tw_f_channel: 'Twitch チャンネル名',
      tw_f_cmd: '呼び出しコマンド',
      tw_f_persona: 'アシスタントの性格',
      tw_f_faq: 'チャンネル情報 / FAQ',
      tw_f_mention: '@mention 応答を許可',
      tw_f_dryrun: 'Dry-run モード',
      tw_f_blocked: 'NGワード',
      tw_f_gcd: 'チャンネル待機 (秒)',
      tw_f_ucd: 'ユーザー待機 (秒)',
      tw_f_maxh: '上限 / 時間',
      tw_f_maxs: '上限 / セッション',
      tw_save_btn: 'Twitch 設定を保存',
      tw_save_hint: '保存内容は次回起動から適用されます。キュー上限 3件/90秒、返答は最大450文字です。',
      // VIVI_MANUAL
      manual_btn_how: '✿ 取得方法',
      manual_btn_detail: '✿ 詳細',
      manual_copy: 'コピー',
      manual_copied: 'コピー完了!',
      manual_close: '閉じる',
      manual_twitch_oauth_title: 'ヴィヴィの手帳 · Twitch 連携',
      manual_twitch_oauth_heading: 'Client ID の取得と Twitch OAuth 連携',
      manual_twitch_oauth_s1: '<strong>Twitch Developer Console</strong> を開き、<code>Register Your Application</code> をクリックします。',
      manual_twitch_oauth_s2: 'アプリ名（例: <code>Ume Studio Bot</code>）を入力し、下の <strong>OAuth Redirect URL</strong> を正確に貼り付けます。',
      manual_twitch_oauth_s3: '発行された <strong>Client ID</strong> を <code>.env</code> の <code>TWITCH_CLIENT_ID</code> に保存し、サーバーを再起動します。',
      manual_twitch_oauth_s4: 'ここに戻り <strong>Twitch ログイン準備</strong> を押して、ボット用アカウントで認証します。',
      manual_twitch_oauth_link: 'Twitch Developer Console を開く ↗',
      manual_twitch_oauth_tip: 'Client Secret や <code>.secrets/</code> フォルダの中身は絶対に OBS の配信画面に映さないでね！',
      manual_twitch_channel_title: 'ヴィヴィの手帳 · チャンネル設定',
      manual_twitch_channel_heading: '対象チャンネルと安全フィルターの設定',
      manual_twitch_channel_s1: '<code>@</code> なしの小文字で <strong>チャンネルのログイン名</strong>（例: <code>ume_studio_live</code>）を入力します。',
      manual_twitch_channel_s2: 'スパム対策として <strong>NGワード</strong> をカンマ区切りで登録します。',
      manual_twitch_channel_s3: '<strong>LIVE</strong> にする前に、必ず <strong>Dry-run</strong> または <strong>オフライン試運転</strong> で応答を確認してください。',
      manual_twitch_channel_tip: 'LIVE モードを使うときは、他チャンネルへの誤送信を防ぐため Twitch の Shared Chat をオフにしてね！',
      manual_va_title: 'ヴィヴィの手帳 · Virtual Audience',
      manual_va_heading: 'Virtual Audience (3 AI) の設定ガイド',
      manual_va_s1: '<strong>アカウント (3)</strong> タブで各スロットの OAuth を連携します（Dry-run のみなら未連携でもOK）。',
      manual_va_s2: '<strong>キャラ & チャンネル</strong> タブで対象チャンネルと3体の性格を調整します。',
      manual_va_s3: '<strong>ペース & コスト</strong> タブで上限メッセージ数と最大時間を設定し、GPU コストを管理します。',
      manual_va_tip: 'ワーカーはブラウザと独立して動きます。タブを閉じても止まらないので、配信終了時は Stop を押してね！'
    },

    en: {
      theme_light: 'LIGHT',
      theme_dark: 'DARK',
      nav_open_studio: 'Open Studio →',
      nav_open_landing: 'Landing Page →',
      gpu_unknown: 'GPU unchecked',
      gpu_ready: 'GPU ready',
      gpu_waking: 'Waking GPU…',
      gpu_unavailable: 'GPU unavailable',
      // Landing
      land_title: 'Welcome back to your studio. Vivi is always here.',
      land_desc_after: 'brings assistant <strong>Vivi</strong> into a cozy little local studio styled in soothing Pastel OS, running right on your machine.',
      land_try_vivi: 'Call Vivi',
      land_sample_meta: 'Sample {n} / {total} · Local preview',
      land_vivi_thinking: 'Vivi is thinking…',
      land_f1_title: 'Assistant Vivi',
      land_f1_desc: 'Stream chat & coding help directly from Gemma 4 31B on Modal with clean Markdown rendering, tunable inference parameters, and custom System Prompts.',
      land_f2_title: '3 Interactive AIs',
      land_f2_desc: 'Simulate 3 distinct AI viewers bantering to keep quiet streams lively, powered by an independent worker with cues and safe dry-run mode.',
      land_f3_title: 'Live Channel Assistant',
      land_f3_desc: 'Connect via Twitch OAuth with command/@mention triggers, smart cooldowns, blocklist filtering, and offline preview before going live.',
      land_strip_title: 'ARCHITECTURE & VIBE',
      skyline_label: 'Background FX',
      // Studio Sidebar & Hero
      ws_chatbot: 'AI Chatbot',
      ws_advanced: 'Advanced · Livestream',
      ws_va: 'Virtual Audience',
      ws_twitch: 'Twitch Bot',
      hero_replay: 'Replay',
      hero_stop: 'Pause',
      hero_resume: 'Resume',
      hero_h1: 'Vivi is ready for action! ✿',
      hero_sub: 'EXPLORE UME STUDIO',
      chat_label: 'Message',
      chat_placeholder: 'Type your question or idea here',
      chat_send: 'Send message',
      chat_stop: 'Stop streaming',
      chat_new: '＋ New conversation',
      chat_params: 'Inference parameters',
      chat_sysprompt: 'System prompt',
      chat_wake_gpu: 'Check / Wake GPU',
      chat_turns: '{n} turns · local session',
      hero_desc_chatbot: 'Chat with Vivi in real time with streaming replies. Customize System Prompt and inference parameters anytime.',
      hero_desc_va: 'Orchestrate 3 AI viewers on Twitch with individual personas, channel context, and pacing.',
      hero_desc_twitch: 'Connect a Twitch bot account to reply to viewers. Test responses offline before going live.',
      chat_status_connecting: 'Connecting to model…',
      chat_status_streaming: 'Receiving reply…',
      chat_status_done: 'Reply received.',
      chat_status_stopped: 'Stopped; incomplete turn was not saved.',
      vivi_greet: 'What feature are we crafting today? (✿ ˶ˆ꒳ˆ˵ )',
      // Virtual Audience
      va_cue_label: 'What just happened',
      va_cue_send: 'Send',
      va_cue_note: 'Context for the next turn. Worker runs independently; closing this page does not stop it.',
      va_tab_accounts: 'Accounts (3)',
      va_tab_personas: 'Personas & Channel',
      va_tab_cost: 'Pacing & Cost',
      va_save: 'Save config',
      va_save_note: 'Save writes dry-run. Start also applies unsaved edits.',
      // Twitch Bot
      tw_title: 'Twitch Channel Assistant',
      tw_refresh: 'Refresh status',
      tw_stop: 'Stop bot',
      tw_sec1: '1 / Bot account OAuth',
      tw_sec2: '2 / Channel, persona & limits',
      tw_sec3: '3 / Offline preview test',
      tw_connect: 'Prepare Twitch login',
      tw_revoke: 'Revoke / Clear local token',
      tw_oauth_link: 'Open Twitch to sign in',
      tw_question: 'Test question',
      tw_preview_btn: 'Run offline preview',
      tw_live_ack: 'I allow public chat replies and GPU usage when dry-run is off.',
      tw_start: 'Start bot',
      tw_disclaimer: 'Blocklist only reduces risk. LIVE requires Shared Chat off and may incur GPU costs.',
      // Vivi Guided Tour
      tour_btn: '✿ Guide',
      tour_step_badge: 'VIVI GUIDE · STEP {n}/{total}',
      tour_prev: '← Back',
      tour_next: 'Next →',
      tour_finish: 'Finish ✿',
      tour_skip: 'Skip',
      tour_poke_1: 'Hehe, eyes on the guide! Let Vivi show you around~ (✿ ˵ •̀ ᴗ - ˵ ) ✧',
      tour_poke_2: 'Hey, no poking Vivi’s cheeks while I’m on tour duty~',
      tour_poke_3: 'Ticklish! Hit Next to see the really cool stuff!',
      // Landing Tour Steps
      tour_land_1_title: 'Welcome to Ume Studio!',
      tour_land_1_desc: 'This is the <strong>Vivi Preview</strong> — click <code>Call Vivi</code> to try local sample conversations without waking any GPU.',
      tour_land_2_title: 'Language & Light / Dark Theme',
      tour_land_2_desc: 'Switch seamlessly between <strong>VI · JP · EN</strong> or toggle <strong>Midnight Dark</strong>. Your preference persists across reloads.',
      tour_land_3_title: 'Three Core Pillars',
      tour_land_3_desc: 'Includes <strong>AI Chatbot (Vivi)</strong>, <strong>Virtual Audience (3 AIs)</strong> for lively streams, and a dedicated <strong>Twitch Bot</strong>.',
      tour_land_4_title: 'Ready to Enter the Studio',
      tour_land_4_desc: 'Click <code>Open Studio →</code> anytime to start chatting with Vivi or configure your livestream assistants!',
      // Studio Tour Steps (10 compact steps)
      tour_studio_1_title: 'Workspace Sidebar',
      tour_studio_1_desc: 'Switch between <strong>AI Chatbot</strong> and <strong>Advanced · Livestream</strong> tools (Virtual Audience & Twitch Bot).',
      tour_studio_2_title: 'Inference Parameters & System Prompt',
      tour_studio_2_desc: 'Expand sidebar controls to tune <strong>Temperature, Top-P, Max Tokens</strong> and customize Vivi’s <strong>System Prompt</strong>.',
      tour_studio_3_title: 'Modal GPU Status',
      tour_studio_3_desc: 'Opening the page never wakes the GPU. Modal only spins up when you send a message or trigger a check.',
      tour_studio_4_title: 'Chat Feed & Quick Suggestions',
      tour_studio_4_desc: 'Pick a quick prompt or watch streaming Markdown replies with <strong>Vivi’s</strong> live emotional reactions.',
      tour_studio_5_title: 'Message Input & Send / Stop',
      tour_studio_5_desc: 'Type your question or code here and click <code>Send</code>. You can click <code>Stop streaming</code> anytime.',
      tour_studio_6_title: 'Virtual Audience · Live Log & Cues',
      tour_studio_6_desc: 'Watch the 3 AI viewers banter and send a <strong>Context Cue</strong> to steer their next turn.',
      tour_studio_7_title: 'Control Deck · Accounts (3) & OAuth',
      tour_studio_7_desc: 'Connect OAuth for each bot slot when posting live to Twitch, or leave blank for safe <strong>Dry-run</strong> testing.',
      tour_studio_8_title: 'Control Deck · Personas, Channel & Cost',
      tour_studio_8_desc: 'Switch to <strong>Personas & Channel</strong> or <strong>Pacing & Cost</strong> to customize the 3 AIs and cap session usage.',
      tour_studio_9_title: 'Twitch Bot · OAuth & Vivi’s Handbook',
      tour_studio_9_desc: 'Click <code>✿ How to get</code> beside the header to open <strong>Vivi’s Handbook</strong> with step-by-step Client ID & OAuth instructions.',
      tour_studio_10_title: 'Twitch Bot · Config & Launch',
      tour_studio_10_desc: 'Set your channel, blocklist, test offline preview, and click <code>Start bot</code> when ready to go live!',
      // Virtual Audience & Twitch Bot dynamic i18n
      va_cue_label: 'What just happened (Cue)',
      va_cue_send: 'Send',
      va_cue_hint: 'Context for the next turn. Worker runs independently; closing the page does not stop it.',
      va_tab_accounts: 'Accounts (3)',
      va_tab_personas: 'Personas & Channel',
      va_tab_cost: 'Pacing & Cost',
      va_save_btn: 'Save config',
      va_save_hint: 'Save stores dry-run config. Start includes unsaved changes.',
      va_empty_feed: 'No local messages yet.',
      va_saved_msg: 'Saved dry-run configuration.',
      va_msgs_unit: 'msgs',
      va_min_unit: 'min',
      va_processing: 'Processing turn',
      va_next_turn: 'Next turn',
      va_resting: 'Resting',
      va_connect_oauth: 'Connect OAuth',
      va_disconnect_oauth: 'Disconnect',
      va_refresh_accounts: 'Refresh accounts',
      va_offline_note: 'Offline by default (no GPU or Twitch posts). LIVE requires Shared Chat off.',
      va_char_n: 'Character {n}',
      va_f_enable: 'Enable character',
      va_f_name: 'Display name',
      va_f_color: 'Name color',
      va_f_persona: 'Personality',
      va_f_weight: 'Speak weight',
      va_f_blocked: 'Blocked terms',
      va_f_bmin: 'Min burst msgs',
      va_f_bmax: 'Max burst msgs',
      va_f_imin: 'Min interval (s)',
      va_f_imax: 'Max interval (s)',
      va_f_rmin: 'Min rest (min)',
      va_f_rmax: 'Max rest (min)',
      va_f_maxmsg: 'Max msgs / session',
      va_f_maxmin: 'Max minutes / session',
      va_f_listen: 'Listen to Twitch chat in dry-run',
      va_f_live: 'Enable Live Mode (post & use GPU)',
      tw_m_mode: 'Mode',
      tw_m_account: 'Account',
      tw_not_connected: 'Not connected',
      tw_not_logged_in: 'Not logged in',
      tw_worker_idle: 'Worker stopped.',
      tw_f_channel: 'Twitch channel name',
      tw_f_cmd: 'Bot command',
      tw_f_persona: 'Assistant persona',
      tw_f_faq: 'Channel info / FAQ',
      tw_f_mention: 'Allow @mention',
      tw_f_dryrun: 'Dry-run mode',
      tw_f_blocked: 'Blocked terms',
      tw_f_gcd: 'Channel cooldown (s)',
      tw_f_ucd: 'User cooldown (s)',
      tw_f_maxh: 'Max / hour',
      tw_f_maxs: 'Max / session',
      tw_save_btn: 'Save Twitch config',
      tw_save_hint: 'Saved config applies on next run. Queue limit 3 req / 90s, max 450 chars per reply.',
      // VIVI_MANUAL
      manual_btn_how: '✿ How to get',
      manual_btn_detail: '✿ Details',
      manual_copy: 'Copy',
      manual_copied: 'Copied!',
      manual_close: 'Close',
      manual_twitch_oauth_title: 'Vivi’s Handbook · Twitch OAuth',
      manual_twitch_oauth_heading: 'Getting Client ID & Connecting Twitch OAuth',
      manual_twitch_oauth_s1: 'Open the <strong>Twitch Developer Console</strong> and click <code>Register Your Application</code>.',
      manual_twitch_oauth_s2: 'Name your app (e.g. <code>Ume Studio Bot</code>) and paste the exact <strong>OAuth Redirect URL</strong> below.',
      manual_twitch_oauth_s3: 'Copy the <strong>Client ID</strong> into <code>.env</code> as <code>TWITCH_CLIENT_ID</code>, save, and restart the server.',
      manual_twitch_oauth_s4: 'Return here, click <strong>Prepare Twitch login</strong>, and authorize with your Bot account.',
      manual_twitch_oauth_link: 'Open Twitch Developer Console ↗',
      manual_twitch_oauth_tip: 'Never show your Client Secret or files inside <code>.secrets/</code> on your OBS livestream screen!',
      manual_twitch_channel_title: 'Vivi’s Handbook · Channel & Safety',
      manual_twitch_channel_heading: 'Target Channel & Safety Blocklist',
      manual_twitch_channel_s1: 'Enter your lowercase <strong>channel login name</strong> without <code>@</code> (e.g. <code>ume_studio_live</code>).',
      manual_twitch_channel_s2: 'Add sensitive words to the <strong>Blocklist</strong> (comma-separated) so the bot ignores spam.',
      manual_twitch_channel_s3: 'Always test with <strong>Dry-run</strong> or <strong>Offline preview</strong> before enabling <strong>LIVE</strong>.',
      manual_twitch_channel_tip: 'Before going LIVE, turn off Shared Chat on Twitch so the bot never replies into another channel!',
      manual_va_title: 'Vivi’s Handbook · Virtual Audience',
      manual_va_heading: 'Setting up Virtual Audience (3 AIs)',
      manual_va_s1: 'In <strong>Accounts (3)</strong>, connect OAuth for each bot slot if posting live (optional for Dry-run).',
      manual_va_s2: 'Use <strong>Personas & Channel</strong> to set the target channel and customize the 3 AI personalities.',
      manual_va_s3: 'Use <strong>Pacing & Cost</strong> to cap messages per session and max duration to control GPU cost.',
      manual_va_tip: 'The worker runs independently of the browser — closing the tab won’t stop the 3 AIs, so click Stop when your stream ends!'
    }
  };

  let current = 'vi';
  try {
    const saved = localStorage.getItem('ui_lang');
    if (saved && DICT[saved]) current = saved;
  } catch {}
  document.documentElement.lang = current;

  const isDefaultPrompt = text => {
    const t = String(text || '').trim();
    return Object.values(SYSTEM_PROMPTS).some(p => p.trim() === t);
  };

  const BACKEND_STATUS_MAP = {
    'Worker đã dừng; không tự khởi động lại.': {
      ja: 'ワーカーは停止中です（自動再起動しません）。',
      en: 'Worker stopped; will not auto-restart.',
    },
    'Worker đã dừng.': {
      ja: 'ワーカーは停止中です。',
      en: 'Worker stopped.',
    },
    'Worker đã dừng do lỗi; xem mã lỗi an toàn.': {
      ja: 'エラーによりワーカーが停止しました。ログを確認してください。',
      en: 'Worker stopped due to an error; check safe error code.',
    },
    'Trạng thái local không hợp lệ; worker chưa chạy.': {
      ja: 'ローカル状態が無効です。ワーカーは停止中です。',
      en: 'Invalid local state; worker is not running.',
    },
    'Đang kết nối Twitch.': {
      ja: 'Twitch へ接続中…',
      en: 'Connecting to Twitch…',
    },
    'Đang nghe chat Twitch.': {
      ja: 'Twitch チャットを監視中。',
      en: 'Listening to Twitch chat.',
    },
    'Đang kết nối lại Twitch.': {
      ja: 'Twitch へ再接続中…',
      en: 'Reconnecting to Twitch…',
    },
    'Đang dừng; chờ request hiện tại kết thúc.': {
      ja: '停止中… 現在のリクエスト完了を待っています。',
      en: 'Stopping; waiting for current request to finish.',
    },
    'Đang dừng; chờ lời gọi hiện tại kết thúc.': {
      ja: '停止中… 現在の処理完了を待っています。',
      en: 'Stopping; waiting for current call to finish.',
    },
    'Twitch đã thu hồi quyền; cần đăng nhập lại.': {
      ja: 'Twitch の認証が取り消されました。再ログインが必要です。',
      en: 'Twitch revoked authorization; please sign in again.',
    },
    'Chưa đăng nhập Twitch.': {
      ja: 'Twitch 未ログイン。',
      en: 'Not signed in to Twitch.',
    },
    'Chưa kết nối tài khoản cho slot.': {
      ja: 'スロットのアカウント未連携。',
      en: 'No account connected for this slot.',
    },
  };

  const I18n = {
    get lang() { return current; },
    SYSTEM_PROMPTS,
    translateStatus(msg) {
      if (!msg || current === 'vi') return msg;
      const hit = BACKEND_STATUS_MAP[String(msg).trim()];
      return (hit && hit[current]) || msg;
    },
    t(key, vars) {
      let s = (DICT[current] && DICT[current][key]) || DICT.vi[key] || key;
      if (vars) for (const [k, v] of Object.entries(vars)) s = s.replaceAll('{' + k + '}', String(v));
      return s;
    },
    set(lang) {
      if (!DICT[lang]) return;
      current = lang;
      document.documentElement.lang = lang;
      try { localStorage.setItem('ui_lang', lang); } catch {}
      // Swap default System Prompt only if user hasn't customized it
      if (window.AppState?.chat && isDefaultPrompt(window.AppState.chat.system_prompt)) {
        window.State?.set('chat.system_prompt', SYSTEM_PROMPTS[lang]);
      }
      this.apply();
      document.dispatchEvent(new CustomEvent('langchange', { detail: lang }));
    },
    apply(root = document) {
      for (const el of root.querySelectorAll('[data-i18n]')) {
        const key = el.getAttribute('data-i18n');
        const val = this.t(key);
        if (el.hasAttribute('data-i18n-html')) el.innerHTML = val;
        else el.textContent = val;
      }
      for (const el of root.querySelectorAll('[data-i18n-placeholder]')) {
        el.setAttribute('placeholder', this.t(el.getAttribute('data-i18n-placeholder')));
      }
      for (const el of root.querySelectorAll('[data-i18n-title]')) {
        el.setAttribute('title', this.t(el.getAttribute('data-i18n-title')));
      }
      // Update skyline toggle text if mounted
      const sky = document.querySelector('.skyline-control');
      if (sky && sky.lastChild && sky.lastChild.nodeType === 3) {
        sky.lastChild.nodeValue = this.t('skyline_label');
      }
      // Sync lang-switch active buttons
      for (const b of document.querySelectorAll('.lang-switch button[data-lang]')) {
        b.setAttribute('aria-pressed', String(b.dataset.lang === current));
      }
      window.SakugaUI?.syncPairs?.();
    }
  };

  window.I18n = I18n;
  document.addEventListener('DOMContentLoaded', () => {
    for (const b of document.querySelectorAll('.lang-switch button[data-lang]')) {
      b.addEventListener('click', () => I18n.set(b.dataset.lang));
    }
    I18n.apply();
  });
})();
