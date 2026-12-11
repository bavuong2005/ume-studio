"""Independent PKCE OAuth slots over the existing tested Twitch primitives.

Importing this module never loads .env, reads token files, opens a socket, or
starts authentication. A snapshot is local metadata only. The raw-token loader
is an internal transport API and must never be rendered or logged.
"""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path
import re
import threading

import httpx

from twitch_bot.auth import (AuthError, AuthManager, AuthSettings, SCOPES,
                             TokenProvider, TokenStore)
from .config import ROOT, SLOT_IDS

__all__ = ["AudienceAuth", "AuthError", "AuthSettings", "TokenProvider", "TokenStore",
           "slot_token_path", "start_oauth_flow", "load_slot_token", "disconnect_slot",
           "refresh_slot_token", "validate_slot_token", "snapshot"]


def _slot(slot_id: str) -> str:
    if not isinstance(slot_id, str) or slot_id not in SLOT_IDS:
        raise AuthError("Slot Twitch không hợp lệ; chỉ dùng slot_1, slot_2 hoặc slot_3.")
    return slot_id


def slot_token_path(slot_id: str, secrets_dir: str | Path = ROOT / ".secrets") -> Path:
    return Path(secrets_dir) / f"twitch_{_slot(slot_id)}.json"


def _identity(value: dict) -> dict:
    user_id, login = value.get("user_id"), value.get("login")
    if (not isinstance(user_id, str) or not re.fullmatch(r"[0-9]{1,32}", user_id)
            or not isinstance(login, str) or not re.fullmatch(r"[a-z0-9_]{1,25}", login)):
        raise AuthError("Danh tính tài khoản Twitch không hợp lệ; hãy kết nối lại slot.")
    return {"user_id": user_id, "login": login}


class _FlowStore(TokenStore):
    """A canceled callback must not recreate a disconnected slot's token file."""
    def __init__(self, path: Path, canceled: threading.Event):
        super().__init__(path)
        self._canceled = canceled

    def save(self, value: dict) -> None:
        try:
            with self.transaction():
                if self._canceled.is_set():
                    raise AuthError("Phiên OAuth đã hủy; hãy bắt đầu kết nối lại slot.")
                self._save(value)
        except OSError:
            raise AuthError("Không truy cập được kho token Twitch của slot.") from None


