"""Explicit worker lifecycle: offline dry-run by default, no import-time I/O.

Connected mode runs one async receiver, one model/engine consumer thread and
one responsive control monitor. All network-bearing factories are injectable.
"""
from __future__ import annotations
import asyncio
from collections import deque
from dataclasses import asdict, dataclass, replace
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import threading
import time
import uuid
from filelock import FileLock, Timeout
from .auth import AuthError
from .config import ROOT, SLOT_IDS, atomic_write, load_config
from .orchestrator import LLM_TIMEOUT_S, Orchestrator, RoomMessage

POLL_S = .1
PUBLISH_INTERVAL_S = .5
CHANNEL_REFRESH_S = 900
IDENTITY_REFRESH_S = 3500
MAX_CUE_BYTES = 131072
MAX_CUES = 32
MAX_FEED_BYTES = 262144
MAX_MODEL_CHARS = 16384
_STATES = {"starting", "running", "resting", "paused", "stopping", "stopped", "error"}
_ERRORS = {
    "invalid_config": "Cấu hình Audience không hợp lệ; kiểm tra file cấu hình.",
    "live_unconfirmed": "LIVE cần cấu hình xác nhận và thao tác cho phép LIVE mới.",
    "auth_error": "Tài khoản Twitch chưa hợp lệ; kiểm tra OAuth từng slot.",
    "auth_revoked": "Quyền Twitch bị thu hồi; kết nối lại slot.",
    "shared_chat_active": "Shared Chat đang bật; không chạy LIVE.",
    "shared_chat_check_failed": "Không xác nhận được Shared Chat; không gọi model hoặc gửi tin.",
    "runtime_io_error": "Không đọc/ghi được trạng thái local; worker đã yêu cầu dừng.",
    "receiver_stopped": "Listener Twitch đã dừng; worker không tự gửi tiếp.",
    "model_output_too_large": "Đầu ra model vượt giới hạn; không gửi tin.",
    "worker_error": "Worker không thể tiếp tục; kiểm tra cấu hình và hướng dẫn.",
}
_MESSAGES = {"starting": "Worker đang khởi động.", "running": "Worker đang hoạt động theo nhịp cấu hình.",
             "resting": "Đang nghỉ; không gọi model.", "paused": "Worker đang tạm dừng.",
             "stopping": "Đang dừng; chờ lời gọi hiện tại kết thúc.", "stopped": "Worker đã dừng.",
             "error": "Worker đã dừng do lỗi; xem mã lỗi an toàn."}
_REASONS = {"", "manual_stop", "duration_cap", "message_cap", "attempt_cap", "auth_error", "auth_revoked",
            "shared_chat_active", "shared_chat_check_failed", "runtime_io_error", "worker_error", "receiver_stopped", "no_slots"}

class WorkerError(RuntimeError):
    def __init__(self, code="worker_error"):
        self.code = code if isinstance(code, str) and code in _ERRORS else "worker_error"
        super().__init__(_ERRORS[self.code])

@dataclass(frozen=True)
class WorkerPaths:
    root: Path = ROOT
    def __post_init__(self): object.__setattr__(self, "root", Path(self.root).resolve())
    @property
    def config_file(self): return self.root / "config/twitch_audience.json"
    @property
    def runtime(self): return self.root / "artifacts/audience"
    @property
    def worker_lock(self): return self.runtime / "worker.lock"
    @property
    def launch_lock(self): return self.runtime / "launch.lock"
    @property
    def status_file(self): return self.runtime / "status.json"
    @property
    def events_file(self): return self.runtime / "events.jsonl"
    @property
    def stop_marker(self): return self.runtime / "stop.marker"
    @property
    def pause_marker(self): return self.runtime / "pause.marker"
    @property
    def cue_file(self): return self.runtime / "cue.jsonl"
    @property
    def cue_lock(self): return self.runtime / "cue.lock"
    @property
    def feed_file(self): return self.runtime / "feed.json"
    @property
    def log_file(self): return self.root / ".logs/audience/worker.log"

def _new_auth():
    from .auth import AudienceAuth, AuthSettings
    return AudienceAuth(AuthSettings.from_env())
