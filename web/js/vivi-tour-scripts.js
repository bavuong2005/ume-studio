'use strict';
/* ==========================================================================
   UME STUDIO — Tour Definitions for Landing (/) and Studio (/studio)
   ========================================================================== */
(() => {
  function openWorkspace(ws) {
    if (ws === 'virtual-audience' || ws === 'twitch-v1') {
      const adv = document.getElementById('sidebar-advanced');
      if (adv) adv.open = true;
    }
    const btn = document.querySelector(`aside#sidebar button[data-workspace="${ws}"]`);
    if (btn) btn.click();
    return new Promise((r) => setTimeout(r, 120));
  }

  function openVaTab(tab) {
    return openWorkspace('virtual-audience').then(() => {
      const b = document.querySelector(`[data-va-tab="${tab}"]`);
      if (b) b.click();
      return new Promise((r) => setTimeout(r, 100));
    });
  }

  function buildLandingConfig() {
    return {
      storageKey: 'ume_tour_seen_landing',
      steps: [
        {
          target: '#vivi',
          titleKey: 'tour_land_1_title',
          descKey: 'tour_land_1_desc',
        },
        {
          target: '.landing-header-right',
          allowTopbar: true,
          titleKey: 'tour_land_2_title',
          descKey: 'tour_land_2_desc',
        },
        {
          target: '#features',
          titleKey: 'tour_land_3_title',
          descKey: 'tour_land_3_desc',
        },
        {
          target: '#nav-open-studio',
          allowTopbar: true,
          titleKey: 'tour_land_4_title',
          descKey: 'tour_land_4_desc',
        },
      ],
    };
  }

  function buildStudioConfig() {
    return {
      storageKey: 'ume_tour_seen_studio',
      steps: [
        {
          target: 'aside#sidebar nav',
          titleKey: 'tour_studio_1_title',
          descKey: 'tour_studio_1_desc',
          beforeEnter: () => openWorkspace('chatbot'),
        },
        {
          target: '#sidebar-controls',
          titleKey: 'tour_studio_2_title',
          descKey: 'tour_studio_2_desc',
          beforeEnter: () => openWorkspace('chatbot'),
        },
        {
          target: '#gpu-badge',
          allowTopbar: true,
          titleKey: 'tour_studio_3_title',
          descKey: 'tour_studio_3_desc',
          beforeEnter: () => openWorkspace('chatbot'),
        },
        {
          target: '#suggestions',
          titleKey: 'tour_studio_4_title',
          descKey: 'tour_studio_4_desc',
          beforeEnter: () => openWorkspace('chatbot'),
        },
        {
          target: '#chat-form',
          titleKey: 'tour_studio_5_title',
          descKey: 'tour_studio_5_desc',
          beforeEnter: () => openWorkspace('chatbot'),
        },
        {
          target: '#virtual-audience .columns > article:nth-of-type(1)',
          titleKey: 'tour_studio_6_title',
          descKey: 'tour_studio_6_desc',
          beforeEnter: () => openVaTab('accounts'),
        },
        {
          target: '#virtual-audience .columns > article:nth-of-type(2)',
          titleKey: 'tour_studio_7_title',
          descKey: 'tour_studio_7_desc',
          beforeEnter: () => openVaTab('accounts'),
        },
        {
          target: '#virtual-audience .columns > article:nth-of-type(2)',
          titleKey: 'tour_studio_8_title',
          descKey: 'tour_studio_8_desc',
          beforeEnter: () => openVaTab('personas'),
        },
        {
          target: '#twitch-v1 .tw-col-side details:first-of-type',
          titleKey: 'tour_studio_9_title',
          descKey: 'tour_studio_9_desc',
          beforeEnter: () => openWorkspace('twitch-v1'),
        },
        {
          target: '#twitch-v1 .tw-launch-card',
          titleKey: 'tour_studio_10_title',
          descKey: 'tour_studio_10_desc',
          beforeEnter: () => openWorkspace('twitch-v1'),
        },
      ],
    };
  }

  document.addEventListener('DOMContentLoaded', () => {
    const trigger = document.getElementById('vivi-tour-btn');
    if (!trigger || !window.ViviTour) return;

    const isLanding = document.body.classList.contains('landing-page');
    trigger.addEventListener('click', () => {
      const cfg = isLanding ? buildLandingConfig() : buildStudioConfig();
      window.ViviTour.start(cfg);
    });
  });
})();
