"""Twitch Dark Studio. Opening the UI reads local files only.

OAuth, worker launch and connected modes always need an explicit user action.
The periodic fragment reads public worker IPC; it never creates an API client.
"""
from __future__ import annotations

from dataclasses import replace
from datetime import datetime
from html import escape
import json
import math
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from twitch_audience.auth import AudienceAuth, AuthError, AuthSettings, slot_token_path
from twitch_audience.config import AudienceConfig, SLOT_IDS, load_config, save_config
from twitch_audience.service import (WorkerError, pause_worker, read_feed, resume_worker,
                                    snapshot, start_worker, stop_worker, submit_cue)

CSS = """<style>
.stApp:has(.st-key-audience_studio) {background:#0E0E10;color:#F4F6EF;font-family:Inter,-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif}
.stApp:has(.st-key-audience_studio) header {background:#0E0E10}
.stApp:has(.st-key-audience_studio) .block-container {padding-top:3.5rem}
.stApp:has(.st-key-audience_studio) [data-testid='stAppDeployButton'] {display:none}
body:has(.st-key-audience_studio) [data-testid='stToastContainer'] {top:auto!important;bottom:1rem!important;right:1rem!important}
.stApp:has(.st-key-audience_studio) aside {background:#121A17;color:#F4F6EF;border-right:1px solid #34473C}
.stApp:has(.st-key-audience_studio) aside p,.stApp:has(.st-key-audience_studio) aside label {color:#F4F6EF}
.st-key-audience_studio {--primary-color:#B8FF5C;color:#F4F6EF;background:transparent}
.st-key-audience_studio h1,.st-key-audience_studio h2,.st-key-audience_studio h3,.st-key-audience_studio p,.st-key-audience_studio label {color:#F4F6EF}
.st-key-audience_studio label p {font-size:.83rem}
.st-key-audience_studio input,.st-key-audience_studio textarea {background:#222225!important;color:#F4F6EF!important;-webkit-text-fill-color:#F4F6EF}
.st-key-audience_studio input:disabled,.st-key-audience_studio textarea:disabled {-webkit-text-fill-color:#B7C5BC;opacity:1}
.st-key-audience_studio input::placeholder,.st-key-audience_studio textarea::placeholder {color:#B7C5BC!important;-webkit-text-fill-color:#B7C5BC}
.st-key-audience_studio button {border-radius:8px;color:#F4F6EF;border-color:#3E3E43;min-height:2.5rem;font-size:.82rem}
.st-key-audience_studio button:focus-visible,.st-key-audience_studio input:focus-visible,.st-key-audience_studio textarea:focus-visible {outline:2px solid #B8FF5C;outline-offset:2px}
.st-key-audience_studio button[kind='primary'] {background:#B8FF5C!important;border-color:#B8FF5C!important;color:#FFF!important}
.st-key-audience_studio button[kind='primary'] p {color:#FFF!important}
.st-key-audience_studio button[kind='primary']:hover {background:#91D63F!important;border-color:#91D63F!important}
.st-key-audience_studio button:disabled {opacity:.5}
.st-key-audience_studio [role='tablist'] {gap:2px;border-bottom:1px solid #34473C}
.st-key-audience_studio [role='tab'] {font-size:.76rem;padding:.3rem .45rem;white-space:nowrap}
.st-key-audience_studio [role='tab'][aria-selected='true'] {color:#B8FF5C;background:rgba(184,255,92,.12)}
.st-key-audience_studio [data-baseweb='tab-highlight'] {background-color:#B8FF5C!important}
.st-key-audience_studio [role='progressbar'] > div {background-color:#B8FF5C!important}
.st-key-audience_studio input[type='checkbox'],.st-key-audience_studio input[type='radio'] {accent-color:#B8FF5C}
.st-key-audience_deck,.st-key-audience_chat,.st-key-audience_cue_card {background:#121A17;border:1px solid #34473C!important;border-radius:12px;padding:16px}
.st-key-audience_slot_1,.st-key-audience_slot_2,.st-key-audience_slot_3 {background:#121A17;border-color:#34473C!important;border-radius:12px}
.st-key-audience_live_warning {background:rgba(255,179,0,.04);border:1px solid rgba(255,179,0,.5)!important;border-radius:12px}
.audience-top {display:flex;align-items:center;justify-content:space-between;gap:16px;min-height:44px;margin-bottom:10px}
.audience-brand {display:flex;align-items:center;gap:12px;min-width:0}
.audience-logo {display:grid;place-items:center;width:40px;height:40px;background:#B8FF5C;color:#FFF;border-radius:11px;font-size:24px;font-weight:800;flex-shrink:0;box-shadow:0 0 25px rgba(184,255,92,.15)}
.audience-heading h1 {font-size:1.15rem!important;letter-spacing:-.03em;padding:0!important;line-height:1.25;font-weight:700;margin:0}
.audience-channel {color:#B7C5BC;font-size:.77rem;line-height:1.8}
.audience-header-status {display:flex;align-items:center;gap:12px;flex-shrink:0}
.audience-pill {display:inline-flex;align-items:center;gap:6px;padding:5px 9px;border-radius:999px;font-size:.65rem;font-weight:700;letter-spacing:.04em;white-space:nowrap}
.audience-pill::before {content:'';height:6px;width:6px;display:inline-block;border-radius:50%;background:currentColor}
.audience-pill.green {color:#00E676;background:rgba(0,230,118,.14)}
.audience-pill.amber {color:#FFB300;background:rgba(255,179,0,.14)}
.audience-pill.red {color:#FF4B4B;background:rgba(255,75,75,.14)}
.audience-counter,.audience-time {font-family:'JetBrains Mono','Cascadia Code',monospace;font-variant-numeric:tabular-nums;color:#B7C5BC;font-size:.75rem}
.audience-section {display:flex;justify-content:space-between;gap:8px;align-items:center;color:#B7C5BC;font-size:.67rem;font-weight:600;letter-spacing:.12em;margin:12px 0 14px}
.audience-section strong {color:#F4F6EF;font-weight:600}
.audience-chat {color:#F4F6EF;font-size:.88rem;line-height:1.7;overflow-wrap:anywhere}
.audience-chat-row {padding:8px 0;border-bottom:1px solid rgba(255,255,255,.035);animation:audience-enter .2s ease-out}
.audience-chat-row:last-child {border-bottom:0}
.audience-chat-row .audience-time {display:inline-block;width:43px;font-size:.68rem;color:#B7C5BC;vertical-align:baseline}
.audience-name {font-weight:700;margin-right:5px}
.audience-message {color:#F4F6EF;white-space:normal}
.audience-reply {font-size:.72rem;color:#B7C5BC;padding-left:43px;line-height:1.5}
.audience-streamer {font-size:.55rem;padding:2px 4px;border-radius:3px;color:#D8FFB1;background:rgba(184,255,92,.25);margin-right:5px;vertical-align:middle;font-weight:700}
.audience-empty {min-height:402px;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;gap:10px}
.audience-empty-symbol {color:#B8FF5C;font-size:2.2rem;background:rgba(184,255,92,.1);width:64px;height:64px;border-radius:18px;display:grid;place-items:center;margin-bottom:4px}
.audience-empty strong {color:#F4F6EF;font-size:1rem;font-weight:600}
.audience-empty span {color:#B7C5BC;font-size:.8rem;max-width:300px;line-height:1.7}
.audience-account {display:flex;gap:10px;align-items:center;min-height:35px;margin-bottom:8px}
.audience-account-dot {width:8px;height:8px;border-radius:50%;flex-shrink:0;background:#71717A}
.audience-account-dot.connected {background:#00E676;box-shadow:0 0 9px rgba(0,230,118,.2)}
.audience-account-dot.pending {background:#FFB300}
.audience-account-title {font-size:.82rem;font-weight:600;color:#F4F6EF}
.audience-account-sub {color:#B7C5BC;font-size:.68rem;margin-top:2px}
.audience-footnote {font-size:.74rem;color:#B7C5BC;line-height:1.7;margin-top:10px}
.audience-context {color:#B7C5BC;font-size:.77rem;border-left:2px solid #B8FF5C;padding-left:10px;margin:2px 0 12px;line-height:1.7;overflow-wrap:anywhere}
.audience-mode-note {color:#FFB300;font-size:.75rem;line-height:1.65}
@keyframes audience-enter {from {opacity:.6;transform:translateY(3px)} to {opacity:1;transform:translateY(0)}}
@media (prefers-reduced-motion:reduce) {.audience-chat-row {animation:none}}
@media (max-width:1100px) {.audience-header-status {gap:6px}.audience-counter{display:none}.audience-heading h1{font-size:1rem!important}}
@media (max-width:640px) {.audience-top{gap:8px}.audience-pill{font-size:.6rem}.audience-heading h1{font-size:1rem!important}.audience-section{margin-top:4px}}
/* Pastel overrides are local to this page because this CSS is injected after
   the shared stylesheet. Hacker values above remain unchanged without the root attribute. */
[data-theme="pastel-os"] .stApp:has(.st-key-audience_studio),
[data-theme="pastel-os"] .stApp:has(.st-key-audience_studio) header,
[data-theme="pastel-os"] .stApp:has(.st-key-audience_studio) aside,
[data-theme="pastel-os"] .st-key-audience_studio{background:#EFE6FF!important;color:#3B235A!important;font-family:"Be Vietnam Pro","Segoe UI",Arial,sans-serif!important}
[data-theme="pastel-os"] .stApp:has(.st-key-audience_studio) aside{border-right:2px solid #3B235A!important}
[data-theme="pastel-os"] .st-key-audience_studio :is(h1,h2,h3,p,label,span,div,small){color:#3B235A!important;-webkit-text-fill-color:#3B235A!important}
[data-theme="pastel-os"] .st-key-audience_studio :is(input,textarea){background:#FAF6EB!important;border:2px solid #3B235A!important;color:#3B235A!important;-webkit-text-fill-color:#3B235A!important;box-shadow:2px 2px 0 #3B235A!important}
[data-theme="pastel-os"] .st-key-audience_studio button{background:#FAF6EB!important;border:2px solid #3B235A!important;color:#3B235A!important;-webkit-text-fill-color:#3B235A!important;box-shadow:2px 2px 0 #3B235A!important;border-radius:9999px!important}
[data-theme="pastel-os"] .st-key-audience_studio button[kind="primary"]{background:#F2A2C6!important;border-color:#3B235A!important;color:#3B235A!important}
[data-theme="pastel-os"] .st-key-audience_studio [role="tablist"]{border-bottom:2px solid #3B235A!important}
[data-theme="pastel-os"] .st-key-audience_studio [role="tab"]{background:#EFE6FF!important;color:#3B235A!important}
[data-theme="pastel-os"] .st-key-audience_studio [role="tab"][aria-selected="true"]{background:#FAF6EB!important;color:#3B235A!important}
[data-theme="pastel-os"] .st-key-audience_studio [data-baseweb="tab-highlight"]{background:#F2A2C6!important;height:4px!important}
[data-theme="pastel-os"] .st-key-audience_deck,[data-theme="pastel-os"] .st-key-audience_cue_card,[data-theme="pastel-os"] .st-key-audience_chat{background:#FAF6EB!important;border:2px solid #3B235A!important;color:#3B235A!important;box-shadow:4px 4px 0 #3B235A!important;overflow:visible!important}
[data-theme="pastel-os"] .st-key-audience_slot_1,[data-theme="pastel-os"] .st-key-audience_slot_2,[data-theme="pastel-os"] .st-key-audience_slot_3{background:#EFE6FF!important;border:2px solid #3B235A!important;color:#3B235A!important;box-shadow:2px 2px 0 #3B235A!important}
[data-theme="pastel-os"] .st-key-audience_slot_1 :is(*),[data-theme="pastel-os"] .st-key-audience_slot_2 :is(*),[data-theme="pastel-os"] .st-key-audience_slot_3 :is(*){color:#3B235A!important;-webkit-text-fill-color:#3B235A!important}
[data-theme="pastel-os"] .audience-pill.green,[data-theme="pastel-os"] .audience-pill.amber,[data-theme="pastel-os"] .audience-pill.red{background:#EFE6FF!important;color:#3B235A!important;border:2px solid #3B235A!important}
[data-theme="pastel-os"] .audience-logo{background:#F2A2C6!important;color:#3B235A!important;box-shadow:2px 2px 0 #3B235A!important}
[data-theme="pastel-os"] .audience-account-dot{background:#EFE6FF!important;border:1.5px solid #3B235A!important;box-shadow:none!important}
[data-theme="pastel-os"] .audience-account-dot.connected{background:#F2A2C6!important}
[data-theme="pastel-os"] .audience-account-dot.pending{background:#C7A8FF!important}
</style>"""


