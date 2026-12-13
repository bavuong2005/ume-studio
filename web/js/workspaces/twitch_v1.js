'use strict';
(() => {
  const T = (k, fb) => (window.I18n ? window.I18n.t(k) : fb);
  window.TwitchV1 = {
    async init() {
      await this.refresh();
      document.querySelector('#tw-refresh').onclick = (e) => UI.action(e.currentTarget, () => this.refresh());
      for (const [id, path] of [
        ['tw-stop', 'stop'],
        ['tw-connect', 'oauth/prepare'],
        ['tw-revoke', 'oauth/revoke'],
      ]) {
        document.querySelector('#' + id).onclick = (e) =>
          UI.action(e.currentTarget, async () => {
            const r = await API.post('/api/twitch/' + path);
            if (r.url) {
              AppState.twitch.url = r.url;
              UI.oauth(document.querySelector('#tw-oauth'), r.url);
            }
            if (path === 'oauth/revoke') {
              AppState.twitch.url = '';
              document.querySelector('#tw-oauth').hidden = true;
            }
            UI.notice(r.message || 'OK');
            await this.refresh();
          });
      }
      bindControl([document.querySelector('#tw-live')], 'twitch.live_ack');
      bindControl([document.querySelector('#tw-question')], 'twitch.question');
      document.querySelector('#tw-start').onclick = (e) =>
        UI.action(e.currentTarget, async () => {
          const live_ack = AppState.twitch.live_ack;
          State.set('twitch.live_ack', false);
          const r = await API.post('/api/twitch/start', { live_ack });
          UI.notice(r.message);
          await this.refresh();
        });
      document.querySelector('#tw-preview').onclick = (e) =>
        UI.action(e.currentTarget, async () => {
          const r = await API.post('/api/twitch/preview', { question: AppState.twitch.question });
          AppState.twitch.preview = r.preview;
          document.querySelector('#tw-preview-output').textContent = r.preview;
        });
      document.addEventListener('langchange', () => {
        if (AppState.twitch.config) this.fields();
        this.refresh();
      });
      this.poll();
    },
    poll() {
      setTimeout(async () => {
        try {
          await this.refresh();
        } catch (e) {
          document.querySelector('#tw-status').textContent = e.message;
        }
        this.poll();
      }, 3000);
    },
    async refresh() {
      const data = await API.get('/api/twitch/state');
      const s = AppState.twitch;
      s.worker = data.worker;
      if (!s.config) {
        s.config = data.config;
        this.fields();
      }
      const root = document.querySelector('#tw-metrics');
      root.replaceChildren();
      for (const [label, value] of [
        ['Worker', s.worker.phase || s.worker.state || 'stopped'],
        [T('tw_m_mode', 'Chế độ'), s.worker.dry_run === false ? 'LIVE' : 'Dry-run'],
        [T('tw_m_account', 'Tài khoản'), s.worker.bot_login || data.oauth.login || T('tw_not_connected', 'Chưa kết nối')],
      ]) {
        const card = UI.el('div', null, { class: 'metric' });
        card.append(UI.el('b', label), document.createTextNode(value));
        root.append(card);
      }
      const tr = (m) => (window.I18n?.translateStatus ? window.I18n.translateStatus(m) : m);
      document.querySelector('#tw-status').textContent = tr(data.config_error || s.worker.message) || T('tw_worker_idle', 'Worker chưa chạy.');
      document.querySelector('#tw-account').textContent = [
        data.oauth.login || T('tw_not_logged_in', 'Chưa đăng nhập'),
        tr(data.oauth.message || data.oauth.status),
      ]
        .filter(Boolean)
        .join(' · ');
      for (const id of ['tw-connect', 'tw-revoke', 'tw-start']) {
        document.querySelector('#' + id).disabled = !!s.worker.running;
      }
      if (data.oauth.status === 'connected') document.querySelector('#tw-oauth').hidden = true;
      document.querySelector('#tw-stats').textContent = JSON.stringify(
        { stats: s.worker.stats || {}, preview: s.worker.preview || '', events: (s.worker.events || []).slice(-20) },
        null,
        2
      );
    },
    fields() {
      const form = document.querySelector('#tw-config');
      form.replaceChildren();
      for (const [key, labelKey, fb, type, opts] of [
        ['channel', 'tw_f_channel', 'Tên kênh Twitch', 'text', { maxlength: 25 }],
        ['command', 'tw_f_cmd', 'Lệnh gọi bot', 'text', { maxlength: 21 }],
        ['persona', 'tw_f_persona', 'Cá tính trợ lý', 'textarea', { maxlength: 2000 }],
        ['channel_context', 'tw_f_faq', 'Thông tin kênh / FAQ', 'textarea', { maxlength: 4000 }],
        ['allow_mention', 'tw_f_mention', 'Cho phép @mention', 'checkbox', {}],
        ['dry_run', 'tw_f_dryrun', 'Chế độ Dry-run', 'checkbox', {}],
        ['blocked_terms', 'tw_f_blocked', 'Từ/cụm từ chặn', 'textarea', {}],
      ]) {
        UI.field(form, T(labelKey, fb), 'twitch.config.' + key, { type, ...opts });
      }
      const nums = UI.el('div', null, { class: 'tw-nums' });
      for (const [key, labelKey, fb, opts] of [
        ['max_tokens', 'max_tokens', 'Max tokens', { min: 32, max: 300 }],
        ['global_cooldown', 'tw_f_gcd', 'Cooldown kênh (s)', { min: 0, max: 3600 }],
        ['user_cooldown', 'tw_f_ucd', 'Cooldown user (s)', { min: 0, max: 3600 }],
        ['max_hourly', 'tw_f_maxh', 'Tối đa / giờ', { min: 1, max: 120 }],
        ['max_session', 'tw_f_maxs', 'Tối đa / phiên', { min: 1, max: 60 }],
      ]) {
        UI.field(nums, labelKey === 'max_tokens' ? 'Max tokens' : T(labelKey, fb), 'twitch.config.' + key, { type: 'number', ...opts });
      }
      form.append(nums);
      form.append(UI.el('small', T('tw_save_hint', 'Lưu áp dụng cho lần chạy kế tiếp.')));
      const save = UI.el('button', T('tw_save_btn', 'Lưu cấu hình Twitch'), { type: 'submit', id: 'tw-save' });
      form.append(save);
      form.onsubmit = (e) => {
        e.preventDefault();
        UI.action(save, async () => {
          await API.post('/api/twitch/config', { config: AppState.twitch.config });
          State.set('twitch.live_ack', false);
          UI.notice(T('tw_save_btn', 'Lưu cấu hình Twitch'));
        });
      };
      window.SakugaUI?.enhance?.(form);
    },
  };
})();