def _new_helix(provider):
    from .api import HelixClient
    return HelixClient(provider)
def _new_transport(clients):
    from .api import MultiSlotHelix
    return MultiSlotHelix(clients)
def _new_receiver(*args):
    from .api import EventSubClient
    return EventSubClient(*args)
def _new_llm(**kwargs):
    from local_app.client import ModalLLMClient
    return ModalLLMClient(**kwargs)

@dataclass
class WorkerDependencies:
    auth_factory: object = _new_auth
    helix_factory: object = _new_helix
    transport_factory: object = _new_transport
    receiver_factory: object = _new_receiver
    engine_factory: object = Orchestrator
    llm_factory: object = _new_llm
    clock: object = time.monotonic
    wall_clock: object = time.time

def _paths(paths): return paths if paths is not None else WorkerPaths()
def _number(value, default=0, maximum=1e12):
    return value if type(value) in (int, float) and 0 <= value <= maximum else default
def _identifier(value):
    return value if isinstance(value, str) and re.fullmatch(r"[0-9]{1,32}", value) else ""
def _login(value):
    return value if isinstance(value, str) and re.fullmatch(r"[a-z0-9_]{1,25}", value) else ""
def _text(value, limit):
    if not isinstance(value, str) or len(value) > limit: return ""
    try: value.encode("utf-8")
    except UnicodeError: return ""
    return value
def _json(path, limit):
    try:
        if path.stat().st_size > limit: return None
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError): return None

def _atomic_json(path, value):
    atomic_write(path, json.dumps(value, ensure_ascii=False, allow_nan=False, indent=2) + "\n")

def _metadata(raw):
    raw = raw if isinstance(raw, dict) else {}
    state = raw.get("state") if isinstance(raw.get("state"), str) and raw.get("state") in _STATES else "stopped"
    error = raw.get("last_error_code") if isinstance(raw.get("last_error_code"), str) and raw.get("last_error_code") in _ERRORS else None
    accounts = []
    for item in raw.get("accounts", []) if isinstance(raw.get("accounts"), list) else []:
        if not isinstance(item, dict) or item.get("slot_id") not in SLOT_IDS: continue
        uid, login = _identifier(item.get("user_id")), _login(item.get("login"))
        accounts.append({"slot_id": item["slot_id"], "user_id": uid, "login": login,
                         "connected": item.get("connected") is True and bool(uid and login)})
    data = {"version": 1, "state": state, "mode": "live" if raw.get("mode") == "live" else "dry_run",
            "connection_mode": "twitch" if raw.get("connection_mode") == "twitch" else "offline",
            "pid": raw.get("pid") if type(raw.get("pid")) is int and raw["pid"] > 0 else None,
            "started_at": _number(raw.get("started_at")), "updated_at": _number(raw.get("updated_at")),
            "target_channel": _login(raw.get("target_channel")), "game_name": _text(raw.get("game_name"), 200),
            "stream_title": _text(raw.get("stream_title"), 500),
            "listener_slot_id": raw.get("listener_slot_id") if raw.get("listener_slot_id") in SLOT_IDS else None,
            "ws_connected": raw.get("ws_connected") is True, "accounts": accounts[:3], "last_error_code": error,
            "message": _ERRORS[error] if error else _MESSAGES[state],
            "stop_reason": raw.get("stop_reason") if isinstance(raw.get("stop_reason"), str) and raw.get("stop_reason") in _REASONS else "",
            "max_messages_per_session": _number(raw.get("max_messages_per_session"), 60, 200),
            "max_duration_minutes": _number(raw.get("max_duration_minutes"), 90, 1440), "inflight": raw.get("inflight") is True}
    for key in ("messages_session", "generations_session", "attempts_session", "blocked_session", "errors_session", "dropped_session"):
        data[key] = _number(raw.get(key), 0, 200)
    for key in ("next_turn_in_s", "rest_remaining_s", "elapsed_s"):
        data[key] = _number(raw.get(key), 0, 86400)
    data["burst_remaining"] = _number(raw.get("burst_remaining"), 0, 20)
    return data

