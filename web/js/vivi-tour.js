'use strict';
/* ==========================================================================
   UME STUDIO — Vivi Guided Tour Engine (Layer 1)
   - Morphing SVG Mask Spotlight (clamped below Topbar unless allowTopbar)
   - Unified Vivi + Dialogue Cluster placed in Dark Region (never on target)
   - Smart Poke Bubble Flip (never clipped by Topbar or viewport edges)
   - Live VI / JP / EN re-rendering on langchange
   ========================================================================== */
(() => {
  const ASSET_UP = '/static/assets/vivi-pointing-up.webp';
  const ASSET_DOWN = '/static/assets/vivi-pointing-down.webp';
  const SPOTLIGHT_PAD = 10;

  const t = (key, fallback, vars) => {
    if (window.I18n && typeof window.I18n.t === 'function') {
      const val = window.I18n.t(key, vars);
      if (val && val !== key) return val;
    }
    return fallback;
  };

  function preloadAssets() {
    [ASSET_UP, ASSET_DOWN].forEach((src) => {
      const img = new Image();
      img.src = src;
    });
  }

  function clamp(val, min, max) {
    return Math.max(min, Math.min(max, val));
  }

  function getTopbarHeight() {
    const header = document.querySelector('header');
    if (!header) return 72;
    const r = header.getBoundingClientRect();
    return Math.max(56, Math.round(r.bottom));
  }

  function waitForScrollSettle(timeoutMs = 380) {
    return new Promise((resolve) => {
      let done = false;
      const finish = () => {
        if (done) return;
        done = true;
        window.removeEventListener('scrollend', onScrollEnd, true);
        clearTimeout(timer);
        resolve();
      };
      const onScrollEnd = () => finish();
      window.addEventListener('scrollend', onScrollEnd, { capture: true, once: true });
      const timer = setTimeout(finish, timeoutMs);
    });
  }

  class ViviTourEngine {
    constructor() {
      this.active = false;
      this.steps = [];
      this.index = 0;
      this.storageKey = null;
      this.root = null;
      this.pokeTimer = null;
      this.pokeIdx = 0;
      this.pokeVisible = false;
      this.rafId = 0;
      this.currentTarget = null;
      this.currentPose = 'up';
      this.currentFlip = 1;

      this._onKeyDown = this._onKeyDown.bind(this);
      this._onViewportChange = this._onViewportChange.bind(this);
      this._onLangChange = this._onLangChange.bind(this);
    }

    _ensureDOM() {
      if (this.root) return;

      const root = document.createElement('div');
      root.className = 'vivi-tour-root';
      root.setAttribute('role', 'dialog');
      root.setAttribute('aria-modal', 'true');
      root.setAttribute('aria-label', 'Vivi Guided Tour');

      root.innerHTML = `
        <svg class="vivi-tour-backdrop" aria-hidden="true">
          <defs>
            <mask id="vivi-tour-spotlight-mask">
              <rect x="0" y="0" width="100%" height="100%" fill="white"></rect>
              <rect id="tour-spotlight-hole" x="0" y="0" width="0" height="0" rx="12" ry="12" fill="black"></rect>
            </mask>
          </defs>
          <rect class="vivi-tour-backdrop-fill" x="0" y="0" width="100%" height="100%" mask="url(#vivi-tour-spotlight-mask)"></rect>
        </svg>
        <div class="vivi-tour-ring" aria-hidden="true"></div>
        <div class="vivi-tour-mover" data-pose="up" data-flip="1">
          <div class="vivi-tour-flipper">
            <div class="vivi-tour-actor" title="Vivi Guide">
              <img src="${ASSET_UP}" alt="Vivi Guide" draggable="false" />
            </div>
          </div>
        </div>
        <div class="vivi-tour-poke-bubble" role="status" aria-live="polite"></div>
        <div class="vivi-tour-dialog" data-tail="left">
          <div class="vivi-tour-titlebar">
            <span class="vivi-tour-step-badge">VIVI GUIDE · STEP 1/1</span>
            <button type="button" class="vivi-tour-skip" data-dual="skip">Bỏ qua</button>
          </div>
          <div class="vivi-tour-body">
            <h3 class="vivi-tour-title"></h3>
            <p class="vivi-tour-desc"></p>
          </div>
          <div class="vivi-tour-footer">
            <div class="vivi-tour-dots"></div>
            <div class="vivi-tour-actions">
              <button type="button" class="vivi-tour-btn vivi-tour-prev" data-dual="skip">← Trước</button>
              <button type="button" class="vivi-tour-btn is-primary vivi-tour-next" data-dual="skip">Tiếp →</button>
            </div>
          </div>
        </div>
      `;

      document.body.appendChild(root);

      this.root = root;
      this.hole = root.querySelector('#tour-spotlight-hole');
      this.ring = root.querySelector('.vivi-tour-ring');
      this.mover = root.querySelector('.vivi-tour-mover');
      this.flipper = root.querySelector('.vivi-tour-flipper');
      this.actor = root.querySelector('.vivi-tour-actor');
      this.img = root.querySelector('.vivi-tour-actor img');
      this.pokeBubble = root.querySelector('.vivi-tour-poke-bubble');
      this.dialog = root.querySelector('.vivi-tour-dialog');
      this.badgeEl = root.querySelector('.vivi-tour-step-badge');
      this.skipBtn = root.querySelector('.vivi-tour-skip');
      this.titleEl = root.querySelector('.vivi-tour-title');
      this.descEl = root.querySelector('.vivi-tour-desc');
      this.dotsEl = root.querySelector('.vivi-tour-dots');
      this.prevBtn = root.querySelector('.vivi-tour-prev');
      this.nextBtn = root.querySelector('.vivi-tour-next');

      this.skipBtn.addEventListener('click', () => this.stop(true));
      this.prevBtn.addEventListener('click', () => this.prev());
      this.nextBtn.addEventListener('click', () => this.next());
      this.dotsEl.addEventListener('click', (e) => {
        const dot = e.target.closest('.vivi-tour-dot');
        if (!dot) return;
        const idx = Number(dot.dataset.step);
        if (!Number.isNaN(idx) && idx !== this.index) this.goTo(idx);
      });
      this.actor.addEventListener('click', (e) => {
        e.stopPropagation();
        this._pokeVivi();
      });
    }

    start(config) {
      if (!config || !Array.isArray(config.steps) || !config.steps.length) return;
      preloadAssets();
      this._ensureDOM();

      this.steps = config.steps;
      this.storageKey = config.storageKey || null;
      this.index = 0;
      this.active = true;

      this.root.classList.add('is-open');
      window.addEventListener('keydown', this._onKeyDown);
      window.addEventListener('resize', this._onViewportChange);
      window.addEventListener('scroll', this._onViewportChange, true);
      document.addEventListener('langchange', this._onLangChange);

      this.goTo(0);
    }

    stop(markSeen = true) {
      if (!this.active) return;
      this.active = false;
      this.pokeVisible = false;
      if (markSeen && this.storageKey) {
        try {
          localStorage.setItem(this.storageKey, '1');
        } catch (_) {}
      }
      if (this.root) {
        this.root.classList.remove('is-open');
        this.pokeBubble.classList.remove('is-visible');
      }
      clearTimeout(this.pokeTimer);
      cancelAnimationFrame(this.rafId);
      window.removeEventListener('keydown', this._onKeyDown);
      window.removeEventListener('resize', this._onViewportChange);
      window.removeEventListener('scroll', this._onViewportChange, true);
      document.removeEventListener('langchange', this._onLangChange);
    }

    isActive() {
      return this.active;
    }

    next() {
      if (!this.active) return;
      if (this.index >= this.steps.length - 1) {
        this.stop(true);
        return;
      }
      this.goTo(this.index + 1);
    }

    prev() {
      if (!this.active || this.index <= 0) return;
      this.goTo(this.index - 1);
    }

    async goTo(idx) {
      if (!this.active) return;
      const clamped = clamp(idx, 0, this.steps.length - 1);
      this.index = clamped;
      const step = this.steps[clamped];

      if (typeof step.beforeEnter === 'function') {
        try {
          await step.beforeEnter();
        } catch (_) {}
      }

      const target =
        typeof step.target === 'function' ? step.target() : document.querySelector(step.target);
      this.currentTarget = target;
      this._renderDialog(step);

      if (target && !step.allowTopbar) {
        const topbarH = getTopbarHeight();
        const rect = target.getBoundingClientRect();
        const vh = window.innerHeight;
        const safeTop = topbarH + 16;
        const safeBottom = vh - 36;
        if (rect.top < safeTop || rect.bottom > safeBottom) {
          try {
            target.scrollIntoView({ behavior: 'smooth', block: 'center', inline: 'nearest' });
          } catch (_) {
            target.scrollIntoView(true);
          }
          await waitForScrollSettle(380);
        }
      }

      if (!this.active || this.index !== clamped) return;
      this.refresh();
    }

    _renderDialog(step) {
      const n = this.index + 1;
      const total = this.steps.length;
      this.badgeEl.textContent = t('tour_step_badge', `VIVI GUIDE · STEP ${n}/${total}`, { n, total });
      this.skipBtn.textContent = t('tour_skip', 'Bỏ qua');
      this.prevBtn.textContent = t('tour_prev', '← Trước');
      this.prevBtn.disabled = this.index === 0;
      const isLast = this.index === total - 1;
      this.nextBtn.textContent = isLast ? t('tour_finish', 'Hoàn tất ✿') : t('tour_next', 'Tiếp →');

      this.titleEl.textContent = step.titleKey ? t(step.titleKey, step.title || step.titleKey) : (step.title || '');
      this.descEl.innerHTML = step.descKey ? t(step.descKey, step.desc || step.descKey) : (step.desc || '');

      this.dotsEl.innerHTML = this.steps
        .map(
          (_, i) =>
            `<button type="button" class="vivi-tour-dot${i === this.index ? ' is-active' : ''}" data-dual="skip" data-step="${i}" aria-label="Step ${i + 1}" aria-current="${i === this.index ? 'step' : 'false'}"></button>`
        )
        .join('');
    }

    refresh() {
      if (!this.active) return;
      const step = this.steps[this.index] || {};
      const vw = window.innerWidth;
      const vh = window.innerHeight;
      const topbarH = getTopbarHeight();
      const minY = topbarH + 8;

      if (!this.currentTarget) {
        this._positionSpotlight(vw / 2 - 40, vh / 2 - 40, 80, 80, false);
        this._placeCluster(16, Math.max(minY, vh - 240), 1, 'up', 166, Math.max(minY, vh - 220), 'left');
        return;
      }

      const rect = this.currentTarget.getBoundingClientRect();
      const rawSy = rect.top - SPOTLIGHT_PAD;
      const sy = step.allowTopbar ? Math.max(4, rawSy) : Math.max(topbarH + 4, rawSy);
      const bottomEdge = Math.min(vh - 6, rect.bottom + SPOTLIGHT_PAD);
      const sx = Math.max(4, rect.left - SPOTLIGHT_PAD);
      const sw = Math.min(vw - sx - 4, rect.width + SPOTLIGHT_PAD * 2);
      const sh = Math.max(24, bottomEdge - sy);

      this._positionSpotlight(sx, sy, sw, sh, true);

      // Measure cluster dimensions
      const isNarrow = vw < 768;
      this.mover.classList.toggle('is-dock', isNarrow);
      const viviW = isNarrow ? 102 : 132;
      const viviH = isNarrow ? 155 : Math.min(210, Math.round(vh * 0.32));
      const dlgW = Math.min(370, vw - 24);
      const dlgH = Math.max(175, this.dialog.offsetHeight || 190);
      const gap = 22;
      const clusterW = viviW + gap + dlgW;

      const spaceRight = vw - (sx + sw);
      const spaceLeft = sx;
      const spaceBelow = vh - (sy + sh);
      const spaceAbove = sy - minY;

      let vx, vy, flip, pose, dx, dy, tail;

      // Priority 1: Place whole Vivi + Dialog cluster in dark area to the RIGHT of target
      if (spaceRight >= clusterW + 18) {
        flip = -1; // Vivi stands right of target, points left toward target
        vx = sx + sw + 12;
        dx = vx + viviW + gap;
        tail = 'left';
        const useDown = sy > vh * 0.55;
        pose = useDown ? 'down' : 'up';
        vy = clamp(sy + (sh - viviH) / 2, minY, vh - viviH - 12);
        dy = clamp(vy + 12, minY, vh - dlgH - 12);
      }
      // Priority 2: Place whole Vivi + Dialog cluster in dark area to the LEFT of target
      else if (spaceLeft >= clusterW + 18) {
        flip = 1; // Vivi stands left of target, points right toward target
        vx = sx - viviW - 12;
        dx = vx - dlgW - gap;
        tail = 'right';
        const useDown = sy > vh * 0.55;
        pose = useDown ? 'down' : 'up';
        vy = clamp(sy + (sh - viviH) / 2, minY, vh - viviH - 12);
        dy = clamp(vy + 12, minY, vh - dlgH - 12);
      }
      // Priority 3: Place cluster in dark area BELOW target (pointing-up)
      else if (spaceBelow >= Math.max(viviH, dlgH) + 14) {
        pose = 'up';
        const startX = clamp(sx, 12, Math.max(12, vw - clusterW - 12));
        vx = startX;
        flip = 1;
        dx = clamp(vx + viviW + gap, 12, vw - dlgW - 12);
        tail = 'left';
        vy = clamp(sy + sh + 10, minY, vh - viviH - 10);
        dy = clamp(sy + sh + 12, minY, vh - dlgH - 10);
      }
      // Priority 4: Place cluster in dark area ABOVE target (pointing-down)
      else if (spaceAbove >= Math.max(viviH, dlgH) + 14) {
        pose = 'down';
        const startX = clamp(sx, 12, Math.max(12, vw - clusterW - 12));
        vx = startX;
        flip = 1;
        dx = clamp(vx + viviW + gap, 12, vw - dlgW - 12);
        tail = 'left';
        vy = clamp(sy - viviH - 4, minY, vh - viviH - 10);
        dy = clamp(sy - dlgH - 18, minY, vh - dlgH - 10);
      }
      // Priority 5: Fallback — dock neatly in largest dark side (e.g. darkened sidebar or bottom)
      else {
        const useLeft = spaceLeft >= spaceRight;
        pose = sy > vh * 0.5 ? 'down' : 'up';
        if (useLeft && spaceLeft >= viviW + 16) {
          vx = clamp(spaceLeft - viviW - 8, 10, vw - viviW - 10);
          flip = 1;
        } else {
          vx = clamp(vw - viviW - 12, 10, vw - viviW - 10);
          flip = -1;
        }
        vy = clamp(vh - viviH - 14, minY, vh - viviH - 10);
        dx = flip === 1 ? clamp(vx + viviW + gap, 12, vw - dlgW - 12) : clamp(vx - dlgW - gap, 12, vw - dlgW - 12);
        dy = clamp(vh - dlgH - 14, minY, vh - dlgH - 10);
        tail = dx > vx ? 'left' : 'right';
      }

      this._placeCluster(vx, vy, flip, pose, dx, dy, tail);
      if (this.pokeVisible) this._positionPokeBubble();
    }

    _positionSpotlight(x, y, w, h, visible) {
      this.hole.setAttribute('x', String(Math.round(x)));
      this.hole.setAttribute('y', String(Math.round(y)));
      this.hole.setAttribute('width', String(Math.max(0, Math.round(w))));
      this.hole.setAttribute('height', String(Math.max(0, Math.round(h))));

      this.ring.style.opacity = visible ? '1' : '0';
      this.ring.style.transform = `translate3d(${Math.round(x)}px, ${Math.round(y)}px, 0)`;
      this.ring.style.width = `${Math.max(0, Math.round(w))}px`;
      this.ring.style.height = `${Math.max(0, Math.round(h))}px`;
    }

    _placeCluster(vx, vy, flip, pose, dx, dy, tail) {
      this.currentFlip = flip;
      this.currentPose = pose;
      this.mover.dataset.pose = pose;
      this.mover.dataset.flip = String(flip);
      this.mover.style.transform = `translate3d(${Math.round(vx)}px, ${Math.round(vy)}px, 0)`;
      this.flipper.style.transform = `scaleX(${flip})`;
      const targetSrc = pose === 'down' ? ASSET_DOWN : ASSET_UP;
      if (this.img.getAttribute('src') !== targetSrc) {
        this.img.setAttribute('src', targetSrc);
      }

      this.dialog.dataset.tail = tail || 'left';
      this.dialog.style.transform = `translate3d(${Math.round(dx)}px, ${Math.round(dy)}px, 0)`;
    }

    _getPokeLine(idx) {
      const lines = [
        t('tour_poke_1', 'Hí hí, tập trung nghe Vivi chỉ bài nào! (✿ ˵ •̀ ᴗ - ˵ ) ✧'),
        t('tour_poke_2', 'Đừng có chọc má Vivi lúc đang làm hướng dẫn viên chứ~'),
        t('tour_poke_3', 'Ấy ấy, nhột quá! Nhấn Tiếp để xem phần hay hơn nha!'),
      ];
      return lines[idx % lines.length];
    }

    _positionPokeBubble() {
      const vw = window.innerWidth;
      const vh = window.innerHeight;
      const topbarH = getTopbarHeight();
      const viviRect = this.actor.getBoundingClientRect();
      const bw = Math.min(260, Math.max(190, this.pokeBubble.offsetWidth || 220));
      const bh = Math.max(52, this.pokeBubble.offsetHeight || 58);

      // Default above Vivi's head; if < 90px below Topbar, flip below Vivi!
      const spaceAbove = viviRect.top - topbarH;
      let by;
      if (spaceAbove >= 90) {
        by = viviRect.top - bh - 10;
      } else {
        by = Math.min(vh - bh - 12, viviRect.bottom + 10);
      }
      const bx = clamp(viviRect.left + viviRect.width / 2 - bw / 2, 12, vw - bw - 12);
      this.pokeBubble.style.transform = `translate3d(${Math.round(bx)}px, ${Math.round(by)}px, 0)`;
    }

    _pokeVivi() {
      this.pokeBubble.textContent = this._getPokeLine(this.pokeIdx);
      this.pokeIdx += 1;
      this.pokeVisible = true;

      this.actor.classList.remove('is-poked');
      void this.actor.offsetWidth;
      this.actor.classList.add('is-poked');

      this._positionPokeBubble();
      this.pokeBubble.classList.add('is-visible');

      clearTimeout(this.pokeTimer);
      this.pokeTimer = setTimeout(() => {
        this.pokeVisible = false;
        this.pokeBubble.classList.remove('is-visible');
        this.actor.classList.remove('is-poked');
      }, 1800);
    }

    _onKeyDown(e) {
      if (!this.active) return;
      if (e.key === 'Escape') {
        e.preventDefault();
        this.stop(true);
      } else if (e.key === 'ArrowRight' || e.key === 'Enter') {
        e.preventDefault();
        this.next();
      } else if (e.key === 'ArrowLeft') {
        e.preventDefault();
        this.prev();
      }
    }

    _onViewportChange() {
      if (!this.active) return;
      cancelAnimationFrame(this.rafId);
      this.rafId = requestAnimationFrame(() => this.refresh());
    }

    _onLangChange() {
      if (!this.active) return;
      const step = this.steps[this.index];
      if (step) this._renderDialog(step);
      if (this.pokeVisible) {
        this.pokeBubble.textContent = this._getPokeLine(Math.max(0, this.pokeIdx - 1));
        this._positionPokeBubble();
      }
      this.refresh();
    }
  }

  window.ViviTour = new ViviTourEngine();
})();
