'use strict';
/* Emotion Tag -> Frontend Kaomoji & Auto-Avatar dictionary + code-safe streaming parser.
 * Keeps model output clean ([vui], [gian], ...) in history while rendering flower kaomoji
 * and matching Vivi avatar in the UI without touching fenced/inline code blocks. */
(() => {
  const MAP = {
    vui:        { avatar: '/static/assets/vivi-happy.webp',    kaomoji: ['(✿ ˶ˆ꒳ˆ˵ )', '(✿ ˃ ᴗ ˂ )', '(✿ ✧ᴗ✧ )'] },
    ngai:       { avatar: '/static/assets/vivi-happy.webp',    kaomoji: ['૮꒰✿⸝⸝> ̫ <⸝⸝꒱ა', '(✿ ⸝⸝>﹏<⸝⸝ )', '(✿ ᴗ͈ˬᴗ͈)⁾⁾'] },
    tinhnghich: { avatar: '/static/assets/vivi-happy.webp',    kaomoji: ['(✿ ˵ •̀ ᴗ - ˵ ) ✧', '(✿ ￣︶￣ )↗'] },
    tutin:      { avatar: '/static/assets/vivi-idle.webp',     kaomoji: ['ദ്ദി(✿ ˉ͈̀꒳ˉ͈́ )✧', '(✿ ◡̀_◡́)ᕤ', '(✿ ˵ •̀ ᴗ •́˵)'] },
    suynghi:    { avatar: '/static/assets/vivi-thinking.webp', kaomoji: ['(✿ ˘•ω•˘ ).｡oO', '(✿ ˵ •̀ ᴗ •́˵)'] },
    ngacnhien:  { avatar: '/static/assets/vivi-panic.webp',    kaomoji: ['(✿ ˶°ㅁ°) !!', '(✿ ˶˃⤙˂˶)'] },
    gian:       { avatar: '/static/assets/vivi-angry.webp',    kaomoji: ['(✿ ｡•̀⤙•́｡ )', '(✿ ˵ •̀ ᴗ •́˵)'] },
    chongmat:   { avatar: '/static/assets/vivi-dizzy.webp',    kaomoji: ['(✿ @﹏@ )', '(✿ ˶˃⤙˂˶)'] },
    buon:       { avatar: '/static/assets/vivi-thinking.webp', kaomoji: ['(✿ •̯́ ^ •̯̀)', '(✿ っ´ω`c )', '(✿ ᵕ_ᵕ ) zzZ'] },
    chao:       { avatar: '/static/assets/vivi-idle.webp',     kaomoji: ['(✿ ˆ▽ˆ )ﾉｼ', '(✿ ˶ˆ꒳ˆ˵ )'] }
  };

  const ALIASES = {
    hoang: 'ngacnhien', hoanghot: 'ngacnhien', batngo: 'ngacnhien',
    doi: 'gian', tuc: 'gian',
    cuoi: 'vui', haohung: 'vui',
    boiroi: 'chongmat', covu: 'tutin',
    // English & Japanese aliases
    happy: 'vui', joy: 'vui', smile: 'vui', ureshii: 'vui', tanoshii: 'vui',
    shy: 'ngai', blush: 'ngai', tereru: 'ngai', hazukashii: 'ngai',
    tease: 'tinhnghich', playful: 'tinhnghich', wink: 'tinhnghich', itazura: 'tinhnghich',
    proud: 'tutin', confident: 'tutin', cheer: 'tutin', jishin: 'tutin',
    think: 'suynghi', thinking: 'suynghi', hmm: 'suynghi', kangaechu: 'suynghi',
    panic: 'ngacnhien', surprised: 'ngacnhien', shock: 'ngacnhien', bikkuri: 'ngacnhien',
    angry: 'gian', mad: 'gian', pout: 'gian', okoru: 'gian', punpun: 'gian',
    dizzy: 'chongmat', confused: 'chongmat', kurakura: 'chongmat',
    sad: 'buon', tired: 'buon', sleepy: 'buon', kanashii: 'buon',
    wave: 'chao', hello: 'chao', bye: 'chao', ohayo: 'chao', matane: 'chao'
  };

  const lastPick = Object.create(null);
  function normalize(raw) {
    const key = String(raw || '').trim().toLowerCase().replace(/[\s_-]+/g, '');
    const canonical = ALIASES[key] || key;
    return MAP[canonical] ? canonical : null;
  }

  function pickKaomoji(tag) {
    const pool = MAP[tag].kaomoji;
    if (pool.length === 1) return pool[0];
    const prev = lastPick[tag];
    const choices = pool.filter(k => k !== prev);
    const chosen = choices[Math.floor(Math.random() * choices.length)];
    lastPick[tag] = chosen;
    return chosen;
  }

  // Splits text into alternating non-code and code segments (fenced ``` / ~~~ and inline `...`).
  const CODE_SEG = /(```[\s\S]*?(?:```|$)|~~~[\s\S]*?(?:~~~|$)|`[^`\n]+`)/g;
  const TAG_RE = /\[([a-zA-Z_-]{2,20})\]/g;
  const TRAILING_OPEN_TAG = /\[[a-zA-Z_-]{0,18}$/;

  function process(source, { streaming = false, lock = null } = {}) {
    const text = String(source ?? '');
    const state = lock || {};
    const parts = text.split(CODE_SEG);
    let out = '';

    for (let i = 0; i < parts.length; i++) {
      let seg = parts[i];
      if (!seg) continue;
      // Odd indices are matched code segments: never modify!
      if (i % 2 === 1) { out += seg; continue; }

      // Replace recognized emotion tags in non-code text
      seg = seg.replace(TAG_RE, (full, name) => {
        const tag = normalize(name);
        if (!tag) return full;
        if (!state.tag) {
          state.tag = tag;
          state.kaomoji = pickKaomoji(tag);
          state.avatar = MAP[tag].avatar || '/static/assets/vivi-idle.webp';
        }
        return state.tag === tag ? state.kaomoji : pickKaomoji(tag);
      });

      // While streaming, hide an incomplete trailing "[vu" on the final non-code segment
      if (streaming && i === parts.length - 1) {
        seg = seg.replace(TRAILING_OPEN_TAG, '');
      }
      out += seg;
    }

    return {
      text: out,
      tag: state.tag || null,
      kaomoji: state.kaomoji || null,
      avatar: state.avatar || '/static/assets/vivi-idle.webp',
      lock: state
    };
  }

  window.ViviEmotes = { MAP, ALIASES, normalize, process };
})();