@st.cache_resource(max_entries=1)
def auth_manager() -> AudienceAuth:
    """No caller invokes this factory until the user clicks Connect OAuth."""
    return AudienceAuth(AuthSettings.from_env())


def local_auth_snapshot(slot_id: str) -> dict:
    """Bounded, read-only metadata: no client ID needed and no lock file writes."""
    empty = {"slot_id": slot_id, "status": "idle", "connected": False, "login": "", "user_id": ""}
    if slot_id not in SLOT_IDS:
        return empty
    manager = st.session_state.get("audience_auth_manager")
    if manager is not None:
        try:
            value = manager.snapshot(slot_id)
            if value.get("status") == "pending":
                return {**empty, "status": "pending"}
        except (AuthError, OSError, ValueError):
            return {**empty, "status": "error"}
    try:
        path = slot_token_path(slot_id)
        if path.stat().st_size > 65536:
            raise ValueError
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise ValueError
        if not raw.get("access_token"):
            return empty
        login, user_id = raw.get("login"), raw.get("user_id")
        if (not isinstance(login, str) or not re.fullmatch(r"[a-z0-9_]{1,25}", login)
                or not isinstance(user_id, str) or not re.fullmatch(r"[0-9]{1,32}", user_id)):
            raise ValueError
        return {"slot_id": slot_id, "status": "connected", "connected": True, "login": login, "user_id": user_id}
    except FileNotFoundError:
        return empty
    except (OSError, ValueError, TypeError):
        return {**empty, "status": "error"}