def is_running(paths=None):
    paths = _paths(paths)
    if not paths.worker_lock.exists(): return False
    lock = FileLock(str(paths.worker_lock))
    try: lock.acquire(timeout=0)
    except Timeout: return True
    except OSError: return True  # Fail closed on unreadable singleton.
    else: lock.release(); return False

def snapshot(paths=None):
    paths = _paths(paths)
    data = _metadata(_json(paths.status_file, 65536))
    data["running"] = is_running(paths)
    if not data["running"]:
        if data["state"] not in {"error", "stopped"}:
            data["state"] = "stopped"
            data["message"] = _ERRORS[data["last_error_code"]] if data["last_error_code"] else _MESSAGES["stopped"]
        data["ws_connected"] = data["inflight"] = False
    return data

def read_feed(paths=None):
    """Public IPC records only; a renderer must html.escape each field."""
    raw = _json(_paths(paths).feed_file, MAX_FEED_BYTES)
    if not isinstance(raw, list): return []
    now, result = time.time(), []
    for item in raw:
        try:
            if not isinstance(item, dict): continue
            message = RoomMessage(**item).validated()
            for value in asdict(message).values():
                if isinstance(value, str): value.encode("utf-8")
            if now - 600 < message.timestamp <= now + 60: result.append(asdict(message))
        except (ValueError, TypeError): continue
    return result[-15:]

