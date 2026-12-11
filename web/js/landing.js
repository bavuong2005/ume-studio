'use strict';
(() => {
  const reduce = matchMedia('(prefers-reduced-motion: reduce)');

  function syncTheme(theme) {
    theme = theme === 'dark' ? 'dark' : 'light';
    document.documentElement.dataset.theme = theme;
    try { localStorage.setItem('ui_theme', theme); } catch { }
    const toggle = document.querySelector('#theme-toggle');
    if (toggle && toggle.checked !== (theme === 'dark')) toggle.checked = theme === 'dark';
    document.dispatchEvent(new CustomEvent('themechange', { detail: theme }));
    syncMotion();
  }

  function syncMotion() {
    const fx = window.SakugaFX;
    if (!fx) return;
    const css = getComputedStyle(document.documentElement);
    const line = css.getPropertyValue('--sk-btn-line').trim();
    const fill = css.getPropertyValue('--sk-card').trim();
    Object.assign(fx.P, {
      fill,
      shade: css.getPropertyValue('--sk-soft').trim(),
      line,
      accent: css.getPropertyValue('--sk-acc').trim(),
      ink: css.getPropertyValue('--sk-ink').trim(),
      sfx: [line, fill]
    });
    fx.paused = document.hidden || reduce.matches;
    document.documentElement.dataset.reduced = reduce.matches ? 'true' : 'false';
  }

  const SAMPLES_I18N = {
    vi: [
      { user: 'Vivi ơi, viết giúp mình hàm debounce gọn bằng JS nhé!', parts: ['Dễ ợt luôn (✿ ˶ˆ꒳ˆ˵ ) Dùng ', { strong: 'setTimeout' }, ' kết hợp ', { code: 'clearTimeout(id)' }, ' để gom sự kiện gõ nhanh, giữ UI mượt 60fps nhé! ദ്ദി(✿ ˉ͈̀꒳ˉ͈́ )✧'] },
      { user: 'Kênh stream nay hơi vắng, bật gì cho vui nhỉ?', parts: ['Bật ngay ', { strong: 'Virtual Audience (3 AI)' }, ' đi bạn! 3 nhân vật sẽ tự tung hứng ở chế độ ', { code: 'dry-run' }, ' hoặc lên sóng thật, giữ nhịp phòng chat siêu vui (✿ ˶ˆ꒳ˆ˵ )'] },
      { user: 'Twitch Bot có sợ bị spam lệnh không Vivi?', parts: ['Yên tâm nha ദ്ദി(✿ ˉ͈̀꒳ˉ͈́ )✧ Bot có ', { strong: 'cooldown toàn kênh + từng người' }, ', lọc từ cấm và hỗ trợ ', { code: '@mention' }, ' lẫn test offline trước khi bật LIVE!'] }
    ],
    ja: [
      { user: 'ヴィヴィ、JSでシンプルな debounce 関数を書いてくれる？', parts: ['おまかせっ (✿ ˶ˆ꒳ˆ˵ ) ', { strong: 'setTimeout' }, ' と ', { code: 'clearTimeout(id)' }, ' を組み合わせれば、高速入力も60fpsでサクサク動くよ！ ദ്ദി(✿ ˉ͈̀꒳ˉ͈́ )✧'] },
      { user: '今日の配信ちょっと静かかも…何か盛り上げる機能ある？', parts: [{ strong: 'Virtual Audience (3 AI)' }, ' をオンにしてみて！3人のAIリスナーが ', { code: 'dry-run' }, ' でも本番でも楽しく掛け合いしてくれるよ (✿ ˶ˆ꒳ˆ˵ )'] },
      { user: 'Twitchボットってコマンド連打されても大丈夫？', parts: ['あんしんしてね ദ്ദി(✿ ˉ͈̀꒳ˉ͈́ )✧ ', { strong: 'チャンネル＆ユーザー別クールダウン' }, '、NGワード対策、', { code: '@mention' }, ' とオフライン試運転まで揃ってるよ！'] }
    ],
    en: [
      { user: 'Hey Vivi, can you write a clean JS debounce helper?', parts: ['Super easy! (✿ ˶ˆ꒳ˆ˵ ) Combine ', { strong: 'setTimeout' }, ' with ', { code: 'clearTimeout(id)' }, ' to batch rapid input and keep your UI silky at 60fps! ദ്ദി(✿ ˉ͈̀꒳ˉ͈́ )✧'] },
      { user: 'Stream chat is a bit quiet tonight—what should I turn on?', parts: ['Fire up ', { strong: 'Virtual Audience (3 AI)' }, '! Three AI personas will banter in ', { code: 'dry-run' }, ' or live mode to keep the vibe lively (✿ ˶ˆ꒳ˆ˵ )'] },
      { user: 'Will the Twitch Bot get spammed with commands?', parts: ['No worries! ദ്ദി(✿ ˉ͈̀꒳ˉ͈́ )✧ It has ', { strong: 'global + per-user cooldowns' }, ', a blocklist, ', { code: '@mention' }, ' triggers, and offline preview before going LIVE!'] }
    ]
  };
  const getSamples = () => SAMPLES_I18N[window.I18n?.lang] || SAMPLES_I18N.vi;

  let sampleIdx = 0;
  let thinkTimer = 0;

  function renderSample(idx, thinking = false) {
    const feed = document.querySelector('#vivi-preview-feed');
    const counter = document.querySelector('#vivi-sample-index');
    if (!feed) return;
    const list = getSamples(); const item = list[idx % list.length];
    feed.replaceChildren();

    const userBox = document.createElement('div');
    userBox.className = 'vivi-msg vivi-preview-row';
    const uAv = document.createElement('span');
    uAv.className = 'vivi-avatar vivi-avatar--lg';
    const uImg = document.createElement('img');
    uImg.src = '/static/assets/user-npc.webp';
    uImg.alt = 'YOU';
    uImg.width = 50;
    uImg.height = 50;
    uAv.append(uImg);
    const uCol = document.createElement('div');
    const userRole = document.createElement('span');
    userRole.className = 'vivi-msg-role';
    userRole.textContent = 'YOU';
    const userP = document.createElement('p');
    userP.textContent = item.user;
    uCol.append(userRole, userP);
    userBox.append(uAv, uCol);

    const botBox = document.createElement('div');
    botBox.className = 'vivi-msg vivi-preview-row';
    const av = document.createElement('span');
    av.className = thinking ? 'vivi-avatar vivi-avatar--lg is-thinking' : 'vivi-avatar vivi-avatar--lg';
    const img = document.createElement('img');
    img.src = thinking ? '/static/assets/vivi-thinking.webp' : '/static/assets/vivi-idle.webp';
    img.alt = 'Vivi';
    img.width = 50;
    img.height = 50;
    av.append(img);

    const col = document.createElement('div');
    const botRole = document.createElement('span');
    botRole.className = 'vivi-msg-role';
    botRole.textContent = 'VIVI';
    const botP = document.createElement('p');
    if (thinking) {
      botP.textContent = window.I18n ? window.I18n.t('land_vivi_thinking') : 'Vivi đang nghĩ câu trả lời…';
    } else {
      for (const part of item.parts) {
        if (typeof part === 'string') {
          botP.append(document.createTextNode(part));
        } else if (part.strong) {
          const s = document.createElement('strong');
          s.textContent = part.strong;
          botP.append(s);
        } else if (part.code) {
          const c = document.createElement('code');
          c.textContent = part.code;
          botP.append(c);
        }
      }
    }
    col.append(botRole, botP);
    botBox.append(av, col);

    feed.append(userBox, botBox);
    if (counter) counter.textContent = window.I18n ? window.I18n.t('land_sample_meta', { n: (idx % list.length) + 1, total: list.length }) : `Mẫu ${(idx % list.length) + 1} / ${list.length} · Local preview`;
  }

  document.addEventListener('DOMContentLoaded', () => {
    syncTheme(document.documentElement.dataset.theme);

    const toggle = document.querySelector('#theme-toggle');
    if (toggle) {
      toggle.addEventListener('change', e => syncTheme(e.currentTarget.checked ? 'dark' : 'light'));
    }

    if (!reduce.matches) {
      try {
        if (sessionStorage.getItem('ume_transition') === 'to-landing') {
          sessionStorage.removeItem('ume_transition');
          const ease = 'cubic-bezier(.22,1,.36,1)';
          document.querySelector('.landing-hero')?.animate([{ transform: 'translateY(-90px)', opacity: 0 }, { transform: 'none', opacity: 1 }], { duration: 500, easing: ease, fill: 'backwards' });
          const cardDirs = ['translate(-90px, 60px)', 'translate(0, 90px)', 'translate(90px, 60px)'];
          document.querySelectorAll('.feature-card').forEach((card, i) => {
            card.animate([{ transform: cardDirs[i] || 'translateY(80px)', opacity: 0 }, { transform: 'none', opacity: 1 }], { duration: 520, delay: 70 + i * 60, easing: ease, fill: 'backwards' });
          });
          document.querySelector('.landing-strip')?.animate([{ transform: 'translateY(80px)', opacity: 0 }, { transform: 'none', opacity: 1 }], { duration: 500, delay: 220, easing: ease, fill: 'backwards' });
          document.querySelector('footer.landing-taskbar')?.animate([{ transform: 'translateY(48px)', opacity: 0 }, { transform: 'none', opacity: 1 }], { duration: 420, delay: 120, easing: ease, fill: 'backwards' });
        }
      } catch {}
    }

    function goStudio(e) {
      if (e) e.preventDefault();
      if (reduce.matches) { window.location.href = '/studio'; return; }
      try { sessionStorage.setItem('ume_transition', 'to-studio'); } catch {}
      for (const el of document.querySelectorAll('main.landing-main, footer.landing-taskbar')) {
        el.animate([{ transform: 'translateX(0)', opacity: 1 }, { transform: 'translateX(-120px)', opacity: 0 }], { duration: 280, easing: 'cubic-bezier(.4,0,1,1)', fill: 'forwards' });
      }
      setTimeout(() => { window.location.href = '/studio'; }, 270);
    }

    for (const btn of document.querySelectorAll('sakuga-button[data-nav="/studio"], a.landing-kbd-link')) {
      btn.addEventListener('click', goStudio);
    }

    for (const btn of document.querySelectorAll('sakuga-button[data-scroll]')) {
      btn.addEventListener('click', () => {
        const sel = btn.dataset.scroll;
        const el = document.querySelector(sel);
        if (el) el.scrollIntoView({ behavior: reduce.matches ? 'auto' : 'smooth' });
      });
    }

    renderSample(sampleIdx);
    const tryBtn = document.querySelector('#try-vivi');
    if (tryBtn) {
      tryBtn.addEventListener('click', () => {
        clearTimeout(thinkTimer);
        sampleIdx = (sampleIdx + 1) % getSamples().length;
        if (reduce.matches) {
          renderSample(sampleIdx, false);
          tryBtn.done?.();
          return;
        }
        renderSample(sampleIdx, true);
        thinkTimer = setTimeout(() => {
          renderSample(sampleIdx, false);
          tryBtn.done?.();
        }, 300);
      });
    }

    document.addEventListener('visibilitychange', syncMotion);
    document.addEventListener('langchange', () => renderSample(sampleIdx, false));
    reduce.addEventListener('change', syncMotion);
    window.landingReady = true;
  });
})();