def _text(value: object, maximum: int = 2000) -> str:
    return value[:maximum] if isinstance(value, str) else ""


def _color(value: object) -> str:
    return value if isinstance(value, str) and re.fullmatch(r"#[0-9A-Fa-f]{6}", value) else "#B7C5BC"


def render_chat_html(feed: object, config: AudienceConfig | None = None, accounts: list | None = None) -> str:
    """Escape every dynamic string; only validated hex colors enter CSS values."""
    rows = []
    colors = {slot.display_name: _color(slot.color_hex) for slot in config.slots} if config else {}
    slot_colors = {slot.slot_id: _color(slot.color_hex) for slot in config.slots} if config else {}
    user_colors = {row.get("user_id"): slot_colors[row["slot_id"]]
                   for row in accounts if isinstance(row, dict) and row.get("slot_id") in slot_colors
                   and isinstance(row.get("user_id"), str) and re.fullmatch(r"[0-9]{1,32}", row["user_id"])} if isinstance(accounts, list) else {}
    for record in feed[-15:] if isinstance(feed, list) else []:
        if not isinstance(record, dict):
            continue
        content, name = _text(record.get("content"), 2000), _text(record.get("sender_name"), 60)
        if not content or not name:
            continue
        stamp = record.get("timestamp")
        try:
            if type(stamp) not in (int, float) or not math.isfinite(stamp):
                raise ValueError
            label = datetime.fromtimestamp(stamp).strftime("%H:%M")
        except (OverflowError, OSError, ValueError):
            label = "--:--"
        reply = _text(record.get("reply_to_name"), 60)
        reply_html = f'<div class="audience-reply"> Trả lời @{escape(reply)}</div>' if reply else ""
        badge = '<span class="audience-streamer">STREAMER</span>' if record.get("role") == "streamer" else ""
        color = user_colors.get(record.get("sender_id"), colors.get(name, _color(record.get("color_hex")))) if record.get("role") == "bot" else _color(record.get("color_hex"))
        rows.append(f'<div class="audience-chat-row">{reply_html}<time class="audience-time">{label}</time>{badge}'
                    f'<span class="audience-name" style="color:{color}">{escape(name)}:</span>'
                    f'<span class="audience-message">{escape(" ".join(content.split()))}</span></div>')
    if not rows:
        return ('<div class="audience-empty"><div class="audience-empty-symbol" aria-hidden="true">◈</div>'
                '<strong>Phòng chat đang chờ bạn.</strong><span>Bấm Start để mô phỏng 3 nhân vật. '
                'Chế độ mặc định chạy offline, không gọi GPU hay gửi chat Twitch.</span></div>')
    return '<div class="audience-chat" role="log" aria-label="Tin nhắn trong phòng chat">' + "".join(rows) + '</div>'