def _cue_records(paths, now):
    try:
        if paths.cue_file.stat().st_size > MAX_CUE_BYTES: return []
        lines = paths.cue_file.read_text(encoding="utf-8").splitlines()
    except (OSError, ValueError): return []
    records = []
    for line in lines:
        try:
            item = json.loads(line)
            if (not isinstance(item, dict) or set(item) != {"id", "timestamp", "text"}
                    or not isinstance(item["id"], str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", item["id"])
                    or type(item["timestamp"]) not in (int, float) or not now - 600 < item["timestamp"] <= now + 60
                    or not isinstance(item["text"], str) or not item["text"].strip() or len(item["text"]) > 600): continue
            records.append(item)
        except (TypeError, ValueError): continue
    return records[-MAX_CUES:]

def _options(config, listen, allow_live):
    if type(listen) is not bool or type(allow_live) is not bool: raise WorkerError("invalid_config")
    config.validated()
    if not any(slot.enabled for slot in config.slots): raise WorkerError("invalid_config")
    if not config.dry_run and (not config.live_confirmed or not allow_live): raise WorkerError("live_unconfirmed")
    if (listen or not config.dry_run) and not config.target_channel: raise WorkerError("invalid_config")

def start_worker(paths=None, *, config_path=None, listen=False, allow_live=False):
    paths = _paths(paths)
    try:
        config_file = Path(config_path).resolve() if config_path is not None else paths.config_file
        _options(load_config(config_file), listen, allow_live)
        paths.runtime.mkdir(parents=True, exist_ok=True)
        with FileLock(str(paths.launch_lock), timeout=3):
            if is_running(paths): return "Worker đã chạy; không tạo tiến trình trùng."
            paths.log_file.parent.mkdir(parents=True, exist_ok=True)
            args = [sys.executable, "-m", "twitch_audience", "--root", str(paths.root), "run", "--config", str(config_file)]
            if listen: args.append("--listen")
            if allow_live: args.append("--live")
            options = {"cwd": ROOT, "stdin": subprocess.DEVNULL, "close_fds": True}
            if os.name == "nt":
                options["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
            else: options["start_new_session"] = True
            with paths.log_file.open("a", encoding="utf-8") as log:
                process = subprocess.Popen(args, stdout=log, stderr=log, **options)
            for _ in range(30):
                if is_running(paths): return "Worker đang chạy. Cập nhật trạng thái để xem nhịp hoạt động."
                code = process.poll()
                if code is not None: return "Worker đã hoàn tất." if code == 0 else "Worker không khởi động được; xem mã lỗi trạng thái."
                time.sleep(.1)
            return "Chưa xác nhận worker khởi động; kiểm tra trạng thái trước khi thử lại."
    except WorkerError: raise
    except ValueError: raise WorkerError("invalid_config") from None
    except (OSError, Timeout): raise WorkerError("runtime_io_error") from None

def stop_worker(paths=None):
    paths = _paths(paths)
    if not is_running(paths): return "Worker đã dừng."
    try: paths.stop_marker.touch()
    except OSError: raise WorkerError("runtime_io_error") from None
    return "Đã yêu cầu dừng; request đang chạy có thể cần chờ kết thúc."

def pause_worker(paths=None):
    paths = _paths(paths)
    if not is_running(paths): return "Worker đã dừng."
    if paths.stop_marker.exists(): return "Worker đang dừng."
    try: paths.pause_marker.touch()
    except OSError: raise WorkerError("runtime_io_error") from None
    return "Đã yêu cầu tạm dừng."

def resume_worker(paths=None):
    paths = _paths(paths)
    if not is_running(paths): return "Worker đã dừng."
    if paths.stop_marker.exists(): return "Worker đang dừng."
    try: paths.pause_marker.unlink(missing_ok=True)
    except OSError: raise WorkerError("runtime_io_error") from None
    return "Đã yêu cầu tiếp tục."

def submit_cue(text, paths=None):
    paths = _paths(paths)
    if not isinstance(text, str) or not text.strip() or len(text) > 600: raise WorkerError("invalid_config")
    try: text.encode("utf-8")
    except UnicodeError: raise WorkerError("invalid_config") from None
    if not is_running(paths) or paths.stop_marker.exists(): raise WorkerError("worker_error")
    try:
        with FileLock(str(paths.cue_lock), timeout=2):
            now = time.time()
            records = _cue_records(paths, now)
            records.append({"id": uuid.uuid4().hex, "timestamp": now, "text": text.strip()})
            atomic_write(paths.cue_file, "".join(json.dumps(item, ensure_ascii=False, allow_nan=False) + "\n" for item in records[-MAX_CUES:]))
    except (OSError, Timeout): raise WorkerError("runtime_io_error") from None
    return "Đã gửi Quick Cue cho worker hiện tại."


class _Worker:
    def __init__(self, paths, deps):
        self.paths, self.deps = paths, deps
        self.stop = threading.Event()
        self._lock, self._publish_lock = threading.RLock(), threading.Lock()
        self._cue_read_lock = threading.Lock()
        self._ready = threading.Event()
        self.started_at = deps.wall_clock()
        self.config = None
        self.engine = self.auth = self.transport = self.listener = self.llm = None
        self.clients, self.identities = {}, {}
        self.consumer = self.monitor = None
        self._events = deque(maxlen=500)
        self._seen_cues = set()
        self._cue_order = deque()
        self.channel_id = ""
        self.listener_slot = None
        self.failed = False
        self.state = "starting"
        self.ws_connected = self.connected_mode = False
        self.last_error_code = None

    def event(self, kind, reason="", slot=""):
        with self._lock:
            self._events.append({"ts": _number(self.deps.wall_clock()), "event_type": kind,
                                 "reason_code": reason, "slot_id": slot})

    def fail(self, error):
        code = (error.code if isinstance(error, WorkerError) else "auth_error" if isinstance(error, AuthError)
                else "runtime_io_error" if isinstance(error, OSError) else "invalid_config" if isinstance(error, ValueError)
                else "worker_error")
        with self._lock:
            self.failed = True
            self.last_error_code = self.last_error_code or code
        self.stop.set()
        if self.engine is not None: self.engine.stop(code)
        self.event("error", self.last_error_code)

    def controls(self):
        if self.paths.stop_marker.exists(): self.stop.set()
        if self.stop.is_set():
            if self.engine is not None: self.engine.stop("manual_stop")
            return False
        if self.engine is not None:
            if self.paths.pause_marker.exists(): self.engine.pause()
            elif self.engine.snapshot().get("state") == "paused": self.engine.resume()
            view = self.engine.snapshot()
            if view.get("state") == "stopped":
                self.stop.set()
                return False
            return view.get("state") != "paused"
        return True

    def publish(self, *, final=False):
        with self._publish_lock:
            with self._lock:
                config = self.config
                payload = {"state": self.state, "pid": os.getpid(), "started_at": self.started_at,
                           "updated_at": self.deps.wall_clock(), "last_error_code": self.last_error_code,
                           "mode": "live" if config is not None and not config.dry_run else "dry_run",
                           "connection_mode": "twitch" if self.connected_mode else "offline",
                           "target_channel": config.target_channel if config else "",
                           "game_name": config.game_name if config else "", "stream_title": config.stream_title if config else "",
                           "listener_slot_id": self.listener_slot, "ws_connected": self.ws_connected,
                           "accounts": [{"slot_id": slot, **identity, "connected": True} for slot, identity in self.identities.items()]}
                events = list(self._events)
            feed = []
            if self.engine is not None:
                view = self.engine.snapshot()
                payload.update(view)
                payload["state"] = "running" if view.get("state") == "burst" else view.get("state")
                payload["game_name"] = self.engine.config.game_name
                payload["stream_title"] = self.engine.config.stream_title
                events += self.engine.events_snapshot()
                if not final: feed = [asdict(message) for message in self.engine.room.messages()[-15:]]
            if final:
                payload["state"] = "error" if self.failed else "stopped"
                payload["ws_connected"] = False
            elif self.stop.is_set(): payload["state"] = "stopping"
            elif self.connected_mode and not self._ready.is_set(): payload["state"] = "starting"
            safe_events = []
            for event in events:
                if not isinstance(event, dict): continue
                kind, reason, slot = event.get("event_type"), event.get("reason_code", ""), event.get("slot_id", "")
                safe_events.append({"ts": _number(event.get("ts")),
                                    "event_type": kind if isinstance(kind, str) and re.fullmatch(r"[a-z0-9_]{1,40}", kind) else "error",
                                    "reason_code": reason if isinstance(reason, str) and re.fullmatch(r"[a-z0-9_]{0,60}", reason) else "unspecified",
                                    "slot_id": slot if slot in SLOT_IDS else ""})
            safe_events = sorted(safe_events, key=lambda e: e["ts"])[-500:]
            _atomic_json(self.paths.status_file, _metadata(payload))
            atomic_write(self.paths.events_file, "".join(json.dumps(event, ensure_ascii=False) + "\n" for event in safe_events))
            _atomic_json(self.paths.feed_file, feed)

    def cues(self):
        if self.engine is None or self.stop.is_set(): return
        with self._cue_read_lock:
            for record in _cue_records(self.paths, self.deps.wall_clock()):
                if self.stop.is_set(): return
                if record["id"] in self._seen_cues or record["timestamp"] < self.started_at: continue
                self._seen_cues.add(record["id"])
                self._cue_order.append(record["id"])
                if len(self._cue_order) > 512: self._seen_cues.discard(self._cue_order.popleft())
                self.engine.quick_cue(record["text"])

    def watch(self):
        last = 0.0
        try:
            while not self.stop.wait(POLL_S):
                self.controls()
                self.cues()
                now = time.monotonic()
                if now - last >= PUBLISH_INTERVAL_S or self.stop.is_set():
                    self.publish()
                    last = now
        except Exception as exc: self.fail(exc)

    def active(self):
        if not self.controls(): return False
        return self.engine is None or self.engine.snapshot().get("state") not in {"paused", "stopped"}

    def shared_chat_guard(self):
        try:
            if self.listener.shared_chat_active(self.channel_id): raise WorkerError("shared_chat_active")
        except (AuthError, WorkerError): raise
        except Exception: raise WorkerError("shared_chat_check_failed") from None

    def generate(self, messages, **kwargs):
        if not self.active(): return ""
        try:
            self.shared_chat_guard()
            if not self.active(): return ""
            if self.llm is None:
                self.llm = self.deps.llm_factory(timeout=LLM_TIMEOUT_S, max_retries=0, retry_unavailable=False)
            stream = self.llm.stream_chat_completion(messages, **kwargs)
            try:
                parts, count = [], 0
                for part in stream:
                    if not isinstance(part, str): raise WorkerError("worker_error")
                    count += len(part)
                    if count > MAX_MODEL_CHARS: raise WorkerError("model_output_too_large")
                    parts.append(part)
                    if self.stop.is_set() or self.paths.stop_marker.exists():
                        self.stop.set()
                        break
                return "".join(parts)
            finally: stream.close()
        except (AuthError, WorkerError) as exc:
            self.fail(exc)
            raise

    def send(self, slot_id, text, parent):
        if not self.active(): return {"is_sent": False}
        try:
            self.shared_chat_guard()
            if not self.active(): return {"is_sent": False}
            return self.transport.send_from_slot(slot_id, self.channel_id, text, parent)
        except (AuthError, WorkerError) as exc:
            self.fail(exc)
            raise

    def consume(self):
        try:
            if self.connected_mode:
                while not self.stop.is_set() and not self._ready.wait(POLL_S): pass
            while not self.stop.is_set():
                self.engine.tick()
                view = self.engine.snapshot()
                if view["state"] == "stopped":
                    self.stop.set()
                    break
                # Never spin during minute-long rests or a paused worker.
                delay = max(POLL_S, min(.5, view.get("next_turn_in_s", POLL_S)))
                self.stop.wait(delay)
        except Exception as exc: self.fail(exc)

    def on_message(self, event):
        try:
            if not isinstance(event, dict) or event.get("broadcaster_user_id") != self.channel_id: return
            source = event.get("source_broadcaster_user_id")
            if source and source != self.channel_id: return
            sender = _identifier(event.get("chatter_user_id"))
            if not sender: raise ValueError
            name = event.get("chatter_user_name") or event.get("chatter_user_login")
            color = event.get("color") or "#ADADB8"
            message, reply = event.get("message"), event.get("reply")
            role = "bot" if sender in {row["user_id"] for row in self.identities.values()} else "streamer" if sender == self.channel_id else "viewer"
            room = RoomMessage(event.get("message_id"), sender, name, color,
                               message.get("text") if isinstance(message, dict) else None, role,
                               (reply.get("parent_user_name") or reply.get("parent_user_login") or "") if isinstance(reply, dict) else "",
                               self.deps.wall_clock())
            if self.engine is not None and not self.stop.is_set(): self.engine.feed_message(room)
        except (ValueError, TypeError, KeyError): self.event("dropped", "invalid_chat_event")

    def connection_status(self, value):
        with self._lock: self.ws_connected = value == "connected"
        if value == "connected": self._ready.set()
        elif value == "reconnecting": self.event("ws_reconnect")
        elif value == "auth_revoked": self.fail(WorkerError("auth_revoked"))

    def context(self):
        value = self.listener.get_channel_info(self.channel_id)
        if not self.stop.is_set():
            self.engine.update_stream_context(value["game_name"], value["title"])
            self.event("context_refreshed")

    async def maintenance(self):
        next_context = self.deps.clock() + CHANNEL_REFRESH_S
        next_identity = self.deps.clock() + IDENTITY_REFRESH_S
        try:
            while not self.stop.is_set():
                now = self.deps.clock()
                if now >= next_context:
                    await asyncio.to_thread(self.context)
                    next_context = self.deps.clock() + CHANNEL_REFRESH_S
                if now >= next_identity and not self.stop.is_set():
                    await asyncio.to_thread(self.transport.validate_identities)
                    self.event("identity_validated")
                    next_identity = self.deps.clock() + IDENTITY_REFRESH_S
                await asyncio.sleep(POLL_S)
        except asyncio.CancelledError: raise
        except Exception as exc: self.fail(exc)

    async def connected(self):
        receiver = self.deps.receiver_factory(self.listener, self.channel_id, self.on_message, self.stop, self.connection_status)
        tasks = {asyncio.create_task(receiver.run()), asyncio.create_task(self.maintenance())}
        try:
            done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            for task in done: await task
            if not self.stop.is_set(): self.fail(WorkerError("receiver_stopped"))
        finally:
            self.stop.set()
            for task in tasks:
                if not task.done(): task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)

    def setup(self, config_path, listen, allow_live):
        self.config = load_config(config_path)
        _options(self.config, listen, allow_live)
        self.connected_mode = listen or not self.config.dry_run
        self._seen_cues = {record["id"] for record in _cue_records(self.paths, self.deps.wall_clock())
                           if record["timestamp"] < self.started_at}
        self._cue_order.extend(self._seen_cues)
        self.event("started", "twitch" if self.connected_mode else "offline")
        self.publish()
        self.monitor = threading.Thread(target=self.watch, name="audience-controls", daemon=True)
        self.monitor.start()
        bot_ids, runtime_config = {}, self.config
        if self.connected_mode:
            if not self.controls(): return
            self.auth = self.deps.auth_factory()
            for slot in self.config.slots:
                if not self.controls(): return
                if slot.enabled and self.auth.snapshot(slot.slot_id).get("connected") is True:
                    self.clients[slot.slot_id] = self.deps.helix_factory(self.auth.provider(slot.slot_id))
            if not self.clients: raise WorkerError("auth_error")
            self.transport = self.deps.transport_factory(self.clients)
            self.identities = self.transport.validate_identities()
            if not self.controls(): return
            bot_ids = {slot: row["user_id"] for slot, row in self.identities.items()}
            self.listener_slot = self.transport.listener_slot_id()
            self.listener = self.transport.listener_client()
            user = self.listener.get_user_by_login(self.config.target_channel)
            self.channel_id = _identifier(user.get("id"))
            if not self.channel_id: raise WorkerError("invalid_config")
            if not self.controls(): return
            if not self.config.dry_run:
                self.shared_chat_guard()
                runtime_config = replace(runtime_config, slots=[replace(slot, enabled=slot.enabled and slot.slot_id in self.clients) for slot in runtime_config.slots])
            if not self.controls(): return
            metadata = self.listener.get_channel_info(self.channel_id)
            runtime_config = replace(runtime_config, game_name=metadata["game_name"], stream_title=metadata["title"]).validated()
        if self.stop.is_set(): return
        self.engine = self.deps.engine_factory(runtime_config, llm_fn=self.generate, send_fn=self.send,
                                               clock=self.deps.clock, wall_clock=self.deps.wall_clock,
                                               stop_event=self.stop, bot_user_ids=bot_ids)
        self.controls()
        self.cues()  # Honor cues accepted during slow config/OAuth startup before the first turn.
        self.publish()
        if self.stop.is_set(): return
        self.consumer = threading.Thread(target=self.consume, name="audience-consumer", daemon=True)
        self.consumer.start()
        if self.connected_mode: asyncio.run(self.connected())
        else:
            while not self.stop.wait(POLL_S): pass

    def finish(self):
        self.stop.set()
        if self.engine is not None: self.engine.stop("manual_stop")
        if self.consumer is not None and self.consumer.is_alive():
            try: self.publish()
            except Exception: pass
            self.consumer.join()  # Singleton stays held until the current call actually ends.
        if self.monitor is not None and self.monitor.is_alive(): self.monitor.join()
        for client in self.clients.values():
            try: client.close()
            except Exception:
                self.failed = True
                self.last_error_code = self.last_error_code or "worker_error"
        if self.auth is not None:
            try: self.auth.close()
            except Exception:
                self.failed = True
                self.last_error_code = self.last_error_code or "worker_error"
        if self.llm is not None:
            try:
                close = getattr(self.llm, "close", None)
                if callable(close): close()
                else: self.llm.client.close()
            except Exception:
                self.failed = True
                self.last_error_code = self.last_error_code or "worker_error"
        try: self.publish(final=True)
        except Exception: self.failed = True


def run_worker(paths=None, *, config_path=None, listen=False, allow_live=False, deps=None):
    """Foreground entry, offline unless a caller explicitly opts into connection."""
    paths, deps = _paths(paths), deps if deps is not None else WorkerDependencies()
    lock = FileLock(str(paths.worker_lock))
    try:
        paths.runtime.mkdir(parents=True, exist_ok=True)
        lock.acquire(timeout=0)
    except (Timeout, OSError): return 1
    worker = None
    try:
        worker = _Worker(paths, deps)
        paths.stop_marker.unlink(missing_ok=True)
        paths.pause_marker.unlink(missing_ok=True)
        worker.setup(Path(config_path).resolve() if config_path is not None else paths.config_file, listen, allow_live)
    except KeyboardInterrupt:
        if worker is not None: worker.stop.set()
    except Exception as exc:
        if worker is not None: worker.fail(exc)
    finally:
        try:
            if worker is not None: worker.finish()
        finally: lock.release()
    return 1 if worker is None or worker.failed else 0
