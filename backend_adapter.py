"""Web services over unchanged business modules; no import-time network I/O."""
from __future__ import annotations
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
import json
import queue
import re
import threading
import time
import uuid
from local_app.client import ModalLLMClient, ChatbotError
from twitch_audience import config as ac, service as audience
from twitch_audience.auth import AudienceAuth
from twitch_bot import config as tc, service as twitch
from twitch_bot.auth import AuthSettings, AuthManager, AuthError

ROOT = Path(__file__).resolve().parent

class Conflict(RuntimeError):
    pass

def local_identity(path):
    empty = dict(status='idle', connected=False, login='', user_id='')
    try:
        if path.stat().st_size > 65536:
            raise ValueError
        raw = json.loads(path.read_text(encoding='utf-8'))
        if not isinstance(raw, dict):
            raise ValueError
        if not raw.get('access_token'):
            return empty
        login, uid = raw.get('login'), raw.get('user_id')
        if not isinstance(login, str) or not re.fullmatch(r'[a-z0-9_]{1,25}', login):
            raise ValueError
        if not isinstance(uid, str) or not re.fullmatch(r'[0-9]{1,32}', uid):
            raise ValueError
        return dict(status='connected', connected=True, login=login, user_id=uid)
    except FileNotFoundError:
        return empty
    except (OSError, ValueError, TypeError):
        return {**empty, 'status': 'error'}

@dataclass
class ChatSession:
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    messages: list = field(default_factory=list)
    params: dict = field(default_factory=dict)
    system_prompt: str = ''
    job: object = None
    touched: float = field(default_factory=time.monotonic)
    lock: object = field(default_factory=threading.RLock)

class ChatJob:
    """The producer thread exclusively owns/closes the SDK generator.

    Stop is cooperative during blocking network reads, bounded by SDK timeout.
    A canceled/failed response never commits partial history.
    """
    def __init__(self):
        self.id = uuid.uuid4().hex
        self.cancel = threading.Event()
        self.finished = threading.Event()
        self.events = queue.Queue(maxsize=64)

    def emit(self, event, data):
        while not self.cancel.is_set():
            try:
                self.events.put((event, data), timeout=.1)
                return
            except queue.Full:
                pass