def _number(value: object, default: float = 0) -> float:
    return float(value) if type(value) in (int, float) and 0 <= value <= 1e9 else default


def _header_html(state: dict, config: AudienceConfig) -> str:
    active = state.get("running") is True
    phase = state.get("state", "stopped")
    if not active:
        badge, color = ("ERROR", "red") if phase == "error" else ("STOPPED", "red")
    elif phase == "paused":
        badge, color = "PAUSED", "amber"
    elif phase == "stopping":
        badge, color = "STOPPING", "amber"
    elif phase == "starting":
        badge, color = "STARTING", "amber"
    elif state.get("mode") != "live":
        badge, color = "DRY-RUN", "amber"
    elif phase == "resting":
        badge, color = "LIVE - RESTING", "amber"
    else:
        badge, color = "LIVE - BURST", "green"
    channel = _text(state.get("target_channel") if active else config.target_channel, 25)
    channel = f"#{channel}" if channel else "Chưa chọn kênh · mô phỏng local"
    count = int(_number(state.get("messages_session")))
    maximum = int(_number(state.get("max_messages_per_session"), config.max_messages_per_session)) if active else config.max_messages_per_session
    return (f'<div class="audience-top"><div class="audience-brand"><span class="audience-logo" aria-hidden="true">◈</span>'
            f'<div class="audience-heading"><h1>Virtual Audience Studio</h1><div class="audience-channel">{escape(channel)}</div></div></div>'
            f'<div class="audience-header-status"><span class="audience-pill {color}">{badge}</span>'
            f'<span class="audience-counter">{count}/{maximum} msgs</span></div></div>')


