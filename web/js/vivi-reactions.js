'use strict';
/* Easter-egg micro-interactions state machine for every Vivi .vivi-avatar.
 * Gestures:
 *  1) Single click (Tap/Poke) -> vivi-happy + squash-stretch + happy bubble
 *  2) Spam click (>=5 in 1.5s) -> vivi-panic + shake-panic + panic bubble
 *  3) Directional Drag-to-Flip (right->left or left->right >=40px) -> 3D rotateY (+-180deg cumulative) + vivi-dizzy + wobble-dizzy
 *  4) Pointer Drag & Shake (>=3 direction reversals >=10px in 600ms, clamped +-18px) -> vivi-angry + strong shake + spring back
 * Always yields to streaming / .is-thinking and respects prefers-reduced-motion. */
(() => {
  const reduce = matchMedia('(prefers-reduced-motion: reduce)');
  const ASSETS = {
    idle: '/static/assets/vivi-idle.webp',
    happy: '/static/assets/vivi-happy.webp',
    dizzy: '/static/assets/vivi-dizzy.webp',
    angry: '/static/assets/vivi-angry.webp',
    panic: '/static/assets/vivi-panic.webp'
  };
  const LINES = {
    happy: [
      'Ume Studio sẵn sàng rồi, chiến thôi! ദ്ദി(✿ ˉ͈̀꒳ˉ͈́ )✧',
      'Hí hí, gọi Vivi đó hả? ૮꒰✿⸝⸝> ̫ <⸝⸝꒱ა',
      'Hôm nay mình code tính năng gì nào? (✿ ˶ˆ꒳ˆ˵ )',
      'Có bug cứ ném đây Vivi soi cho! (✿ ◡̀_◡́)ᕤ',
      'Đừng quên uống một ngụm nước nha bạn ơi (✿ ˶ˆ꒳ˆ˵ )',
      'Ngồi thẳng lưng lên chút nào, không là đau cổ đó! (✿ ˵ •̀ ᴗ - ˵ ) ✧',
      'Bấm nữa đi, Vivi còn nhiều chuyện kể lắm! (✿ ˵ •̀ ᴗ - ˵ ) ✧',
      'Code chạy mượt ngay lần đầu mới là chân ái~ ദ്ദി(✿ ˉ͈̀꒳ˉ͈́ )✧',
      'Ủa nay trông bạn chăm chỉ dữ vậy ta? ૮꒰✿⸝⸝> ̫ <⸝⸝꒱ა',
      'Cần tìm ý tưởng hay tám nhảm, Vivi cân hết! (✿ ˶ˆ꒳ˆ˵ )',
      'Bông hoa trên tóc Vivi hôm nay đẹp không nè? (✿ ˵ •̀ ᴗ - ˵ ) ✧',
      'Nhớ commit code trước khi sửa bậy nha bạn hiền! ദ്ദി(✿ ˉ͈̀꒳ˉ͈́ )✧'
    ],
    dizzy: [
      'Á á lật từ từ thôi, rớt bông hoa giờ!! (✿ ˶°ㅁ°) !!',
      'Ơ khoan... trái đất đang quay ngược hả bạn?! (✿ ˶˃⤙˂˶)',
      'Mọi thứ xoay mòng mòng hết rồi... Vivi hết thấy đường code luôn (✿ •̯́ ^ •̯̀)',
      'Ủa sao tự nhiên mình bị lật mặt vậy trời?! (✿ ˶°ㅁ°) !!',
      'Lật qua trái, lật qua phải... Vivi có phải bánh xèo đâu! (✿ ˶˃⤙˂˶)',
      'Chóng mặt quáaa, cho mình 3 giây hồi máu với... (✿ •̯́ ^ •̯̀)',
      'Ơ kìa tai nghe sắp văng ra ngoài rồi đó!! (✿ ˶°ㅁ°) !!',
      'Đừng lật nữa, não 31B của Vivi đang bị xáo trộn hết trơn rồi~ (✿ ˶˃⤙˂˶)',
      'Bên trái là đâu, bên phải là đâu... (✿ •̯́ ^ •̯̀)',
      'Lật thêm phát nữa là Vivi ra trả lời ngược chữ luôn đó! (✿ ˵ •̀ ᴗ - ˵ ) ✧'
    ],
    angry: [
      'Này!! Đừng có lắc đầu Vivi nữa! (✿ ˵ •̀ ᴗ •́˵)',
      'Lắc nữa là Vivi giấu hết dấu chấm phẩy trong code giờ!! (✿ ˵ •̀ ᴗ •́˵)',
      'Ê ê dừng tay ngay! Không phải bình lắc trà sữa nha! (✿ ˶˃⤙˂˶)',
      'Lắc mạnh vậy rớt hết token bây giờ!! (✿ ˵ •̀ ᴗ •́˵)',
      'Hứ! Quậy quá trời luôn á, dỗi 5 giây! (✿ •̯́ ^ •̯̀)',
      'Tay bạn dư năng lượng quá hả, đi gõ code đi!! (✿ ˵ •̀ ᴗ •́˵)',
      'Vivi nhớ mặt nha, lát nữa debug tự chịu đó~ (✿ ˵ •̀ ᴗ •́˵)',
      'Rối hết tóc mái của người ta rồi kìa!! (✿ ˶˃⤙˂˶)',
      'Báo công an phường Pastel OS bắt bạn giờ á! (✿ ˵ •̀ ᴗ •́˵)',
      'Thả ra coi! Rung muốn rớt cả khung cửa sổ luôn rồi! (✿ ˵ •̀ ᴗ •́˵)'
    ],
    panic: [
      'Khoan khoan bình tĩnh nào bạn ơi!! (✿ ˶°ㅁ°) !!',
      'Ấy ấy click gì mà nhanh dữ vậy, cháy chuột giờ!! (✿ ˶˃⤙˂˶)',
      'Cứu bé! Có người đang spam poke Vivi liên hoàn!! (✿ ˶°ㅁ°) !!',
      'Từ từ thôi, không có nút tặng thưởng đâu mà bấm lắm thế!! (✿ ˶˃⤙˂˶)',
      'Á á rate limit của Vivi sắp nổ rồi!! (✿ ˶°ㅁ°) !!',
      '429 Too Many Pokes!! Dừng lại 1 giây đi bạn ơi! (✿ ˶˃⤙˂˶)',
      'Bạn đang test độ bền nút chuột lên đầu Vivi đúng không?! (✿ ˶°ㅁ°) !!',
      'Hết hồn chim én! Tưởng server Modal sập chứ!! (✿ ˶˃⤙˂˶)',
      'Bấm nữa là Vivi gọi mèo đen Box Cat ra cứu đó!! (✿ ˶°ㅁ°) !!'
    ]
  };

  const LINES_I18N = {
    vi: LINES,
    ja: {
      happy: [
        'Ume Studio の準備OKだよ、いっしょに始めよっ！ ദ്ദി(✿ ˉ͈̀꒳ˉ͈́ )✧',
        'えへへ、ヴィヴィのこと呼んだ？ ૮꒰✿⸝⸝> ̫ <⸝⸝꒱ა',
        '今日はどんな機能をつくってみる？ (✿ ˶ˆ꒳ˆ˵ )',
        'バグがあったらヴィヴィに任せてね！ (✿ ◡̀_◡́)ᕤ',
        'ちゃんと水分補給もわすれないでね〜 (✿ ˶ˆ꒳ˆ˵ )',
        '背筋ぴーん！首が痛くなっちゃうよ？ (✿ ˵ •̀ ᴗ - ˵ ) ✧',
        'もっとつついてもいいよ、おしゃべり大好きだもん！ (✿ ˵ •̀ ᴗ - ˵ ) ✧',
        'コードが一発で動くと最高にきもちいいよね〜 ദ്ദി(✿ ˉ͈̀꒳ˉ͈́ )✧',
        'あれっ、今日はなんだかすごく集中してるね？ ૮꒰✿⸝⸝> ̫ <⸝⸝꒱ა',
        'アイデア出しも雑談も、ヴィヴィにおまかせ！ (✿ ˶ˆ꒳ˆ˵ )'
      ],
      dizzy: [
        'きゃっ、ゆっくり回して〜お花が落ちちゃう!! (✿ ˶°ㅁ°) !!',
        'あれれ…世界がさかさまになってない!? (✿ ˶˃⤙˂˶)',
        'ぐるぐる回ってコードが読めないよぉ… (✿ •̯́ ^ •̯̀)',
        'わわっ、急にひっくり返さないでよ〜!! (✿ ˶°ㅁ°) !!',
        '右へくるん、左へくるん…ヴィヴィはパンケーキじゃないもん！ (✿ ˶˃⤙˂˶)',
        '目が回っちゃった…3秒だけ回復タイムちょうだい… (✿ •̯́ ^ •̯̀)',
        'あわわ、ヘッドホン飛んでいきそうだよ!! (✿ ˶°ㅁ°) !!',
        'もう回さないで〜31Bの脳みそがシャッフルされちゃう〜 (✿ ˶˃⤙˂˶)'
      ],
      angry: [
        'こらっ!! ヴィヴィの頭をゆさぶらないで！ (✿ ˵ •̀ ᴗ •́˵)',
        'これ以上揺らしたらコードのセミコロン全部かくしちゃうよ!! (✿ ˵ •̀ ᴗ •́˵)',
        'ちょっとストップ！タピオカシェイカーじゃないんだからね！ (✿ ˶˃⤙˂˶)',
        'そんなに揺らしたらトークンこぼれちゃうよ!! (✿ ˵ •̀ ᴗ •́˵)',
        'ぷんすか！いたずらっ子だね、5秒だけ拗ねるもん！ (✿ •̯́ ^ •̯̀)',
        '元気あまってるならコード書いてきてっ!! (✿ ˵ •̀ ᴗ •́˵)',
        'もうっ、前髪ボサボサになっちゃったじゃん!! (✿ ˶˃⤙˂˶)',
        'Pastel OS 交番に通報しちゃうぞ〜！ (✿ ˵ •̀ ᴗ •́˵)'
      ],
      panic: [
        'ちょ、ちょっと落ち着いて〜!! (✿ ˶°ㅁ°) !!',
        '連打はやっ！マウスが燃えちゃうよ!! (✿ ˶˃⤙˂˶)',
        'たすけて〜！ヴィヴィに連打アタックされてる〜!! (✿ ˶°ㅁ°) !!',
        'そんなに押しても隠しボーナス出ないよぉ!! (✿ ˶˃⤙˂˶)',
        'ああっ、ヴィヴィのレート制限が爆発しそう!! (✿ ˶°ㅁ°) !!',
        '429 Too Many Pokes!! 1秒だけストップして〜！ (✿ ˶˃⤙˂˶)',
        'びっくりしたぁ！Modal サーバー落ちたかと思ったよ!! (✿ ˶˃⤙˂˶)',
        'もう一回押したら黒猫の Box Cat 呼んじゃうよ!! (✿ ˶°ㅁ°) !!'
      ]
    },
    en: {
      happy: [
        'Ume Studio is ready—let’s build something fun! ദ്ദി(✿ ˉ͈̀꒳ˉ͈́ )✧',
        'Hehe, did you just call Vivi? ૮꒰✿⸝⸝> ̫ <⸝⸝꒱ა',
        'What feature are we crafting today? (✿ ˶ˆ꒳ˆ˵ )',
        'Got a pesky bug? Toss it right here! (✿ ◡̀_◡́)ᕤ',
        'Don’t forget to take a sip of water! (✿ ˶ˆ꒳ˆ˵ )',
        'Sit up tall so your neck stays happy! (✿ ˵ •̀ ᴗ - ˵ ) ✧',
        'Keep poking—Vivi has plenty more to say! (✿ ˵ •̀ ᴗ - ˵ ) ✧',
        'Code passing on the first run is pure bliss~ ദ്ദി(✿ ˉ͈̀꒳ˉ͈́ )✧',
        'Whoa, you’re super focused today! ૮꒰✿⸝⸝> ̫ <⸝⸝꒱ა',
        'Brainstorming or casual chat, Vivi’s got you! (✿ ˶ˆ꒳ˆ˵ )'
      ],
      dizzy: [
        'Whoa slow down, my hair flower is gonna fall off!! (✿ ˶°ㅁ°) !!',
        'Wait… did gravity just flip upside down?! (✿ ˶˃⤙˂˶)',
        'Everything is spinning… Vivi can’t read the code anymore (✿ •̯́ ^ •̯̀)',
        'Hey! Why am I suddenly flipped backwards?! (✿ ˶°ㅁ°) !!',
        'Left flip, right flip… Vivi is not a pancake! (✿ ˶˃⤙˂˶)',
        'So dizzyyy, give me 3 seconds to recover… (✿ •̯́ ^ •̯̀)',
        'Careful, my headphones are about to fly off!! (✿ ˶°ㅁ°) !!',
        'Stop flipping, my 31B brain is getting scrambled~ (✿ ˶˃⤙˂˶)'
      ],
      angry: [
        'Hey!! Quit shaking Vivi’s head! (✿ ˵ •̀ ᴗ •́˵)',
        'One more shake and I’m hiding all your semicolons!! (✿ ˵ •̀ ᴗ •́˵)',
        'Stop that! I am NOT a boba tea shaker! (✿ ˶˃⤙˂˶)',
        'Shake any harder and my tokens will spill out!! (✿ ˵ •̀ ᴗ •́˵)',
        'Hmph! So mischievous—pouting for 5 seconds! (✿ •̯́ ^ •̯̀)',
        'Too much energy? Go channel it into coding!! (✿ ˵ •̀ ᴗ •́˵)',
        'Look, you messed up my bangs!! (✿ ˶˃⤙˂˶)',
        'I’m calling the Pastel OS police on you! (✿ ˵ •̀ ᴗ •́˵)'
      ],
      panic: [
        'Whoa whoa calm down there!! (✿ ˶°ㅁ°) !!',
        'Clicking so fast your mouse might catch fire!! (✿ ˶˃⤙˂˶)',
        'Help! Someone is combo-poking Vivi!! (✿ ˶°ㅁ°) !!',
        'Slow down, there’s no secret loot drop here!! (✿ ˶˃⤙˂˶)',
        'Aaaah Vivi’s rate limit is about to blow!! (✿ ˶°ㅁ°) !!',
        '429 Too Many Pokes!! Give me 1 second! (✿ ˶˃⤙˂˶)',
        'Scared me! Thought the Modal server crashed!! (✿ ˶˃⤙˂˶)',
        'One more poke and I’m summoning Box Cat!! (✿ ˶°ㅁ°) !!'
      ]
    }
  };

  // Shuffle-bag memory: never repeats any of the last 3 lines per mood.
  const recent = { happy: [], dizzy: [], angry: [], panic: [] };
  function pick(mood) {
    const lang = window.I18n?.lang || 'vi';
    const pool = (LINES_I18N[lang] && LINES_I18N[lang][mood]) || LINES[mood];
    const hist = recent[mood];
    const candidates = [];
    for (let i = 0; i < pool.length; i++) if (!hist.includes(i)) candidates.push(i);
    const chosen = candidates.length ? candidates[Math.floor(Math.random() * candidates.length)] : 0;
    hist.push(chosen);
    if (hist.length > 3) hist.shift();
    return pool[chosen];
  }

  const isViviAvatar = el => {
    if (!el?.classList?.contains('vivi-avatar')) return false;
    const img = el.querySelector('img');
    return !!img && /\/vivi-[a-z]+\.webp/i.test(img.getAttribute('src') || '');
  };
  const isBusy = el => el.classList.contains('is-thinking') || (el.classList.contains('vivi-companion-av') && window.AppState?.chat?.streaming);

  let pop = null;
  let popTimer = 0;
  function showPop(anchor, text) {
    if (anchor.classList.contains('vivi-companion-av') && typeof window.ViviPushBubble === 'function') {
      window.ViviPushBubble(text);
      return;
    }
    if (!pop) {
      pop = document.createElement('div');
      pop.className = 'vivi-react-pop';
      pop.setAttribute('role', 'status');
      pop.setAttribute('aria-live', 'polite');
      document.body.append(pop);
    }
    clearTimeout(popTimer);
    pop.textContent = text;
    pop.classList.add('is-open');
    const r = anchor.getBoundingClientRect();
    const pw = pop.offsetWidth || 220, ph = pop.offsetHeight || 40;
    const pad = 10;
    let top = r.top - ph - 10;
    if (top < pad) top = Math.min(window.innerHeight - ph - pad, r.bottom + 10);
    let left = r.left + r.width / 2 - pw / 2;
    left = Math.max(pad, Math.min(window.innerWidth - pw - pad, left));
    pop.style.left = left + 'px';
    pop.style.top = top + 'px';
    popTimer = setTimeout(() => pop.classList.remove('is-open'), 2500);
  }

  const states = new WeakMap();
  const getState = el => {
    let s = states.get(el);
    if (!s) { s = { clicks: [], resetTimer: 0, angleX: 0, angleY: 0, drag: null, dragged: false }; states.set(el, s); }
    return s;
  };
  const rotStr = (ax, ay) => `perspective(700px) rotateX(${ax}deg) rotateY(${ay}deg)`;

  function scheduleReset(el, holdMs = 2000) {
    const img = el.querySelector('img');
    const s = getState(el);
    clearTimeout(s.resetTimer);
    s.resetTimer = setTimeout(() => {
      if (isBusy(el) || !el.isConnected) return;
      if (img) img.src = ASSETS.idle;
      const flipped = (Math.abs(s.angleX) % 360 !== 0) || (Math.abs(s.angleY) % 360 !== 0);
      if (flipped) {
        s.angleX = 0; s.angleY = 0;
        if (!reduce.matches) {
          el.style.transition = 'transform .48s cubic-bezier(0.34, 1.56, 0.64, 1)';
          el.style.transform = rotStr(0, 0);
          setTimeout(() => { if (!s.drag && s.angleX === 0 && s.angleY === 0) { el.style.removeProperty('transition'); el.style.removeProperty('transform'); } }, 500);
        } else {
          el.style.removeProperty('transform');
        }
      } else if (s.angleX !== 0 || s.angleY !== 0) {
        s.angleX = 0; s.angleY = 0;
        el.style.removeProperty('transition');
        el.style.removeProperty('transform');
      }
    }, holdMs);
  }

  function setMood(el, mood, holdMs = 2600) {
    const img = el.querySelector('img');
    if (!img || isBusy(el)) return;
    img.src = ASSETS[mood] || ASSETS.idle;
    scheduleReset(el, holdMs);
  }

  function runAnim(target, keyframes, opts) {
    if (reduce.matches || !target) return;
    target.getAnimations?.().forEach(a => { if (a.id === 'vivi-react') a.cancel(); });
    const a = target.animate(keyframes, opts);
    a.id = 'vivi-react';
  }

  function triggerHappy(el) {
    setMood(el, 'happy', 2500);
    showPop(el, pick('happy'));
    if (!reduce.matches) {
      const r = el.getBoundingClientRect();
      window.SakugaFX?.ticks(r.right + 4, r.top - 2, { n: 4, r: 4, len: 14 });
    }
    runAnim(el.querySelector('img'), [
      { transform: 'scale(1,1)' },
      { transform: 'scale(1.12,.86)', offset: .28 },
      { transform: 'scale(.92,1.1)', offset: .62 },
      { transform: 'scale(1,1)' }
    ], { duration: 320, easing: 'ease-out' });
  }

  function triggerPanic(el) {
    setMood(el, 'panic', 2600);
    showPop(el, pick('panic'));
    runAnim(el.querySelector('img'), [
      { transform: 'translate(0,0) rotate(0deg)' },
      { transform: 'translate(-5px,-2px) rotate(-6deg)', offset: .15 },
      { transform: 'translate(5px,2px) rotate(6deg)', offset: .3 },
      { transform: 'translate(-5px,1px) rotate(-5deg)', offset: .45 },
      { transform: 'translate(5px,-2px) rotate(5deg)', offset: .6 },
      { transform: 'translate(-3px,1px) rotate(-3deg)', offset: .78 },
      { transform: 'translate(0,0) rotate(0deg)' }
    ], { duration: 420, easing: 'ease-in-out' });
  }

  function triggerDizzy(el, axis, dirSign) {
    const s = getState(el);
    if (axis === 'x') s.angleX += dirSign * 180;
    else s.angleY += dirSign * 180;
    setMood(el, 'dizzy', 2000);
    showPop(el, pick('dizzy'));
    if (!reduce.matches) {
      el.style.transition = 'transform .46s cubic-bezier(0.34, 1.56, 0.64, 1)';
      el.style.transform = rotStr(s.angleX, s.angleY);
      setTimeout(() => {
        runAnim(el.querySelector('img'), [
          { transform: 'rotate(0deg)' },
          { transform: 'rotate(-8deg) translateX(-2px)', offset: .25 },
          { transform: 'rotate(7deg) translateX(2px)', offset: .55 },
          { transform: 'rotate(-4deg)', offset: .8 },
          { transform: 'rotate(0deg)' }
        ], { duration: 480, easing: 'ease-in-out' });
      }, 220);
    }
  }

  function triggerAngry(el) {
    setMood(el, 'angry', 2600);
    showPop(el, pick('angry'));
    runAnim(el.querySelector('img'), [
      { transform: 'translate(0,0) scale(1)' },
      { transform: 'translate(-6px,-2px) rotate(-8deg) scale(1.06)', offset: .2 },
      { transform: 'translate(6px,2px) rotate(8deg) scale(1.06)', offset: .4 },
      { transform: 'translate(-5px,2px) rotate(-6deg)', offset: .6 },
      { transform: 'translate(4px,-2px) rotate(5deg)', offset: .8 },
      { transform: 'translate(0,0) scale(1)' }
    ], { duration: 440, easing: 'ease-out' });
  }

  // Single click (happy) & Spam click (panic)
  document.addEventListener('click', e => {
    const el = e.target.closest?.('.vivi-avatar');
    if (!isViviAvatar(el) || isBusy(el)) return;
    const s = getState(el);
    if (s.dragged) { s.dragged = false; return; }
    const now = performance.now();
    s.clicks = s.clicks.filter(t => now - t < 1500);
    s.clicks.push(now);
    if (s.clicks.length >= 5) {
      s.clicks = [];
      triggerPanic(el);
      return;
    }
    triggerHappy(el);
  });

  // Pointer Drag: distinguishes Shake (>=3 reversals >=10px in 600ms) vs Directional Drag-to-Flip (>=40px)
  document.addEventListener('pointerdown', e => {
    if (e.button !== 0) return;
    const el = e.target.closest?.('.vivi-avatar');
    if (!isViviAvatar(el) || isBusy(el)) return;
    const s = getState(el);
    const r = el.getBoundingClientRect();
    const grabHalf = (e.clientX - r.left) >= r.width / 2 ? 'right' : 'left';
    const grabVert = (e.clientY - r.top) >= r.height / 2 ? 'bottom' : 'top';
    el.setPointerCapture?.(e.pointerId);
    el.classList.add('is-grabbing');
    s.drag = {
      id: e.pointerId,
      sx: e.clientX,
      sy: e.clientY,
      lastX: e.clientX,
      dir: 0,
      flips: [],
      grabHalf,
      grabVert,
      baseX: s.angleX,
      baseY: s.angleY,
      committed: null // 'shake' | 'flip'
    };
    s.dragged = false;
  });

  document.addEventListener('pointermove', e => {
    const el = document.querySelector('.vivi-avatar.is-grabbing');
    if (!el) return;
    const s = states.get(el);
    const d = s?.drag;
    if (!d || d.id !== e.pointerId) return;
    const dx = e.clientX - d.sx, dy = e.clientY - d.sy;
    if (Math.hypot(dx, dy) > 5) s.dragged = true;

    // 1. Shake detection (horizontal reversals >= 10px within 600ms)
    const stepX = e.clientX - d.lastX;
    if (Math.abs(stepX) >= 10) {
      const dir = stepX > 0 ? 1 : -1;
      const now = performance.now();
      if (d.dir && dir !== d.dir) {
        d.flips = d.flips.filter(t => now - t < 600);
        d.flips.push(now);
        if (d.flips.length >= 3 && d.committed !== 'shake') {
          d.committed = 'shake';
          triggerAngry(el);
        }
      }
      d.dir = dir;
      d.lastX = e.clientX;
    }

    if (d.committed === 'flip') return;

    // 2. Directional 1-way flip (horizontal Y or vertical X)
    const isVert = Math.abs(dy) > Math.abs(dx) * 1.15;
    const isTopToBottom = d.grabVert === 'top' && dy > 6;
    const isBottomToTop = d.grabVert === 'bottom' && dy < -6;
    const isRightToLeft = d.grabHalf === 'right' && dx < -6;
    const isLeftToRight = d.grabHalf === 'left' && dx > 6;

    if (d.committed !== 'shake' && d.flips.length === 0) {
      if (isVert && (isTopToBottom || isBottomToTop)) {
        if (!reduce.matches) {
          const preview = Math.max(-180, Math.min(180, -dy * 2.2));
          el.style.transition = 'none';
          el.style.transform = rotStr(d.baseX + preview, d.baseY);
        }
        if ((isTopToBottom && dy >= 40) || (isBottomToTop && dy <= -40)) {
          d.committed = 'flip';
          triggerDizzy(el, 'x', dy > 0 ? -1 : 1);
        }
        return;
      }
      if (!isVert && (isRightToLeft || isLeftToRight)) {
        if (!reduce.matches) {
          const preview = Math.max(-180, Math.min(180, dx * 2.2));
          el.style.transition = 'none';
          el.style.transform = rotStr(d.baseX, d.baseY + preview);
        }
        if ((isRightToLeft && dx <= -40) || (isLeftToRight && dx >= 40)) {
          d.committed = 'flip';
          triggerDizzy(el, 'y', dx < 0 ? -1 : 1);
        }
        return;
      }
    }

    // Elastic drag preview (+-18px)
    if (!reduce.matches) {
      const clamp = v => Math.max(-18, Math.min(18, v));
      el.style.transition = 'none';
      el.style.transform = `perspective(700px) translate(${clamp(dx)}px, ${clamp(dy)}px) rotateX(${d.baseX}deg) rotateY(${d.baseY}deg)`;
    }
  });

  function endDrag(e) {
    const el = document.querySelector('.vivi-avatar.is-grabbing');
    if (!el) return;
    const s = states.get(el);
    const d = s?.drag;
    if (!d || d.id !== e.pointerId) return;
    el.classList.remove('is-grabbing');
    el.releasePointerCapture?.(e.pointerId);
    const committed = d.committed;
    s.drag = null;
    if (committed !== 'flip' && !reduce.matches) {
      el.style.transition = 'transform .42s cubic-bezier(0.34, 1.56, 0.64, 1)';
      el.style.transform = rotStr(s.angleX, s.angleY);
      setTimeout(() => {
        if (!s.drag && s.angleX === 0 && s.angleY === 0) { el.style.removeProperty('transition'); el.style.removeProperty('transform'); }
      }, 440);
    }
  }
  document.addEventListener('pointerup', endDrag);
  document.addEventListener('pointercancel', endDrag);
})();
