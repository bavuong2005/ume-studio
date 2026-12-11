"""Loopback OAuth with PKCE; atomic tokens and safe errors, no import-time I/O."""
from __future__ import annotations

import base64
from contextlib import contextmanager
from dataclasses import dataclass, field
import hashlib
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import re
import secrets
import threading
import time
from urllib.parse import parse_qs, urlencode, urlsplit

import httpx
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
SCOPES = frozenset({"user:read:chat", "user:write:chat"})
AUTHORIZE_URL = "https://id.twitch.tv/oauth2/authorize"
TOKEN_URL = "https://id.twitch.tv/oauth2/token"
VALIDATE_URL = "https://id.twitch.tv/oauth2/validate"


class AuthError(RuntimeError):
    """Safe message only: never include provider response bodies or tokens."""


@dataclass(frozen=True)
class AuthSettings:
    client_id: str
    client_secret: str = field(default="", repr=False)
    redirect_uri: str = "http://localhost:8765/callback"
    token_path: Path = ROOT / ".secrets/twitch_tokens.json"

    @classmethod
    def from_env(cls) -> "AuthSettings":
        load_dotenv(ROOT / ".env", override=False)
        settings = cls(
            client_id=os.getenv("TWITCH_CLIENT_ID", "").strip(),
            client_secret=os.getenv("TWITCH_CLIENT_SECRET", "").strip(),
            redirect_uri=os.getenv("TWITCH_REDIRECT_URI", "http://localhost:8765/callback").strip(),
        )
        settings.validate()
        return settings

    def validate(self) -> None:
        if not self.client_id or not re.fullmatch(r"[A-Za-z0-9]+", self.client_id):
            raise AuthError("Thiếu hoặc sai TWITCH_CLIENT_ID. Xem docs/USER_GUIDE.md.")
        try:
            p = urlsplit(self.redirect_uri)
            valid = (p.scheme == "http" and p.hostname in {"localhost", "127.0.0.1"}
                     and p.port is not None and p.port > 0 and p.path == "/callback"
                     and not p.username and not p.password and not p.query and not p.fragment)
        except ValueError:
            valid = False
        if not valid:
            raise AuthError("TWITCH_REDIRECT_URI phải là http://localhost:<port>/callback hoặc loopback 127.0.0.1.")


