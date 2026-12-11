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
      land_title: 'Góc làm việc AI & đồng hành livestream của riêng bạn.',
      land_desc_after: 'kết hợp trợ lý <strong>Vivi</strong>, phòng chat giả lập 3 AI và bot Twitch trong một không gian Pastel OS dịu mắt, chạy gọn tại máy bạn.',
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
      hero_h1: 'Ý tưởng của bạn.<br>Không gian để xây.',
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
      tw_disclaimer: 'Blocklist chỉ giảm rủi ro. LIVE yêu cầu tắt Shared Chat và có thể phát sinh phí GPU.'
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
      land_title: 'あなただけの AI ワークスペース＆配信パートナー。',
      land_desc_after: 'は、アシスタント<strong>ヴィヴィ</strong>、3人のAIリスナー、Twitchボットをやさしい Pastel OS 空間にまとめたローカルスタジオです。',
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
      hero_h1: 'ひらめきを形に。<br>つくるための空間。',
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
      tw_disclaimer: 'NGワードはリスク軽減用です。LIVE 実行には Shared Chat オフが必要で GPU 料金が発生する場合があります。'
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
      land_title: 'Your personal AI workspace & livestream companion.',
      land_desc_after: 'brings assistant <strong>Vivi</strong>, a 3-AI virtual audience, and a Twitch bot together inside a cozy local Pastel OS workspace.',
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
      hero_h1: 'Your ideas.<br>Space to build.',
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
      tw_disclaimer: 'Blocklist only reduces risk. LIVE requires Shared Chat off and may incur GPU costs.'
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

  const I18n = {
    get lang() { return current; },
    SYSTEM_PROMPTS,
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