def _notice(message: str, *, error: bool = False) -> None:
    st.toast(message, icon="⚠️" if error else "✅")
    st.session_state["audience_error"] = message if error else ""


def _initialize(config: AudienceConfig) -> None:
    if st.session_state.pop("audience_reset_consent", False):
        st.session_state["audience_live_ack"] = False
    defaults = {"audience_channel": config.target_channel, "audience_game": config.game_name,
                "audience_title": config.stream_title, "audience_live_ack": False, "audience_listen": False,
                "audience_burst": (config.burst_min_msgs, config.burst_max_msgs),
                "audience_interval": (float(config.min_interval_s), float(config.max_interval_s)),
                "audience_rest": (float(config.rest_min_minutes), float(config.rest_max_minutes)),
                "audience_max_messages": config.max_messages_per_session,
                "audience_max_duration": float(config.max_duration_minutes),
                "audience_blocked_terms": "\n".join(config.blocked_terms)}
    for slot in config.slots:
        prefix = f"audience_{slot.slot_id}"
        defaults.update({f"{prefix}_name": slot.display_name, f"{prefix}_color": slot.color_hex,
                         f"{prefix}_personality": slot.personality, f"{prefix}_enabled": slot.enabled,
                         f"{prefix}_weight": float(slot.weight)})
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def _draft(config: AudienceConfig, *, live: bool = False) -> AudienceConfig:
    values = st.session_state
    burst, interval, rest = values["audience_burst"], values["audience_interval"], values["audience_rest"]
    slots = []
    for slot in config.slots:
        key = f"audience_{slot.slot_id}"
        slots.append(replace(slot, display_name=values[f"{key}_name"].strip(),
                             color_hex=values[f"{key}_color"], personality=values[f"{key}_personality"].strip(),
                             enabled=values[f"{key}_enabled"], weight=values[f"{key}_weight"]))
    result = replace(config, target_channel=values["audience_channel"].strip().lower(),
                     game_name=values["audience_game"].strip(), stream_title=values["audience_title"].strip(),
                     dry_run=not live, live_confirmed=live, slots=slots,
                     burst_min_msgs=burst[0], burst_max_msgs=burst[1], min_interval_s=interval[0],
                     max_interval_s=interval[1], rest_min_minutes=rest[0], rest_max_minutes=rest[1],
                     max_messages_per_session=values["audience_max_messages"],
                     max_duration_minutes=values["audience_max_duration"],
                     blocked_terms=[term.strip() for term in values["audience_blocked_terms"].splitlines() if term.strip()]).validated()
    if not any(slot.enabled for slot in result.slots):
        raise ValueError("Bật ít nhất một nhân vật trước khi bắt đầu.")
    return result


def _progress(state: dict, config: AudienceConfig) -> None:
    active = state.get("running") is True
    count = _number(state.get("messages_session"))
    limit = max(1, _number(state.get("max_messages_per_session"), config.max_messages_per_session)) if active else config.max_messages_per_session
    minutes = _number(state.get("elapsed_s")) / 60
    duration = max(1, _number(state.get("max_duration_minutes"), config.max_duration_minutes)) if active else config.max_duration_minutes
    st.progress(min(1.0, count / limit), text=f"Tin nhắn · {int(count)}/{int(limit)}")
    st.progress(min(1.0, minutes / duration), text=f"Thời lượng · {minutes:.1f}/{duration:g} phút")
    if active:
        if state.get("state") == "resting":
            note = f"Nghỉ còn {int(_number(state.get('rest_remaining_s')))} giây · không gọi model."
        elif state.get("state") == "paused":
            note = "Đã tạm dừng · không nhận lượt gọi model mới."
        elif state.get("inflight") is True:
            note = "Đang xử lý một lượt · Stop sẽ chờ request này kết thúc."
        else:
            note = f"Lượt tiếp theo sau {int(_number(state.get('next_turn_in_s')))} giây."
        st.caption(note)


