'use strict';
/* ==========================================================================
   UME STUDIO — VIVI_MANUAL (Layer 2: Non-blocking Step-by-Step Guide Drawer)
   Only attaches to complex Advanced fields (Twitch Bot & Virtual Audience).
   Leaves basic AI parameter tooltips (?) untouched.
   ========================================================================== */
(() => {
  const t = (key, fallback) => {
    if (window.I18n && typeof window.I18n.t === 'function') {
      const val = window.I18n.t(key);
      if (val && val !== key) return val;
    }
    return fallback;
  };

  const GUIDES = {
    'twitch-oauth': {
      titleKey: 'manual_twitch_oauth_title',
      headingKey: 'manual_twitch_oauth_heading',
      stepKeys: [
        'manual_twitch_oauth_s1',
        'manual_twitch_oauth_s2',
        'manual_twitch_oauth_s3',
        'manual_twitch_oauth_s4',
      ],
      link: {
        href: 'https://dev.twitch.tv/console/apps',
        labelKey: 'manual_twitch_oauth_link',
      },
      samples: [
        'http://localhost:8765/callback',
        'TWITCH_CLIENT_ID=your_client_id_here',
      ],
      tipKey: 'manual_twitch_oauth_tip',
      avatar: '/static/assets/vivi-panic.webp',
    },
    'twitch-channel': {
      titleKey: 'manual_twitch_channel_title',
      headingKey: 'manual_twitch_channel_heading',
      stepKeys: [
        'manual_twitch_channel_s1',
        'manual_twitch_channel_s2',
        'manual_twitch_channel_s3',
      ],
      samples: ['ume_studio_live', 'spam, link_la, quang_cao'],
      tipKey: 'manual_twitch_channel_tip',
      avatar: '/static/assets/vivi-thinking.webp',
    },
    'virtual-audience': {
      titleKey: 'manual_va_title',
      headingKey: 'manual_va_heading',
      stepKeys: ['manual_va_s1', 'manual_va_s2', 'manual_va_s3'],
      samples: ['http://localhost:8765/callback'],
      tipKey: 'manual_va_tip',
      avatar: '/static/assets/vivi-thinking.webp',
    },
  };

  class ViviManualDrawer {
    constructor() {
      this.drawer = null;
      this.currentId = null;
    }

    _ensureDOM() {
      if (this.drawer) return;
      const el = document.createElement('aside');
      el.className = 'vivi-manual-drawer';
      el.setAttribute('role', 'complementary');
      el.setAttribute('aria-label', 'VIVI_MANUAL');
      el.innerHTML = `
        <div class="vivi-manual-titlebar">
          <span class="vivi-manual-title"><span class="vivi-manual-grip" aria-hidden="true">⋮⋮</span><span class="vivi-manual-title-text">Sổ tay Vivi</span></span>
          <button type="button" class="vivi-manual-close" data-dual="skip" aria-label="Close">×</button>
        </div>
        <div class="vivi-manual-body"></div>
      `;
      document.body.appendChild(el);
      this.drawer = el;
      this.titlebar = el.querySelector('.vivi-manual-titlebar');
      this.titleEl = el.querySelector('.vivi-manual-title-text');
      this.bodyEl = el.querySelector('.vivi-manual-body');
      el.querySelector('.vivi-manual-close').addEventListener('click', () => this.close());
      this._initDrag();
    }

    _initDrag() {
      let dragging = false;
      let startX = 0, startY = 0, origLeft = 0, origTop = 0;

      this.titlebar.addEventListener('pointerdown', (e) => {
        if (e.target.closest('.vivi-manual-close')) return;
        dragging = true;
        const rect = this.drawer.getBoundingClientRect();
        origLeft = rect.left;
        origTop = rect.top;
        startX = e.clientX;
        startY = e.clientY;
        this.drawer.style.right = 'auto';
        this.drawer.style.left = `${Math.round(origLeft)}px`;
        this.drawer.style.top = `${Math.round(origTop)}px`;
        this.drawer.classList.add('is-dragging');
        this.titlebar.setPointerCapture(e.pointerId);
      });

      this.titlebar.addEventListener('pointermove', (e) => {
        if (!dragging) return;
        const vw = window.innerWidth;
        const vh = window.innerHeight;
        const w = this.drawer.offsetWidth;
        const h = this.drawer.offsetHeight;
        const nextLeft = Math.max(8, Math.min(vw - w - 8, origLeft + (e.clientX - startX)));
        const nextTop = Math.max(8, Math.min(vh - Math.min(h, 120) - 8, origTop + (e.clientY - startY)));
        this.drawer.style.left = `${Math.round(nextLeft)}px`;
        this.drawer.style.top = `${Math.round(nextTop)}px`;
      });

      const endDrag = (e) => {
        if (!dragging) return;
        dragging = false;
        this.drawer.classList.remove('is-dragging');
        try { this.titlebar.releasePointerCapture(e.pointerId); } catch {}
      };
      this.titlebar.addEventListener('pointerup', endDrag);
      this.titlebar.addEventListener('pointercancel', endDrag);
    }

    open(guideId) {
      const guide = GUIDES[guideId];
      if (!guide) return;
      this._ensureDOM();
      this.currentId = guideId;
      this._render(guide);
      this.drawer.classList.add('is-open');
    }

    close() {
      if (!this.drawer) return;
      this.drawer.classList.remove('is-open');
      this.currentId = null;
    }

    isOpen() {
      return Boolean(this.drawer && this.drawer.classList.contains('is-open'));
    }

    _render(guide) {
      this.titleEl.textContent = t(guide.titleKey, 'VIVI_MANUAL');

      const stepsHtml = guide.stepKeys
        .map((k) => `<li>${t(k, k)}</li>`)
        .join('');

      const linkHtml = guide.link
        ? `<a class="vivi-manual-link" href="${guide.link.href}" target="_blank" rel="noopener noreferrer">${t(guide.link.labelKey, 'Open link ↗')}</a>`
        : '';

      const samplesHtml = (guide.samples || [])
        .map(
          (sample) => `
          <div class="vivi-manual-sample">
            <code>${sample}</code>
            <button type="button" class="vivi-manual-copy" data-dual="skip" data-copy="${sample.replace(/"/g, '&quot;')}">${t('manual_copy', 'Copy')}</button>
          </div>`
        )
        .join('');

      this.bodyEl.innerHTML = `
        <h3 class="vivi-manual-heading">${t(guide.headingKey, '')}</h3>
        <ol class="vivi-manual-steps">${stepsHtml}</ol>
        ${linkHtml}
        ${samplesHtml ? `<div class="vivi-manual-samples">${samplesHtml}</div>` : ''}
        <div class="vivi-manual-tip">
          <img src="${guide.avatar}" alt="Vivi" />
          <div>${t(guide.tipKey, '')}</div>
        </div>
      `;

      this.bodyEl.querySelectorAll('.vivi-manual-copy').forEach((btn) => {
        btn.addEventListener('click', async () => {
          const text = btn.dataset.copy || '';
          try {
            if (navigator.clipboard && navigator.clipboard.writeText) {
              await navigator.clipboard.writeText(text);
            } else {
              const ta = document.createElement('textarea');
              ta.value = text;
              ta.style.position = 'fixed';
              ta.style.opacity = '0';
              document.body.appendChild(ta);
              ta.select();
              document.execCommand('copy');
              ta.remove();
            }
          } catch (_) {}
          btn.textContent = t('manual_copied', 'Đã copy!');
          setTimeout(() => {
            btn.textContent = t('manual_copy', 'Copy');
          }, 1500);
        });
      });
    }

    mountBadges() {
      const attach = (selector, guideId, labelKey, fallbackLabel) => {
        const host = document.querySelector(selector);
        if (!host || host.querySelector(`.vivi-manual-badge[data-manual="${guideId}"]`)) return;
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'vivi-manual-badge';
        btn.dataset.manual = guideId;
        btn.dataset.dual = 'skip';
        btn.setAttribute('data-i18n', labelKey);
        btn.textContent = t(labelKey, fallbackLabel);
        btn.addEventListener('click', (e) => {
          e.preventDefault();
          e.stopPropagation();
          this.open(guideId);
        });
        host.appendChild(btn);
      };

      // Twitch Bot: 1 / Kết nối tài khoản bot (OAuth & Client ID)
      attach('#twitch-v1 .tw-col-side details:first-of-type > summary', 'twitch-oauth', 'manual_btn_how', '✿ Cách lấy');
      // Twitch Bot: 2 / Kênh, cá tính và giới hạn
      attach('#twitch-v1 .tw-col-main details > summary', 'twitch-channel', 'manual_btn_detail', '✿ Chi tiết');
      // Virtual Audience: CONTROL DECK heading
      attach('#virtual-audience .columns > article:nth-of-type(2) > h2', 'virtual-audience', 'manual_btn_detail', '✿ Chi tiết');
    }

    refreshLang() {
      if (this.currentId && GUIDES[this.currentId]) {
        this._render(GUIDES[this.currentId]);
      }
    }
  }

  const manual = new ViviManualDrawer();
  window.ViviManual = manual;

  document.addEventListener('DOMContentLoaded', () => {
    manual.mountBadges();
    document.addEventListener('langchange', () => manual.refreshLang());
  });
})();
