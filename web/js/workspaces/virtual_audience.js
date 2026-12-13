'use strict';
(() => {
  const T = (k, fb, vars) => (window.I18n ? window.I18n.t(k, vars) : fb);
  window.VirtualAudience = {
    busy: false,
    async init() {
      await this.refresh();
      for (const b of document.querySelectorAll('[data-va-tab]')) {
        b.onclick = () => {
          AppState.va.tab = b.dataset.vaTab;
          this.tabs();
        };
      }
      this.tabs();
      document.querySelector('#va-start').onclick = () =>
        this.act('start', async () => {
          const live_ack = AppState.va.live_ack;
          State.set('va.live_ack', false);
          return API.post('/api/va/start', {
            config: AppState.va.config,
            listen: AppState.va.listen,
            live_ack,
          });
        });
      document.querySelector('#va-pause').onclick = () =>
        this.act('pause', () =>
          API.post('/api/va/' + (AppState.va.worker.state === 'paused' ? 'resume' : 'pause'))
        );
      document.querySelector('#va-stop').onclick = () => {
        State.set('va.live_ack', false);
        this.act('stop', () => API.post('/api/va/stop'));
      };
      document.querySelector('#va-save').onclick = () =>
        this.act('save', async () => {
          State.set('va.live_ack', false);
          await API.post('/api/va/config', { config: AppState.va.config });
          return { message: T('va_saved_msg', 'Đã lưu cấu hình dry-run.') };
        });
      document.querySelector('#cue-form').onsubmit = (e) => {
        e.preventDefault();
        this.act('cue', async () => {
          const r = await API.post('/api/va/context', { text: AppState.va.cue });
          State.set('va.cue', '');
          return r;
        });
      };
      bindControl([document.querySelector('#va-cue')], 'va.cue');
      document.addEventListener('langchange', () => {
        this.lastFeed = '';
        this.lastAccounts = '';
        if (AppState.va.config) this.fields();
        this.accounts();
        if (AppState.va.worker) this.renderStatus();
      });
      this.poll();
    },
    poll() {
      setTimeout(async () => {
        try {
          await this.refresh();
        } catch (e) {
          document.querySelector('#va-status').textContent = e.message;
        }
        this.poll();
      }, 1500);
    },
    async refresh() {
      const data = await API.get('/api/va/state');
      this.update(data);
    },
    renderStatus() {
      const s = AppState.va;
      const w = s.worker || {};
      const maxMsgs = w.max_messages_per_session || (s.config && s.config.max_messages_per_session) || 60;
      const tr = (m) => (window.I18n?.translateStatus ? window.I18n.translateStatus(m) : m);
      document.querySelector('#va-status').textContent = [
        w.state,
        tr(w.message),
        `${w.messages_session || 0}/${maxMsgs} ${T('va_msgs_unit', 'tin')}`,
        w.inflight ? T('va_processing', 'Đang xử lý lượt') : `${T('va_next_turn', 'Lượt tiếp')}: ${Math.round(w.next_turn_in_s || 0)}s`,
        w.state === 'resting' ? `${T('va_resting', 'Nghỉ')}: ${Math.round(w.rest_remaining_s || 0)}s` : '',
        s.config_error,
      ]
        .filter(Boolean)
        .join(' · ');
      const limit = w.running ? w.max_messages_per_session : s.config.max_messages_per_session;
      const pl = document.querySelector('#va-progress-label');
      if (pl) {
        pl.textContent = `${w.messages_session || 0}/${limit} ${T('va_msgs_unit', 'tin')} · ${((w.elapsed_s || 0) / 60).toFixed(1)} ${T('va_min_unit', 'phút')}`;
      }
    },
    update(data) {
      const s = AppState.va;
      s.worker = data.worker;
      s.accounts = data.accounts;
      s.config_error = data.config_error;
      if (!s.config) {
        s.config = data.config;
        this.fields();
      }
      this.accounts();
      this.controls();
      this.renderStatus();
      const w = s.worker;
      document.querySelector('#va-context').textContent = [w.game_name, w.stream_title].filter(Boolean).join(' · ');
      const feed = document.querySelector('#va-feed');
      const signature = JSON.stringify([data.feed, window.I18n?.lang]);
      if (signature !== this.lastFeed) {
        const stick = feed.scrollHeight - feed.scrollTop - feed.clientHeight < 80;
        feed.replaceChildren();
        for (const m of data.feed) {
          const p = UI.el('p', null);
          p.append(
            UI.el('b', (m.sender_name || m.display_name || m.author_name || m.username || m.login || m.slot_id || 'Chat') + ': '),
            document.createTextNode(m.text || m.content || '')
          );
          feed.append(p);
        }
        if (!data.feed.length) feed.append(UI.el('p', T('va_empty_feed', 'Chưa có tin nhắn local.')));
        if (stick) feed.scrollTop = feed.scrollHeight;
        this.lastFeed = signature;
      }
      const limit = w.running ? w.max_messages_per_session : s.config.max_messages_per_session;
      const mp = document.querySelector('#va-msg-progress');
      const tp = document.querySelector('#va-time-progress');
      if (mp) mp.value = Math.min(1, (w.messages_session || 0) / limit);
      if (tp) tp.value = Math.min(1, (w.elapsed_s || 0) / 60 / (w.running ? w.max_duration_minutes : s.config.max_duration_minutes));
    },
    tabs() {
      for (const b of document.querySelectorAll('[data-va-tab]')) {
        const active = b.dataset.vaTab === AppState.va.tab;
        b.setAttribute('aria-selected', active);
        document.querySelector('#va-' + b.dataset.vaTab).hidden = !active;
      }
    },
    fields() {
      const p = document.querySelector('#va-personas');
      const c = document.querySelector('#va-cost');
      p.replaceChildren();
      c.replaceChildren();
      for (const [key, label, maxlength] of [
        ['target_channel', 'Target Channel Username', 25],
        ['game_name', 'Game', 200],
        ['stream_title', 'Title', 500],
      ]) {
        UI.field(p, label, 'va.config.' + key, { maxlength });
      }
      AppState.va.config.slots.forEach((slot, i) => {
        const d = UI.el('details', null);
        d.append(UI.el('summary', T('va_char_n', `Nhân vật ${i + 1}`, { n: i + 1 })));
        p.append(d);
        const path = `va.config.slots.${i}.`;
        UI.field(d, T('va_f_enable', 'Cho nhân vật tham gia'), path + 'enabled', { type: 'checkbox' });
        UI.field(d, T('va_f_name', 'Tên hiển thị'), path + 'display_name', { maxlength: 60 });
        UI.field(d, T('va_f_color', 'Màu nick'), path + 'color_hex', { type: 'color' });
        UI.field(d, T('va_f_persona', 'Tính cách'), path + 'personality', { type: 'textarea', maxlength: 2000 });
        UI.field(d, T('va_f_weight', 'Trọng số nói'), path + 'weight', { type: 'number', min: 0.1, max: 100, step: 0.1 });
      });
      UI.field(p, T('va_f_blocked', 'Từ/cụm từ chặn'), 'va.config.blocked_terms', { type: 'textarea', maxlength: 20000 });
      for (const [key, labelKey, fb, min, max, step] of [
        ['burst_min_msgs', 'va_f_bmin', 'Burst tối thiểu', 1, 20, 1],
        ['burst_max_msgs', 'va_f_bmax', 'Burst tối đa', 1, 20, 1],
        ['min_interval_s', 'va_f_imin', 'Giãn cách min (s)', 15, 3600, 1],
        ['max_interval_s', 'va_f_imax', 'Giãn cách max (s)', 15, 3600, 1],
        ['rest_min_minutes', 'va_f_rmin', 'Nghỉ min (phút)', 2, 120, 1],
        ['rest_max_minutes', 'va_f_rmax', 'Nghỉ max (phút)', 2, 120, 1],
        ['max_messages_per_session', 'va_f_maxmsg', 'Tối đa tin / phiên', 1, 200, 1],
        ['max_duration_minutes', 'va_f_maxmin', 'Tối đa phút / phiên', 1, 1440, 1],
      ]) {
        UI.field(c, T(labelKey, fb), 'va.config.' + key, { type: 'number', min, max, step });
      }
      UI.field(c, T('va_f_listen', 'Nghe chat Twitch trong dry-run'), 'va.listen', { type: 'checkbox' });
      UI.field(c, T('va_f_live', 'Bật Live Mode (gửi thật & gọi GPU)'), 'va.live_ack', { type: 'checkbox' });
      c.append(UI.el('p', T('va_offline_note', 'Mặc định offline không gọi GPU hoặc gửi Twitch. LIVE yêu cầu tắt Shared Chat.')));
      c.append(UI.el('p', '', { id: 'va-progress-label' }));
      for (const id of ['va-msg-progress', 'va-time-progress']) {
        c.append(UI.el('progress', null, { id, max: '1', value: '0' }));
      }
      window.SakugaUI?.enhance?.(p);
      window.SakugaUI?.enhance?.(c);
    },
    accounts() {
      const root = document.querySelector('#va-accounts');
      const signature = JSON.stringify([AppState.va.accounts, AppState.va.worker.running, AppState.va.urls, this.busy, window.I18n?.lang]);
      if (signature === this.lastAccounts) return;
      this.lastAccounts = signature;
      root.replaceChildren();
      for (const a of AppState.va.accounts) {
        const card = UI.el('article', null);
        card.append(UI.el('b', `${a.slot_id} · ${a.login || a.status}`));
        const b = UI.el('button', a.connected ? T('va_disconnect_oauth', 'Ngắt kết nối') : T('va_connect_oauth', 'Kết nối OAuth'));
        b.disabled = !!AppState.va.worker.running || this.busy;
        b.onclick = () =>
          this.act('oauth', async () => {
            const r = await API.post('/api/va/oauth/' + (a.connected ? 'disconnect/' : 'connect/') + a.slot_id);
            if (r.url) AppState.va.urls[a.slot_id] = r.url;
            else delete AppState.va.urls[a.slot_id];
            return { message: a.connected ? T('va_disconnect_oauth', 'Ngắt kết nối') : T('va_connect_oauth', 'Kết nối OAuth') };
          });
        card.append(b);
        if (AppState.va.urls[a.slot_id] && !a.connected) {
          const link = UI.el('a', 'Twitch · ' + a.slot_id, { target: '_blank', rel: 'noopener noreferrer' });
          UI.oauth(link, AppState.va.urls[a.slot_id]);
          card.append(link);
        }
        root.append(card);
      }
      const refresh = UI.el('button', T('va_refresh_accounts', 'Cập nhật tài khoản'));
      refresh.onclick = () =>
        UI.action(refresh, async () => {
          await API.post('/api/va/oauth/refresh');
          await this.refresh();
        });
      root.append(refresh);
      window.SakugaUI?.enhance?.(root);
    },
    controls() {
      const w = AppState.va.worker;
      const r = !!w.running;
      document.querySelector('#va-start').disabled = this.busy || r || !!AppState.va.config_error;
      document.querySelector('#va-pause').disabled = this.busy || !r || ['starting', 'stopping'].includes(w.state);
      document.querySelector('#va-pause').textContent = w.state === 'paused' ? 'Resume' : 'Pause';
      document.querySelector('#va-stop').disabled = this.busy || !r;
      document.querySelector('#va-save').disabled = this.busy || r;
      document.querySelector('#cue-send').disabled = this.busy || !r;
      document.querySelector('#va-cue').disabled = !r;
      for (const input of document.querySelectorAll(
        '#va-personas input,#va-personas textarea,#va-cost input,#va-personas sakuga-input,#va-personas sakuga-checkbox,#va-cost sakuga-input,#va-cost sakuga-toggle,#va-cost sakuga-checkbox'
      )) {
        input.disabled = r || this.busy;
      }
    },
    async act(name, fn) {
      if (this.busy) return;
      this.busy = true;
      this.controls();
      try {
        const r = await fn();
        if (r && r.message) UI.notice(r.message);
        await this.refresh();
      } catch (e) {
        UI.notice(e.message, true);
      } finally {
        this.busy = false;
        this.controls();
        this.accounts();
      }
    },
  };
})();