class AudienceAuth:
    """One app, three isolated providers, one explicitly started callback at a time."""
    def __init__(self, settings: AuthSettings, *, secrets_dir: str | Path = ROOT / ".secrets",
                 http_client: httpx.Client | None = None):
        settings.validate()
        self.settings = settings
        self.secrets_dir = Path(secrets_dir)
        self._http = http_client
        self._lock = threading.RLock()
        self._providers: dict[str, TokenProvider] = {}
        self._managers: dict[str, AuthManager] = {}
        self._canceled: dict[str, threading.Event] = {}
        self._owned_http: list[httpx.Client] = []

    def _settings(self, slot_id: str) -> AuthSettings:
        return replace(self.settings, token_path=slot_token_path(slot_id, self.secrets_dir))

    def _new_provider(self, slot_id: str, store: TokenStore | None = None) -> TokenProvider:
        provider = TokenProvider(self._settings(slot_id), store=store, http_client=self._http)
        if self._http is None:
            self._owned_http.append(provider.http)
        return provider

    def provider(self, slot_id: str) -> TokenProvider:
        """Transport-only provider; no remote call occurs until get_token/identity."""
        slot_id = _slot(slot_id)
        with self._lock:
            if slot_id not in self._providers:
                self._providers[slot_id] = self._new_provider(slot_id)
            return self._providers[slot_id]

    def _cancel_flow(self, slot_id: str) -> None:
        canceled = self._canceled.get(slot_id)
        if canceled is not None:
            canceled.set()
        manager = self._managers.get(slot_id)
        if manager is not None:
            manager.cancel()

    def start_oauth_flow(self, slot_id: str) -> str:
        """Return a Twitch URL; opening the browser and consent are user actions."""
        slot_id = _slot(slot_id)
        with self._lock:
            for other_slot in self._managers:
                if other_slot != slot_id:
                    self._cancel_flow(other_slot)
            manager = self._managers.get(slot_id)
            if manager is not None and manager.snapshot().get("status") == "pending":
                return manager.begin()
            self._cancel_flow(slot_id)
            canceled = threading.Event()
            store = _FlowStore(slot_token_path(slot_id, self.secrets_dir), canceled)
            manager = AuthManager(self._settings(slot_id), self._new_provider(slot_id, store))
            self._managers[slot_id] = manager
            self._canceled[slot_id] = canceled
            try:
                return manager.begin()
            except (AuthError, OSError):
                canceled.set()
                raise AuthError("Không mở được OAuth cho slot. Kiểm tra Client ID, redirect và cổng callback local.") from None

    def load_slot_token(self, slot_id: str) -> dict:
        """Internal secret record for transport only. Never display or log this dict."""
        return TokenStore(slot_token_path(slot_id, self.secrets_dir)).load()

    def validate_slot_token(self, slot_id: str) -> dict:
        return _identity(self.provider(slot_id).identity())

    def refresh_slot_token(self, slot_id: str) -> dict:
        provider = self.provider(slot_id)
        provider.get_token(force_refresh=True)
        return _identity(provider.identity())

    def disconnect_slot(self, slot_id: str) -> None:
        slot_id = _slot(slot_id)
        with self._lock:
            self._cancel_flow(slot_id)
            try:
                TokenStore(slot_token_path(slot_id, self.secrets_dir)).clear()
            except OSError:
                raise AuthError("Không xóa được kết nối Twitch local của slot.") from None
            self._providers.pop(slot_id, None)
            self._managers.pop(slot_id, None)
            self._canceled.pop(slot_id, None)

    def snapshot(self, slot_id: str) -> dict:
        """Only sanitized local state; no validation, refresh, or HTTP-client creation."""
        slot_id = _slot(slot_id)
        messages = {"idle": "Chưa kết nối tài khoản cho slot.",
                    "pending": "Đang chờ đăng nhập Twitch; hoàn tất trong 3 phút.",
                    "connected": "Đã lưu tài khoản; quyền được xác minh khi bắt đầu.",
                    "error": "Phiên OAuth hoặc kho token có lỗi; hãy kết nối lại slot."}
        with self._lock:
            manager = self._managers.get(slot_id)
            try:
                status = manager.snapshot().get("status", "idle") if manager else "idle"
                if status not in messages:
                    status = "idle"
                record = {} if status == "pending" else self.load_slot_token(slot_id)
                identity = {}
                if status not in {"pending", "error"}:
                    if record.get("access_token"):
                        identity = _identity(record)
                        status = "connected"
                    else:
                        status = "idle"
            except AuthError:
                status, identity = "error", {}
            return {"slot_id": slot_id, "status": status, "connected": status == "connected",
                    "login": identity.get("login", ""), "user_id": identity.get("user_id", ""),
                    "message": messages[status]}

    def close(self) -> None:
        """Cancel callbacks and close only HTTP clients this instance owns."""
        with self._lock:
            for slot_id in list(self._managers):
                self._cancel_flow(slot_id)
            for client in self._owned_http:
                client.close()
            self._owned_http.clear()
            self._providers.clear()
            self._managers.clear()
            self._canceled.clear()


_default_auth: AudienceAuth | None = None
_default_lock = threading.RLock()


def _default() -> AudienceAuth:
    global _default_auth
    with _default_lock:
        if _default_auth is None:
            _default_auth = AudienceAuth(AuthSettings.from_env())
        return _default_auth


def start_oauth_flow(slot_id: str) -> str:
    slot_id = _slot(slot_id)
    return _default().start_oauth_flow(slot_id)


def load_slot_token(slot_id: str) -> dict:
    slot_id = _slot(slot_id)
    return _default().load_slot_token(slot_id)


def disconnect_slot(slot_id: str) -> None:
    slot_id = _slot(slot_id)
    _default().disconnect_slot(slot_id)


def refresh_slot_token(slot_id: str) -> dict:
    slot_id = _slot(slot_id)
    return _default().refresh_slot_token(slot_id)


def validate_slot_token(slot_id: str) -> dict:
    slot_id = _slot(slot_id)
    return _default().validate_slot_token(slot_id)


def snapshot(slot_id: str) -> dict:
    slot_id = _slot(slot_id)
    return _default().snapshot(slot_id)