def _monitor(config: AudienceConfig, initial: dict, header_slot, chat_slot, progress_slot, context_slot) -> None:
    @st.fragment(run_every=2 if initial.get("running") is True else None)
    def refresh():
        state = snapshot()
        feed = read_feed()
        # A real lifecycle change refreshes controls once, rather than polling clients.
        lifecycle_changed = ((state.get("running") is True) != (initial.get("running") is True)
                             or ((state.get("state") in {"paused", "stopping"}) != (initial.get("state") in {"paused", "stopping"})))
        context_changed = (state.get("running") is True and state.get("connection_mode") == "twitch"
                           and any(_text(state.get(key), limit) != _text(initial.get(key), limit)
                                   for key, limit in (("game_name", 200), ("stream_title", 500))))
        if lifecycle_changed or context_changed:
            st.rerun()
        header_slot.markdown(_header_html(state, config), unsafe_allow_html=True)
        with chat_slot.container():
            with st.container(height=460, border=True, key="audience_chat", autoscroll=True):
                st.markdown(render_chat_html(feed, config, state.get("accounts")), unsafe_allow_html=True)
        with progress_slot.container():
            _progress(state, config)
        context = []
        if state.get("running") is True and state.get("connection_mode") == "twitch":
            game, title = _text(state.get("game_name"), 200), _text(state.get("stream_title"), 500)
            if game: context.append(escape(game))
            if title: context.append(escape(title))
        context_slot.markdown('<div class="audience-context">' + '<br>'.join(context) + '</div>' if context else '', unsafe_allow_html=True)
    refresh()


def _safe_oauth_url(value: object) -> bool:
    if not isinstance(value, str) or len(value) > 4096:
        return False
    try:
        parsed = urlsplit(value)
        return (parsed.scheme == "https" and parsed.netloc == "id.twitch.tv"
                and parsed.path == "/oauth2/authorize" and not parsed.fragment)
    except ValueError:
        return False


def _accounts(running: bool) -> None:
    for index, slot_id in enumerate(SLOT_IDS, 1):
        account = local_auth_snapshot(slot_id)
        connected = account.get("connected") is True
        status = account.get("status")
        login = _text(account.get("login"), 25)
        title = f"@{login}" if connected and login else "Đang chờ OAuth" if status == "pending" else "Chưa kết nối"
        sub = f"Slot {index} · " + ("Đã kết nối local" if connected else "Hoàn tất trong trình duyệt" if status == "pending" else "OAuth 2.0 + PKCE")
        with st.container(border=True, key=f"audience_{slot_id}"):
            marker = "connected" if connected else "pending" if status == "pending" else ""
            st.markdown(f'<div class="audience-account"><span class="audience-account-dot {marker}" aria-hidden="true"></span>'
                        f'<div><div class="audience-account-title">{escape(title)}</div><div class="audience-account-sub">{sub}</div></div></div>', unsafe_allow_html=True)
            action = st.button("Ngắt kết nối" if connected else "Kết nối OAuth", key=f"audience_{'disconnect' if connected else 'connect'}_{slot_id}",
                               disabled=running, width="stretch")
            if action:
                try:
                    manager = auth_manager()
                    st.session_state["audience_auth_manager"] = manager
                    if connected:
                        manager.disconnect_slot(slot_id)
                        st.session_state.pop("audience_oauth_url", None)
                        _notice(f"Đã ngắt kết nối Slot {index}.")
                    else:
                        url = manager.start_oauth_flow(slot_id)
                        if not _safe_oauth_url(url):
                            raise AuthError("Invalid authorization URL")
                        st.session_state["audience_oauth_url"] = (slot_id, url)
                        _notice(f"Slot {index} sẵn sàng đăng nhập. Mở liên kết Twitch bên dưới.")
                    st.rerun()
                except (AuthError, OSError, ValueError, RuntimeError):
                    _notice("Không chuẩn bị được OAuth. Kiểm tra TWITCH_CLIENT_ID, redirect localhost và cổng 8765 trong .env.", error=True)
        url_record = st.session_state.get("audience_oauth_url")
        if isinstance(url_record, tuple) and len(url_record) == 2 and url_record[0] == slot_id and not connected and _safe_oauth_url(url_record[1]):
            st.link_button(f"Mở Twitch · Slot {index}", url_record[1], width="stretch", disabled=running)
            st.caption("Đăng nhập đúng tài khoản bot trong trình duyệt riêng tư. Hoàn tất rồi bấm Cập nhật tài khoản.")
    if st.button("Cập nhật tài khoản", key="audience_refresh_accounts", width="stretch"):
        st.rerun()
    st.caption("Token nằm riêng trong .secrets/. Danh tính được Twitch xác minh khi Start kết nối.")


