'use strict';
document.addEventListener('DOMContentLoaded', async () => {
  ThemeManager.set(AppState.theme);
  const reduce = matchMedia('(prefers-reduced-motion: reduce)');
  const VALID_WORKSPACES = new Set(['chatbot', 'virtual-audience', 'twitch-v1']);

  function workspaceFromUrl() {
    const m = window.location.pathname.match(/^\/studio\/([^/]+)\/?$/);
    if (m && VALID_WORKSPACES.has(m[1])) return m[1];
    return 'chatbot';
  }

  let fromLanding = false;
  if (!reduce.matches) {
    try {
      if (sessionStorage.getItem('ume_transition') === 'to-studio') {
        fromLanding = true;
        sessionStorage.removeItem('ume_transition');
        const lay = document.querySelector('.layout');
        lay?.animate(
          [{ transform: 'translateX(120px)', opacity: 0 }, { transform: 'translateX(0)', opacity: 1 }],
          { duration: 420, easing: 'cubic-bezier(.22,1,.36,1)', fill: 'backwards' }
        );
      }
    } catch {}
  }

  const navLanding = document.querySelector('#nav-open-landing');
  if (navLanding) {
    navLanding.addEventListener('click', () => {
      if (reduce.matches) {
        window.location.href = '/';
        return;
      }
      try { sessionStorage.setItem('ume_transition', 'to-landing'); } catch {}
      const opt = (d = 0) => ({ duration: 380, delay: d, easing: 'cubic-bezier(.4,0,1,1)', fill: 'forwards' });
      document.querySelector('#sidebar')?.animate([{ transform: 'none', opacity: 1 }, { transform: 'translateX(-120px)', opacity: 0 }], opt(0));
      document.querySelector('#gpu-badge')?.animate([{ transform: 'none', opacity: 1 }, { transform: 'translateY(-24px)', opacity: 0 }], opt(0));
      const activeSec = document.querySelector('main>section:not([hidden])');
      const cards = [...(activeSec?.querySelectorAll(':scope>article,:scope>.tw-status-strip,:scope>.tw-grid,:scope>.columns,:scope>.row') || [])];
      cards.forEach((el, i) => {
        const to = i === 0 ? 'translate(80px,-60px)' : 'translate(80px,70px)';
        el.animate([{ transform: 'none', opacity: 1 }, { transform: to, opacity: 0 }], opt(i * 45));
      });
      setTimeout(() => { window.location.href = '/'; }, 380);
    });
  }

  document.querySelector('#theme-toggle').addEventListener('change', (e) => ThemeManager.set(e.currentTarget.checked ? 'dark' : 'light'));

  const sbToggle = document.querySelector('#sidebar-toggle');
  sbToggle.onclick = () => {
    AppState.sidebarOpen = !AppState.sidebarOpen;
    document.body.classList.toggle('sidebar-collapsed', !AppState.sidebarOpen);
    sbToggle.textContent = AppState.sidebarOpen ? '<<' : '>>';
    sbToggle.setAttribute('aria-expanded', AppState.sidebarOpen);
  };

  function workspace(name, skipAnim = false, pushUrl = true) {
    if (!VALID_WORKSPACES.has(name)) name = 'chatbot';
    if (AppState.workspace !== name) {
      State.set('va.live_ack', false);
      State.set('twitch.live_ack', false);
    }
    AppState.workspace = name;

    if (name === 'virtual-audience' || name === 'twitch-v1') {
      const adv = document.querySelector('#sidebar-advanced');
      if (adv) adv.open = true;
    }

    for (const e of document.querySelectorAll('main>section')) {
      const show = e.id === name;
      e.hidden = !show;
      if (show && !skipAnim && !reduce.matches) {
        e.animate([{ opacity: 0, transform: 'translateY(10px)' }, { opacity: 1, transform: 'none' }], {
          duration: 220,
          easing: 'cubic-bezier(.22,1,.36,1)',
        });
      }
    }
    for (const b of document.querySelectorAll('[data-workspace]')) {
      b.setAttribute('aria-pressed', b.dataset.workspace === name);
    }
    const controls = document.querySelector('#chat-controls');
    if (controls) controls.hidden = name !== 'chatbot';

    if (pushUrl) {
      const targetPath = name === 'chatbot' ? '/studio' : `/studio/${name}`;
      if (window.location.pathname !== targetPath) {
        try { history.pushState({ workspace: name }, '', targetPath); } catch {}
      }
    }
    document.dispatchEvent(new CustomEvent('workspacechange', { detail: name }));
  }

  for (const b of document.querySelectorAll('[data-workspace]')) {
    b.onclick = () => workspace(b.dataset.workspace, false, true);
  }

  window.addEventListener('popstate', () => {
    workspace(workspaceFromUrl(), false, false);
  });

  const results = await Promise.allSettled([Chatbot.init(), VirtualAudience.init(), TwitchV1.init()]);
  for (const r of results) {
    if (r.status === 'rejected') UI.notice(r.reason.message, true);
  }

  const initialWs = workspaceFromUrl();
  workspace(initialWs, fromLanding, false);
  window.appReady = true;
  SakugaUI.init();
  window.I18n?.apply();
});
