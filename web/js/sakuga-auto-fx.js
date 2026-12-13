'use strict';
/* Decorative app controls only: vendor components retain their original reactions.
 * Beats: held squash -> spring overshoot + small hit -> spring settle.
 * Shared Sakuga canvas draws in viewport coordinates and shrinks the burst away.
 */
(() => {
  // ===== CẤU HÌNH HIỆU ỨNG RUNG KHI GÕ (ô chat) — chỉnh số tại đây =====
  const TYPING_SHAKE = {
    enabled: true,       // false = tắt hẳn hiệu ứng rung khi gõ
    letterPx: 0.8,       // độ rung khi gõ chữ/số/dấu (pixel)
    spacePx: 3,          // độ rung khi nhấn Space (pixel)
    letterMs: 150,       // thời gian rung chữ thường (ms)
    spaceMs: 260,        // thời gian rung Space (ms)
    tilt: .12            // độ nghiêng kèm theo (0 = không nghiêng)
  };
  // =====================================================================
  const reduce = matchMedia('(prefers-reduced-motion: reduce)');
  const motions = new Map();
  let frame = 0;
  let last = 0;
  const active = () => !reduce.matches && !document.hidden;
  function clear() {
    cancelAnimationFrame(frame); frame = 0; last = 0;
    for (const el of motions.keys()) el.style.removeProperty('transform');
    motions.clear();
  }
  function step(now) {
    if (!active()) return clear();
    const dt = Math.min(.032, (now - (last || now - 16)) / 1000); last = now;
    for (const [el, m] of motions) {
      const y = m.spring.step(dt);
      el.style.transform = `scale(${1 / Math.sqrt(Math.max(.4, y))},${y}) rotate(${m.arrow ? m.spring.v * 3 : 0}deg)`;
      if (!el.isConnected || (Math.abs(y - m.spring.to) < .001 && Math.abs(m.spring.v) < .01)) {
        el.style.removeProperty('transform'); motions.delete(el);
      }
    }
    frame = motions.size ? requestAnimationFrame(step) : 0;
    if (!frame) last = 0;
  }
  function control(e) {
    const el = e.target.closest?.('button,summary');
    if (!el || el.disabled || el.closest('sakuga-button,sakuga-toggle,sakuga-tabs,sakuga-radio') || el.classList.contains('control-source') || el.classList.contains('vivi-companion-btn') || el.classList.contains('hero-replay-btn') || el.classList.contains('vivi-tour-dot')) return null;
    return el;
  }
  function move(el, target) {
    let m = motions.get(el);
    if (!m) { m = { spring: new SakugaFX.Spring(1, 520, 18), arrow: el.id === 'sidebar-toggle' }; motions.set(el, m); }
    m.spring.to = target;
    if (!frame) frame = requestAnimationFrame(step);
    return m;
  }
  document.addEventListener('pointerdown', e => { const el = control(e); if (active() && el) move(el, .82); });
  document.addEventListener('pointerup', () => { for (const m of motions.values()) m.spring.to = 1; });
  document.addEventListener('pointercancel', clear);
  document.addEventListener('click', e => {
    const el = control(e); if (!active() || !el) return;
    const m = move(el, 1); m.spring.v = 3;
    // Capture the hit before sidebar collapse changes the grid.
    const b = el.getBoundingClientRect();
    SakugaFX.burst(el.id === "sidebar-toggle" ? b.left + b.width / 2 : b.right - 4, b.top + b.height / 2, { r: 17, spikes: 7, life: .24 });
    if (el.id === 'sidebar-toggle') {
      SakugaFX.puff(b.right + 3, b.top + b.height / 2, { size: 5, n: 3, vx: 8, vy: -3, life: .42 });
      SakugaFX.ring(b.left + b.width / 2, b.top + b.height / 2, { rx: 24, ry: 19, life: .3, w: 2 });
    }
    if (el.id !== "sidebar-toggle") SakugaFX.ticks(b.right + 2, b.top + 4, { n: 2, r: 3, len: 9 });
  }, true);
  // Native textarea/input stay native: caret, selection and input state never depend on FX.
  // Sakuga components (sakuga-input, ...) keep their own vendor reactions; the retargeted
  // event target is the host element, so they never match here.
  const FIELD = 'textarea,input:not([type=checkbox]):not([type=radio]):not([type=range]):not([type=color]):not([type=button]):not([type=submit]):not([type=hidden])';
  const isField = el => !!el?.matches?.(FIELD) && !el.disabled && !el.readOnly && !el.classList.contains('control-source') && !el.closest('sakuga-input,sakuga-slider,sakuga-checkbox,sakuga-toggle,sakuga-button');
  const stamps = new WeakMap();
  // One burst per interaction: pointerdown and focusin of the same click share one guard window.
  function fieldFx(el) {
    if (!active()) return;
    const now = performance.now();
    if (now - (stamps.get(el) ?? -1e9) < 180) return;
    stamps.set(el, now);
    const m = move(el, 1); m.spring.x = .985; m.spring.v = .08;
    const b = el.getBoundingClientRect();
    SakugaFX.burst(b.right - 10, b.top + 8, { r: 16, spikes: 7, life: .25 });
    SakugaFX.ticks(b.left + 12, b.top + 5, { n: 2, r: 3, len: 10 });
  }
  document.addEventListener('pointerdown', e => { if (isField(e.target)) fieldFx(e.target); }, true);
  document.addEventListener('focusin', e => { if (isField(e.target)) fieldFx(e.target); });

  // Chat box typing: shake the whole textbox (never draw over the text). Space shakes harder.
  let shake = null;
  document.addEventListener('input', e => {
    const el = e.target;
    if (el?.id !== 'chat-draft' || !active() || typeof e.data !== 'string' || !e.data) return;
    const space = e.data === ' ';
    if (!space && !e.data.trim()) return;
    if (!TYPING_SHAKE.enabled) return;
    const amp = space ? TYPING_SHAKE.spacePx : TYPING_SHAKE.letterPx, dir = Math.random() < .5 ? -1 : 1;
    shake?.cancel();
    shake = el.animate([
      { transform: 'translate(0,0) rotate(0deg)' },
      { transform: 'translate(' + dir * amp + 'px,' + -amp * .45 + 'px) rotate(' + dir * amp * TYPING_SHAKE.tilt + 'deg)', offset: .25 },
      { transform: 'translate(' + -dir * amp * .7 + 'px,' + amp * .3 + 'px) rotate(' + -dir * amp * TYPING_SHAKE.tilt * .66 + 'deg)', offset: .55 },
      { transform: 'translate(' + dir * amp * .3 + 'px,0) rotate(0deg)', offset: .8 },
      { transform: 'translate(0,0) rotate(0deg)' }
    ], { duration: space ? TYPING_SHAKE.spaceMs : TYPING_SHAKE.letterMs, easing: 'ease-out' });
  });

  // Enter sends through the visible "Gửi tin nhắn" button so it plays the same press/burst/done() effects.
  document.addEventListener('keydown', e => {
    if (e.target?.id !== 'chat-draft' || e.key !== 'Enter' || e.shiftKey || e.isComposing) return;
    e.preventDefault(); e.stopPropagation();
    if (AppState.chat.streaming || !AppState.chat.draft.trim()) return;
    window.SakugaUI?.press(document.querySelector('#chat-send'));
  }, true);
  document.addEventListener('themechange', clear);
  document.addEventListener('visibilitychange', clear);
  reduce.addEventListener('change', clear);
})();