def _personas(config: AudienceConfig, running: bool, context_slot) -> None:
    st.text_input("Target Channel Username", key="audience_channel", max_chars=25, placeholder="ten_kenh_twitch", disabled=running)
    context_slot.empty()
    pair = st.columns(2)
    pair[0].text_input("Game", key="audience_game", max_chars=200, disabled=running)
    pair[1].text_input("Title", key="audience_title", max_chars=500, disabled=running)
    st.caption("Live/Listen tự lấy Game & Title từ Twitch. Dữ liệu đang chạy hiện phía trên; bản nháp này dùng cho phiên tiếp theo.")
    for index, slot in enumerate(config.slots, 1):
        prefix = f"audience_{slot.slot_id}"
        with st.expander(f"{index:02d} · {slot.display_name}"):
            st.checkbox("Cho nhân vật tham gia", key=f"{prefix}_enabled", disabled=running)
            name, color = st.columns([3, 1])
            name.text_input("Tên hiển thị", key=f"{prefix}_name", max_chars=60, disabled=running)
            color.color_picker("Màu nick", key=f"{prefix}_color", disabled=running)
            st.text_area("Tính cách", key=f"{prefix}_personality", max_chars=2000, height=110, disabled=running)
            st.number_input("Trọng số nói", min_value=0.0, max_value=100.0, step=0.1, key=f"{prefix}_weight", disabled=running)
    st.text_area("Từ/cụm từ chặn (mỗi dòng một mục)", key="audience_blocked_terms", max_chars=20000, height=90, disabled=running)


def _cost(config: AudienceConfig, running: bool, progress_slot) -> None:
    progress_slot.empty()
    st.slider("Tin nhắn mỗi đợt Burst", min_value=1, max_value=20, step=1, key="audience_burst", disabled=running)
    st.slider("Khoảng cách giữa tin nhắn (giây)", min_value=15.0, max_value=3600.0, step=1.0, key="audience_interval", disabled=running)
    st.slider("Thời gian Rest (phút)", min_value=2.0, max_value=120.0, step=1.0, key="audience_rest", disabled=running)
    a, b = st.columns(2)
    a.number_input("Tối đa tin / phiên", min_value=1, max_value=200, step=1, key="audience_max_messages", disabled=running)
    b.number_input("Tối đa phút / phiên", min_value=1.0, max_value=1440.0, step=1.0, key="audience_max_duration", disabled=running)
    st.checkbox("Nghe chat Twitch trong dry-run", key="audience_listen", disabled=running,
                help="Chỉ khi bấm Start: kết nối Twitch để đọc chat. Không gọi Modal và không gửi tin.")
    with st.container(border=True, key="audience_live_warning"):
        st.checkbox("Bật Live Mode (Gửi tin thật lên Twitch)", key="audience_live_ack", disabled=running)
        st.markdown('<div class="audience-mode-note">LIVE gọi GPU Modal và gửi chat công khai bằng tài khoản đã kết nối. '
                    'Xác nhận chỉ dùng cho lần Start kế tiếp. Giữ Shared Chat tắt và spending limit đã đặt trên Modal.</div>', unsafe_allow_html=True)
    st.caption("Mặc định: mô phỏng offline · 0 request Modal · 0 tin gửi Twitch. Giới hạn phiên không thay thế spending limit.")