class TokenStore:
    """JSON is private local storage, not encryption. Lock covers refresh across processes."""
    _thread_lock = threading.RLock()

    def __init__(self, path: Path):
        self.path = Path(path)

    @contextmanager
    def transaction(self):
        with self._thread_lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            lock_path = self.path.with_suffix(".lock")
            with lock_path.open("a+b") as lock:
                if lock.tell() == 0:
                    lock.write(b"0")
                    lock.flush()
                lock.seek(0)
                if os.name == "nt":
                    import msvcrt
                    # LK_LOCK waits in bounded one-second retries (10 attempts).
                    msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
                else:
                    import fcntl
                    fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
                try:
                    yield
                finally:
                    lock.seek(0)
                    if os.name == "nt":
                        msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
                    else:
                        fcntl.flock(lock.fileno(), fcntl.LOCK_UN)

    def _load(self) -> dict:
        try:
            value = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(value, dict):
                raise ValueError
            return value
        except FileNotFoundError:
            return {}
        except (OSError, ValueError, TypeError):
            raise AuthError("Không đọc được token Twitch đã lưu. Kết nối lại tài khoản.") from None

    def _save(self, value: dict) -> None:
        temp = self.path.with_name(self.path.name + ".tmp")
        try:
            fd = os.open(str(temp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(value, f, ensure_ascii=False)
                f.flush()
                os.fsync(f.fileno())
            for attempt in range(5):
                try:
                    os.replace(temp, self.path)
                    break
                except PermissionError:
                    if attempt == 4:
                        raise
                    time.sleep(0.02)
            try:
                self.path.chmod(0o600)
            except OSError:
                pass  # Windows ACLs follow the private user's directory.
        except OSError:
            try:
                temp.unlink(missing_ok=True)
            except OSError:
                pass
            raise AuthError("Không lưu được token Twitch trong .secrets/.") from None

    def load(self) -> dict:
        # A missing token is normal; opening the UI must not create secret files.
        if not self.path.exists():
            return {}
        try:
            with self.transaction():
                return self._load()
        except OSError:
            raise AuthError("Không khóa được kho token Twitch; hãy thử lại.") from None

    def save(self, value: dict) -> None:
        try:
            with self.transaction():
                self._save(value)
        except OSError:
            raise AuthError("Không khóa được kho token Twitch; hãy thử lại.") from None

    def clear(self) -> None:
        if not self.path.exists():
            return
        with self.transaction():
            self.path.unlink(missing_ok=True)


class TokenProvider:
    def __init__(self, settings: AuthSettings, store: TokenStore | None = None,
                 http_client: httpx.Client | None = None):
        settings.validate()
        self.settings = settings
        self.store = store or TokenStore(settings.token_path)
        self.http = http_client or httpx.Client(timeout=15, follow_redirects=False)
        self._last_token = ""
        self._validated_at = 0.0
        self._identity: dict = {}

    def _request(self, method: str, url: str, **kwargs) -> httpx.Response:
        # Only constants in this module can be used for identity/token requests.
        if url not in {TOKEN_URL, VALIDATE_URL}:
            raise AuthError("Địa chỉ OAuth Twitch không được phép.")
        try:
            return self.http.request(method, url, **kwargs)
        except httpx.HTTPError:
            raise AuthError("Không kết nối được dịch vụ đăng nhập Twitch.") from None

    def _token_payload(self, data: dict, old: dict | None = None) -> dict:
        if not isinstance(data.get("access_token"), str) or not data["access_token"]:
            raise AuthError("Twitch không trả về token hợp lệ. Hãy kết nối lại.")
        refresh = data.get("refresh_token") or (old or {}).get("refresh_token")
        if not isinstance(refresh, str) or not refresh:
            raise AuthError("Thiếu refresh token Twitch. Hãy kết nối lại.")
        return {"access_token": data["access_token"], "refresh_token": refresh}

    def _validate(self, record: dict) -> dict | None:
        response = self._request("GET", VALIDATE_URL,
                                 headers={"Authorization": "OAuth " + record["access_token"]})
        if response.status_code == 401:
            return None
        if response.status_code != 200:
            raise AuthError("Twitch chưa xác nhận được token; hãy thử lại sau.")
        try:
            data = response.json()
            if (data.get("client_id") != self.settings.client_id
                    or not SCOPES.issubset(set(data.get("scopes", [])))
                    or not isinstance(data.get("user_id"), str) or not data["user_id"]
                    or not isinstance(data.get("login"), str) or not data["login"]):
                raise AuthError("Token sai ứng dụng hoặc thiếu quyền chat; hãy kết nối lại tài khoản bot.")
            if record.get("user_id") and record["user_id"] != data["user_id"]:
                raise AuthError("Danh tính tài khoản bot thay đổi; hãy dừng và kết nối lại.")
            expiry = max(0, int(data.get("expires_in", 0)))
        except (ValueError, TypeError, AttributeError):
            raise AuthError("Phản hồi xác thực Twitch không hợp lệ.") from None
        return {**record, "user_id": data["user_id"], "login": data["login"],
                "client_id": self.settings.client_id, "scopes": sorted(SCOPES),
                "expires_at": time.time() + expiry, "validated_at": time.time()}

    def _refresh(self, record: dict) -> dict:
        refresh = record.get("refresh_token")
        if not refresh:
            raise AuthError("Cần kết nối lại tài khoản Twitch.")
        payload = {"client_id": self.settings.client_id, "grant_type": "refresh_token",
                   "refresh_token": refresh}
        if self.settings.client_secret:
            payload["client_secret"] = self.settings.client_secret
        response = self._request("POST", TOKEN_URL, data=payload)
        if response.status_code != 200:
            raise AuthError("Phiên Twitch đã hết hiệu lực. Hãy kết nối lại tài khoản bot.")
        try:
            renewed = self._token_payload(response.json(), record)
        except (ValueError, TypeError, AttributeError):
            raise AuthError("Twitch không trả về token làm mới hợp lệ.") from None
        # Identity must not change during refresh.
        renewed["user_id"] = record.get("user_id", "")
        verified = self._validate(renewed)
        if verified is None:
            raise AuthError("Twitch từ chối token mới. Hãy kết nối lại.")
        return verified

    def get_token(self, force_refresh: bool = False) -> str:
        try:
            with self.store.transaction():
                record = self.store._load()
                if not record.get("access_token"):
                    raise AuthError("Chưa kết nối tài khoản Twitch. Bấm Kết nối Twitch trước.")
                changed = record["access_token"] != self._last_token
                if force_refresh:
                    # Another process may have already refreshed the rejected token.
                    if not changed or not self._last_token:
                        record = self._refresh(record)
                    else:
                        verified = self._validate(record)
                        record = verified if verified is not None else self._refresh(record)
                    self.store._save(record)
                elif changed or time.monotonic() - self._validated_at >= 3500:
                    verified = self._validate(record)
                    record = verified if verified is not None else self._refresh(record)
                    # Refresh near expiry only after validating the current grant.
                    if record.get("expires_at", 0) <= time.time() + 60:
                        record = self._refresh(record)
                    self.store._save(record)
                elif record.get("expires_at", 0) <= time.time() + 60:
                    record = self._refresh(record)
                    self.store._save(record)
                else:
                    return str(record["access_token"])
                self._last_token = record["access_token"]
                self._validated_at = time.monotonic()
                self._identity = {"user_id": record["user_id"], "login": record["login"]}
                return self._last_token
        except OSError:
            raise AuthError("Không truy cập được kho token Twitch.") from None

    def identity(self) -> dict:
        self.get_token()
        return dict(self._identity)

    def exchange_code(self, code: str, verifier: str) -> dict:
        payload = {"client_id": self.settings.client_id, "code": code,
                   "code_verifier": verifier, "grant_type": "authorization_code",
                   "redirect_uri": self.settings.redirect_uri}
        if self.settings.client_secret:
            payload["client_secret"] = self.settings.client_secret
        response = self._request("POST", TOKEN_URL, data=payload)
        if response.status_code != 200:
            raise AuthError("Không đổi được mã OAuth. Kiểm tra Client ID, Redirect URI và thử kết nối lại.")
        try:
            record = self._token_payload(response.json())
        except (ValueError, TypeError, AttributeError):
            raise AuthError("Phản hồi token Twitch không hợp lệ.") from None
        record = self._validate(record)
        if record is None:
            raise AuthError("Twitch từ chối token đăng nhập. Hãy thử lại.")
        self.store.save(record)
        self._last_token = record["access_token"]
        self._validated_at = time.monotonic()
        self._identity = {"user_id": record["user_id"], "login": record["login"]}
        return dict(self._identity)


class AuthManager:
    """Start a bounded loopback listener only when the user clicks Connect."""
    def __init__(self, settings: AuthSettings, provider: TokenProvider | None = None):
        self.settings = settings
        settings.validate()
        self.provider = provider or TokenProvider(settings)
        self._lock = threading.Lock()
        self._cancel = threading.Event()
        self._thread: threading.Thread | None = None
        self._status = "idle"
        self._message = "Chưa đăng nhập Twitch."
        self._url = ""

    def snapshot(self) -> dict:
        with self._lock:
            value = {"status": self._status, "message": self._message, "login": ""}
        if value["status"] == "pending":
            value["url"] = self._url
            return value
        try:
            record = self.provider.store.load()
        except AuthError:
            return {"status": "error", "message": "Kho token lỗi. Hãy kết nối lại Twitch.", "login": ""}
        if value["status"] != "error" and record.get("login") and record.get("access_token"):
            value.update(status="connected", login=record["login"],
                         message="Đã lưu tài khoản bot; quyền sẽ được kiểm tra khi bắt đầu.")
        return value

    def _set(self, status: str, message: str) -> None:
        with self._lock:
            self._status, self._message = status, message

    def begin(self) -> str:
        if self._thread and self._thread.is_alive():
            return self._url
        state = secrets.token_urlsafe(32)
        verifier = secrets.token_urlsafe(64)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        parsed = urlsplit(self.settings.redirect_uri)
        manager = self
        done = threading.Event()

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_args):
                pass  # OAuth query codes must never reach HTTP logs.

            def do_GET(self):
                if len(self.path) > 8192:
                    self.send_error(414)
                    return
                query = urlsplit(self.path)
                if query.path != "/callback":
                    self.send_error(404)
                    return
                values = parse_qs(query.query)
                received = values.get("state", [])
                if len(received) != 1 or not secrets.compare_digest(received[0], state):
                    self._reply(400, "OAuth state không hợp lệ. Hãy quay lại ứng dụng để thử lại.")
                    return
                if manager._cancel.is_set():
                    self._reply(410, "Phiên kết nối đã hủy.")
                    return
                if "error" in values:
                    manager._set("error", "Bạn chưa cấp quyền Twitch. Có thể kết nối lại khi cần.")
                    self._reply(400, "Bạn chưa cấp quyền. Quay lại ứng dụng để thử lại.")
                    done.set()
                    return
                codes = values.get("code", [])
                if len(codes) != 1 or not codes[0]:
                    self._reply(400, "Thiếu mã OAuth hợp lệ.")
                    return
                try:
                    identity = manager.provider.exchange_code(codes[0], verifier)
                    manager._set("connected", "Đã kết nối tài khoản bot " + identity["login"] + ".")
                    self._reply(200, "Đã kết nối Twitch. Bạn có thể đóng tab và quay lại Ume Studio.")
                except AuthError as exc:
                    manager._set("error", str(exc))
                    self._reply(400, "Không kết nối được Twitch. Xem thông báo trong ứng dụng.")
                except Exception:
                    manager._set("error", "Không hoàn tất được đăng nhập Twitch. Hãy thử lại.")
                    self._reply(400, "Không hoàn tất đăng nhập. Quay lại ứng dụng để thử lại.")
                done.set()

            def _reply(self, status: int, text: str):
                body = ('<!doctype html><html lang="vi"><meta charset="utf-8"><title>Twitch OAuth</title><p>' + text + '</p></html>').encode()
                self.send_response(status)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Referrer-Policy", "no-referrer")
                self.send_header("Content-Security-Policy", "default-src 'none'")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        class LoopbackServer(HTTPServer):
            def get_request(self):
                connection, address = super().get_request()
                connection.settimeout(5)
                return connection, address

        try:
            server = LoopbackServer(("127.0.0.1", parsed.port), Handler)
        except OSError:
            raise AuthError("Cổng OAuth local đang bận. Đóng phiên kết nối cũ hoặc đổi Redirect URI ở cả Twitch và .env.") from None
        server.timeout = 0.4
        self._cancel.clear()
        self._url = AUTHORIZE_URL + "?" + urlencode({
            "client_id": self.settings.client_id, "redirect_uri": self.settings.redirect_uri,
            "response_type": "code", "scope": " ".join(sorted(SCOPES)),
            "state": state, "code_challenge": challenge, "code_challenge_method": "S256",
            "force_verify": "true",
        })
        self._set("pending", "Mở liên kết Twitch và đăng nhập bằng tài khoản bot trong 3 phút.")

        def serve():
            deadline = time.monotonic() + 180
            try:
                while not done.is_set() and not self._cancel.is_set() and time.monotonic() < deadline:
                    server.handle_request()
                if not done.is_set() and not self._cancel.is_set():
                    self._set("error", "Hết thời gian đăng nhập Twitch. Bấm kết nối lại.")
            finally:
                server.server_close()

        self._thread = threading.Thread(target=serve, name="twitch-oauth-loopback", daemon=True)
        self._thread.start()
        return self._url

    def cancel(self) -> None:
        self._cancel.set()
        if self._thread and self._thread is not threading.current_thread():
            self._thread.join(timeout=1)
        self._set("idle", "Đã hủy phiên đăng nhập Twitch.")

    def disconnect(self) -> None:
        self.cancel()
        self.provider.store.clear()
        self._set("idle", "Đã xóa token Twitch local. Có thể thu hồi quyền trong Twitch Connections.")