class Backend:
    def __init__(self):
        self.lock = threading.RLock()
        self.control_lock = threading.RLock()
        self.sessions = {}
        self.audience_auth = self.twitch_auth = None
        self.gpu = dict(status='unknown', checked_at=None, message='Chưa kiểm tra GPU.')
        self.wake_lock = threading.Lock()

    def session(self, sid=None):
        with self.lock:
            now = time.monotonic()
            for key, item in list(self.sessions.items()):
                if now-item.touched > 86400 and (item.job is None or item.job.finished.is_set()):
                    del self.sessions[key]
            result = self.sessions.get(sid)
            if result is None:
                if len(self.sessions) >= 256:
                    raise Conflict('Quá nhiều phiên local.')
                result = ChatSession()
                self.sessions[result.id] = result
            result.touched = now
            return result

    def chat_state(self, s):
        with s.lock:
            return dict(id=s.id, messages=list(s.messages), params=dict(s.params), system_prompt=s.system_prompt,
                        streaming=s.job is not None and not s.job.finished.is_set())

    def stop_chat(self, s):
        with s.lock:
            active = s.job is not None and not s.job.finished.is_set()
            if active:
                s.job.cancel.set()
            return dict(stopping=active, stream_id=s.job.id if active else None)

    def reset_chat(self, s):
        with s.lock:
            self.stop_chat(s)
            s.messages = []
            return self.chat_state(s)

    def begin_chat(self, s, message, history, system_prompt, params):
        with s.lock:
            if s.job is not None and not s.job.finished.is_set():
                raise Conflict('Luồng trước chưa kết thúc; hãy chờ hoặc dừng trước.')
            history = list(s.messages) if history is None else history
            payload = ([dict(role='system', content=system_prompt.strip())] if system_prompt.strip() else [])
            payload += history + [dict(role='user', content=message)]
            job = s.job = ChatJob()
            s.params, s.system_prompt = dict(params), system_prompt
        def produce():
            stream = None
            llm = None
            try:
                if job.cancel.is_set():
                    return
                llm = ModalLLMClient()
                stream = llm.stream_chat_completion(payload, **params)
                parts = []
                for token in stream:
                    if job.cancel.is_set():
                        break
                    parts.append(token)
                    job.emit('token', dict(text=token))
                if not job.cancel.is_set():
                    if not parts:
                        raise ChatbotError('Model chưa trả nội dung; hãy thử lại.')
                    answer = ''.join(parts)
                    with s.lock:
                        if not job.cancel.is_set() and s.job is job:
                            s.messages = history + [dict(role='user', content=message), dict(role='assistant', content=answer)]
                    job.emit('done', dict(stream_id=job.id, content=answer))
            except (ChatbotError, ValueError) as exc:
                job.emit('error', dict(message=str(exc)))
            except Exception:
                job.emit('error', dict(message='Không nhận được phản hồi từ model.'))
            finally:
                try:
                    if stream is not None:
                        stream.close()
                finally:
                    try:
                        if llm is not None:
                            llm.client.close()
                    finally:
                        job.finished.set()
        threading.Thread(target=produce, daemon=True, name='chat-'+job.id).start()
        return job

    def gpu_status(self):
        with self.lock:
            return {**self.gpu, 'cached': True}

    def wake(self):
        if not self.wake_lock.acquire(blocking=False):
            raise Conflict('Đang đánh thức GPU.')
        try:
            with self.lock:
                self.gpu = dict(status='waking', checked_at=None, message='Đang kiểm tra GPU.')
            ok, message = ModalLLMClient().check_server_health()
            with self.lock:
                self.gpu = dict(status='ready' if ok else 'unavailable', checked_at=time.time(), message=message)
                return {**self.gpu, 'ok': ok}
        except Exception:
            with self.lock:
                self.gpu = dict(status='unavailable', checked_at=time.time(), message='Không kiểm tra được GPU.')
            raise
        finally:
            self.wake_lock.release()

    def accounts(self):
        with self.control_lock:
            return [self.audience_auth.snapshot(slot) if self.audience_auth else
                    {'slot_id': slot, **local_identity(ROOT/'.secrets'/f'twitch_{slot}.json')} for slot in ac.SLOT_IDS]

    def twitch_account(self):
        with self.control_lock:
            return self.twitch_auth.snapshot() if self.twitch_auth else local_identity(ROOT/'.secrets/twitch_tokens.json')

    def va_state(self):
        try:
            config, error = ac.load_config(), None
        except ValueError as exc:
            config, error = ac.AudienceConfig(), str(exc)
        return dict(worker=audience.snapshot(), config=asdict(config), config_error=error,
                    accounts=self.accounts(), feed=audience.read_feed())

    def twitch_state(self):
        try:
            config, error = tc.load_config(), None
        except ValueError as exc:
            config, error = tc.BotConfig(), str(exc)
        return dict(worker=twitch.snapshot(), config=asdict(config), config_error=error, oauth=self.twitch_account())

    def va_config(self, patch, live=False):
        raw = asdict(ac.load_config())
        raw.update(patch)
        raw.update(dry_run=not live, live_confirmed=live)
        return ac._from_dict(raw)

    @staticmethod
    def idle(service):
        if service.is_running():
            raise Conflict('Dừng worker trước khi thay đổi cấu hình hoặc OAuth.')

    def save_va(self, patch):
        with self.control_lock:
            self.idle(audience)
            config = self.va_config(patch)
            ac.save_config(config)
            return asdict(config)

    def start_va(self, patch, listen=False, live=False):
        with self.control_lock:
            self.idle(audience)
            config = self.va_config(patch, live)
            if not any(slot.enabled for slot in config.slots):
                raise ValueError('Bật ít nhất một nhân vật.')
            if live or listen:
                if not config.target_channel:
                    raise ValueError('Nhập tên kênh trước khi kết nối Twitch.')
                connected = {a['slot_id'] for a in self.accounts() if a.get('connected')}
                if not any(s.enabled and s.slot_id in connected for s in config.slots):
                    raise ValueError('Kết nối OAuth cho ít nhất một slot đang bật.')
            ac.save_config(config)
            return audience.start_worker(listen=listen and not live, allow_live=live)

    def va_control(self, action):
        with self.control_lock:
            return {'pause': audience.pause_worker, 'resume': audience.resume_worker, 'stop': audience.stop_worker}[action]()

    def va_oauth(self, slot, disconnect=False):
        if slot not in ac.SLOT_IDS:
            raise ValueError('Slot không hợp lệ.')
        with self.control_lock:
            self.idle(audience)
            if self.audience_auth is None:
                self.audience_auth = AudienceAuth(AuthSettings.from_env())
            if disconnect:
                self.audience_auth.disconnect_slot(slot)
                return dict(ok=True)
            if self.twitch_auth:
                self.twitch_auth.cancel()
            return dict(url=self.audience_auth.start_oauth_flow(slot))

    def save_twitch(self, patch):
        with self.control_lock:
            try:
                config = replace(tc.load_config(), **{**patch, 'live_confirmed': False})
            except TypeError:
                raise ValueError('Tr??ng c?u h?nh kh?ng h?p l?.') from None
            tc.save_config(config)
            return asdict(config)

    def start_twitch(self, live_ack):
        with self.control_lock:
            self.idle(twitch)
            config = tc.load_config().validated()
            if not config.dry_run and not live_ack:
                raise ValueError('Cần xác nhận gửi công khai trước khi bật LIVE.')
            if not self.twitch_account().get('login'):
                raise AuthError('Hãy kết nối tài khoản bot trước.')
            if not config.dry_run:
                tc.save_config(replace(config, live_confirmed=True))
            return twitch.start_worker()

    def twitch_oauth(self, revoke=False):
        with self.control_lock:
            self.idle(twitch)
            if self.twitch_auth is None:
                self.twitch_auth = AuthManager(AuthSettings.from_env())
            if revoke:
                self.twitch_auth.disconnect()
                return dict(ok=True)
            if self.audience_auth:
                self.audience_auth.close()
                self.audience_auth = None
            return dict(url=self.twitch_auth.begin())

    def close(self):
        with self.lock:
            for s in self.sessions.values():
                self.stop_chat(s)
        with self.control_lock:
            if self.audience_auth:
                self.audience_auth.close()
            if self.twitch_auth:
                self.twitch_auth.cancel()
                self.twitch_auth.provider.http.close()
        # Worker subprocesses intentionally survive API shutdown/reload.