def render_audience() -> None:
    """Render the isolated studio; navigation alone cannot trigger remote work."""
    try:
        config = load_config()
        config_error = False
    except ValueError:
        config, config_error = AudienceConfig(), True
    _initialize(config)
    state = snapshot()
    running = state.get("running") is True
    if running and state.get("connection_mode") == "twitch":
        # Twitch context belongs in the visible fields too, without persisting
        # it or overwriting the editable offline draft on ordinary navigation.
        st.session_state["audience_game"] = _text(state.get("game_name"), 200)
        st.session_state["audience_title"] = _text(state.get("stream_title"), 500)
    st.markdown(CSS, unsafe_allow_html=True)
    with st.container(key="audience_studio"):
        if config_error:
            st.error("Không đọc được cấu hình Audience. Đang hiển thị bản nháp dry-run; kiểm tra file trước khi lưu đè.")
        if st.session_state.get("audience_error"):
            st.error(st.session_state["audience_error"])
        if state.get("last_error_code"):
            st.error("Worker đã dừng do lỗi. Xem hướng dẫn worker và kiểm tra OAuth/cấu hình trước khi Start lại.")
        title, start, pause, stop = st.columns([5.5, 1, 1, 1], vertical_alignment="center")
        with title:
            header_slot = st.empty()
        start_clicked = start.button("Start", key="audience_start", type="primary", width="stretch", disabled=running or config_error)
        pause_clicked = pause.button("Resume" if state.get("state") == "paused" else "Pause", key="audience_pause", width="stretch", disabled=not running or state.get("state") in {"stopping", "starting"})
        stop_clicked = stop.button("Stop", key="audience_stop", width="stretch", disabled=not running)
        left, right = st.columns([65, 35], gap="medium")
        with left:
            st.markdown('<div class="audience-section"><strong>LIVE CHAT MONITOR</strong><span>LOCAL FEED / 15 TIN</span></div>', unsafe_allow_html=True)
            chat_slot = st.empty()
            with st.container(border=True, key="audience_cue_card"):
                st.markdown('<div class="audience-section"><strong>QUICK CUE</strong><span>NGỮ CẢNH CHO LƯỢT KẾ TIẾP</span></div>', unsafe_allow_html=True)
                with st.form("audience_cue_form", clear_on_submit=True, border=False):
                    cue, send = st.columns([5, 1], vertical_alignment="bottom")
                    cue.text_input("Tình huống vừa xảy ra", key="audience_cue", max_chars=600, placeholder="Vừa thắng boss, cả đội còn đúng 1 HP", disabled=not running)
                    cue_clicked = send.form_submit_button("Gửi", key="audience_send_cue", width="stretch", disabled=not running)
            st.markdown('<div class="audience-footnote">Worker chạy độc lập. Đóng trang không dừng phiên — bấm Stop để kết thúc. '
                        'Chat chỉ được đọc từ file local; mở Studio không đánh thức GPU.</div>', unsafe_allow_html=True)
        with right:
            st.markdown('<div class="audience-section"><strong>CONTROL DECK</strong><span>3 ACCOUNT SLOTS</span></div>', unsafe_allow_html=True)
            with st.container(border=True, key="audience_deck"):
                accounts, personas, cost = st.tabs(["Tài khoản (3)", "Nhân vật & Kênh", "Nhịp & Chi phí"])
                with accounts:
                    _accounts(running)
                with personas:
                    context_slot = st.empty()
                    _personas(config, running, context_slot)
                with cost:
                    progress_slot = st.empty()
                    _cost(config, running, progress_slot)
                save_clicked = st.button("Lưu cấu hình", key="audience_save", width="stretch", disabled=running)
                st.caption("Save lưu bản nháp dry-run. Start dùng toàn bộ thiết lập hiện tại, kể cả thay đổi chưa Save.")
        _monitor(config, state, header_slot, chat_slot, progress_slot, context_slot)
        try:
            if stop_clicked:
                stop_worker()
                _notice("Đã yêu cầu dừng. Worker sẽ bỏ lượt đang chờ và chờ request hiện tại kết thúc.")
                st.session_state["audience_reset_consent"] = True
                st.rerun()
            if pause_clicked:
                if state.get("state") == "paused":
                    resume_worker()
                    _notice("Đã yêu cầu tiếp tục phiên.")
                else:
                    pause_worker()
                    _notice("Đã yêu cầu tạm dừng.")
                st.rerun()
            if cue_clicked:
                cue_text = st.session_state.get("audience_cue", "")
                if not isinstance(cue_text, str) or not cue_text.strip():
                    raise ValueError("Quick Cue trống.")
                submit_cue(cue_text)
                _notice("Đã gửi Quick Cue cho lượt kế tiếp.")
            if save_clicked:
                current = _draft(config)
                save_config(current)
                _notice("Đã lưu cấu hình dry-run cho phiên tiếp theo.")
                st.session_state["audience_reset_consent"] = True
                st.rerun()
            if start_clicked:
                live = st.session_state["audience_live_ack"] is True
                # Consume consent even if validation or the launch fails. A retry
                # must be a new explicit decision, never persisted authorization.
                st.session_state["audience_reset_consent"] = True
                listen = st.session_state["audience_listen"] is True
                current = _draft(config, live=live)
                if live or listen:
                    if not current.target_channel:
                        raise ValueError("Nhập tên kênh trước khi kết nối Twitch.")
                    enabled = [slot for slot in current.slots if slot.enabled]
                    if not any(local_auth_snapshot(slot.slot_id).get("connected") is True for slot in enabled):
                        raise ValueError("Kết nối OAuth cho ít nhất một slot đang bật trước khi Start Twitch.")
                save_config(current)
                start_worker(listen=listen and not live, allow_live=live)
                _notice("Đã gửi yêu cầu Start LIVE." if live else "Đã gửi yêu cầu Start dry-run (chỉ nghe Twitch)." if listen else "Đã gửi yêu cầu Start mô phỏng offline.")
                st.session_state["audience_reset_consent"] = True
                st.rerun()
        except ValueError:
            _notice("Thiết lập chưa hợp lệ. Kiểm tra tên kênh, nhân vật, giới hạn phiên và OAuth cho chế độ kết nối.", error=True)
            if st.session_state.get("audience_reset_consent"):
                st.rerun()
        except (OSError, AuthError, WorkerError, RuntimeError):
            _notice("Không hoàn tất thao tác. Kiểm tra cấu hình, OAuth và quyền ghi thư mục local theo hướng dẫn.", error=True)
            if st.session_state.get("audience_reset_consent"):
                st.rerun()

