"""Three sender identities, one EventSub listener, no implicit network activity.

Reuses the existing tested receive-only WebSocket lifecycle and safe HTTP error
handling. Constructing a client does not authenticate or open a connection.
"""
from __future__ import annotations

import re
import secrets
import threading
import time
import unicodedata

import httpx

from twitch_bot.api import (EVENTSUB, HELIX, EventSubReceiver, TwitchAPI,
                            TwitchAPIError, TransientTwitchError)
from .auth import AuthError
from .config import MAX_REPLY_CHARS, SLOT_IDS

CHANNEL_REFRESH_SECONDS = 15 * 60


def _id(value: object) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{1,32}", value):
        raise TwitchAPIError("ID tài khoản/kênh Twitch không hợp lệ.")
    return value


def _public_message(message: object) -> str:
    if not isinstance(message, str) or not message.strip() or not 1 <= len(message) <= MAX_REPLY_CHARS:
        raise TwitchAPIError("Tin nhắn Audience phải có 1–350 ký tự.")
    if any(unicodedata.category(c) in {"Cc", "Cs", "Zl", "Zp"} for c in message):
        raise TwitchAPIError("Chỉ gửi tin nhắn công khai một dòng, không chứa ký tự điều khiển.")
    normalized = "".join(c for c in unicodedata.normalize("NFKC", message)
                         if unicodedata.category(c) != "Cf")
    if normalized.lstrip().startswith(("/", ".")) or re.search(r"@(everyone|here)\b", normalized, re.I):
        raise TwitchAPIError("Không gửi lệnh điều khiển hoặc mass mention.")
    return message


class HelixClient(TwitchAPI):
    """One provider is permanently bound to one authenticated Twitch account."""
    def __init__(self, provider, http_client=None, async_client=None, *, clock=time.monotonic):
        self._owns_http = http_client is None
        super().__init__(provider, http_client=http_client, async_client=async_client)
        self.clock = clock
        self._channel_cache: tuple[str, float, dict] | None = None

    def _request(self, method: str, path: str, **kwargs):
        kwargs["follow_redirects"] = False
        if path != "/channels":
            return super()._request(method, path, **kwargs)
        if method != "GET":
            raise TwitchAPIError("Endpoint thông tin kênh chỉ được phép đọc.")
        for attempt in range(2):
            token = self.provider.get_token(force_refresh=bool(attempt))
            try:
                response = self.http.request("GET", HELIX + "/channels", headers={
                    "Authorization": "Bearer " + token,
                    "Client-Id": self.provider.settings.client_id,
                }, **kwargs)
            except httpx.HTTPError:
                raise TransientTwitchError("Không đọc được thông tin kênh Twitch.") from None
            if response.status_code == 401:
                if attempt == 0:
                    continue
                raise AuthError("Twitch từ chối tài khoản đã kết nối. Hãy OAuth lại slot.")
            if response.status_code == 429 or response.status_code >= 500:
                raise TransientTwitchError("Twitch chưa cung cấp được thông tin kênh.")
            if response.status_code != 200:
                raise TwitchAPIError("Không đọc được thông tin kênh; kiểm tra quyền và tên kênh.")
            return response
        raise AuthError("Cần kết nối lại tài khoản Twitch.")

    def get_user_by_login(self, login: str) -> dict:
        if not isinstance(login, str):
            raise TwitchAPIError("Tên tài khoản Twitch không hợp lệ.")
        login = login.strip().lower()
        if not re.fullmatch(r"[a-z0-9_]{1,25}", login):
            raise TwitchAPIError("Chỉ nhập login Twitch; không nhập URL hoặc @.")
        rows = self._json(self._request("GET", "/users", params={"login": login})).get("data")
        if not isinstance(rows, list) or not rows or not isinstance(rows[0], dict):
            raise TwitchAPIError("Không tìm thấy tài khoản Twitch.")
        row = rows[0]
        user_id = _id(row.get("id"))
        resolved_login = row.get("login", login)
        display_name = row.get("display_name", resolved_login)
        if (not isinstance(resolved_login, str) or resolved_login != login
                or not re.fullmatch(r"[a-z0-9_]{1,25}", resolved_login)
                or not isinstance(display_name, str) or not display_name or len(display_name) > 60):
            raise TwitchAPIError("Twitch trả về tài khoản không hợp lệ.")
        return {"id": user_id, "login": resolved_login, "display_name": display_name}

    def get_channel_info(self, broadcaster_id: str, *, force: bool = False) -> dict:
        broadcaster_id = _id(broadcaster_id)
        if type(force) is not bool:
            raise TwitchAPIError("force phải là boolean.")
        now = self.clock()
        if self._channel_cache and not force:
            channel, at, value = self._channel_cache
            if channel == broadcaster_id and at <= now < at + CHANNEL_REFRESH_SECONDS:
                return dict(value)
        rows = self._json(self._request("GET", "/channels", params={"broadcaster_id": broadcaster_id})).get("data")
        if not isinstance(rows, list) or not rows or not isinstance(rows[0], dict):
            raise TwitchAPIError("Twitch không trả về thông tin kênh.")
        row = rows[0]
        game, title = row.get("game_name"), row.get("title")
        if (row.get("broadcaster_id") != broadcaster_id or not isinstance(game, str)
                or not isinstance(title, str) or len(game) > 200 or len(title) > 500):
            raise TwitchAPIError("Thông tin kênh Twitch không hợp lệ.")
        value = {"broadcaster_id": broadcaster_id, "game_name": game, "title": title}
        self._channel_cache = (broadcaster_id, self.clock(), value)
        return dict(value)

    def _subscription_arguments(self, session_id: str, broadcaster_id: str) -> dict:
        _id(broadcaster_id)
        if not isinstance(session_id, str) or not session_id or len(session_id) > 1024:
            raise TwitchAPIError("Session ID EventSub không hợp lệ.")
        result = super()._subscription_arguments(session_id, broadcaster_id)
        _id(result["json"]["condition"]["user_id"])
        result["follow_redirects"] = False
        return result

    async def create_chat_subscription(self, session_id: str, broadcaster_id: str, listener_user_id: str) -> None:
        """Prevalidate with identity() before WS; do not perform token I/O here."""
        _id(listener_user_id)
        if self._subscription_credentials is None:
            raise TwitchAPIError("Xác thực listener trước khi mở WebSocket.")
        identity, _ = self._subscription_credentials
        if identity.get("user_id") != listener_user_id:
            raise AuthError("Listener user_id không khớp tài khoản của slot.")
        await self.subscribe_chat_async(session_id, broadcaster_id)

    def send_chat(self, broadcaster_id: str, text: str, reply_to: str | None = None) -> dict:
        _id(broadcaster_id)
        _public_message(text)
        if reply_to is not None and (not isinstance(reply_to, str) or not reply_to or len(reply_to) > 128):
            raise TwitchAPIError("ID tin nhắn trả lời không hợp lệ.")
        return super().send_chat(broadcaster_id, text, reply_to)

    def send_chat_message(self, sender_token: str, broadcaster_id: str, sender_id: str,
                          message: str, reply_parent_message_id: str | None = None) -> dict:
        _id(broadcaster_id)
        _id(sender_id)
        _public_message(message)
        if not isinstance(sender_token, str) or not sender_token or not sender_token.isascii():
            raise AuthError("Cần token hợp lệ của chính slot gửi tin.")
        identity = self.identity()
        expected = self.provider.get_token()
        if identity.get("user_id") != sender_id or not secrets.compare_digest(sender_token, expected):
            raise AuthError("Token hoặc sender_id không khớp tài khoản của slot; không gửi tin.")
        return self.send_chat(broadcaster_id, message, reply_parent_message_id)

    def close(self) -> None:
        if self._owns_http:
            self.http.close()


class MultiSlotHelix:
    """Pass only connected slot clients; no network work happens in __init__."""
    def __init__(self, clients: dict[str, HelixClient]):
        if not isinstance(clients, dict) or not clients or any(key not in SLOT_IDS for key in clients):
            raise TwitchAPIError("Cần client cho ít nhất một slot_1/slot_2/slot_3.")
        self.clients = dict(clients)

    def listener_slot_id(self, enabled_slot_ids=None) -> str:
        if enabled_slot_ids is not None and (not isinstance(enabled_slot_ids, (list, tuple, set, frozenset))
                                             or any(not isinstance(slot, str) for slot in enabled_slot_ids)):
            raise TwitchAPIError("Danh sách slot bật không hợp lệ.")
        enabled = set(SLOT_IDS) if enabled_slot_ids is None else set(enabled_slot_ids)
        if enabled - set(SLOT_IDS):
            raise TwitchAPIError("Danh sách slot bật không hợp lệ.")
        for slot in SLOT_IDS:
            if slot in enabled and slot in self.clients:
                return slot
        raise AuthError("Chưa có slot đã kết nối và đang bật để làm listener.")

    def listener_client(self, enabled_slot_ids=None) -> HelixClient:
        return self.clients[self.listener_slot_id(enabled_slot_ids)]

    def validate_identities(self) -> dict[str, dict]:
        """Explicit startup preflight: separate slots must represent distinct users."""
        identities = {}
        seen = set()
        for slot in SLOT_IDS:
            if slot not in self.clients:
                continue
            identity = self.clients[slot].identity()
            user_id = _id(identity.get("user_id"))
            if user_id in seen:
                raise AuthError("Hai slot đang dùng cùng một tài khoản Twitch; hãy kết nối tài khoản riêng.")
            seen.add(user_id)
            identities[slot] = {"user_id": user_id, "login": identity.get("login", "")}
        return identities

    def send_from_slot(self, slot_id: str, broadcaster_id: str, message: str,
                       reply_parent_message_id: str | None = None) -> dict:
        if not isinstance(slot_id, str) or slot_id not in self.clients:
            raise AuthError("Slot gửi tin chưa được kết nối; không chuyển sang tài khoản khác.")
        _id(broadcaster_id)
        _public_message(message)
        client = self.clients[slot_id]
        identity = client.identity()
        token = client.provider.get_token()
        return client.send_chat_message(token, broadcaster_id, identity["user_id"], message,
                                        reply_parent_message_id)


class EventSubClient(EventSubReceiver):
    """One listener task; reconnect may overlap sockets only during handover."""
    def __init__(self, api, channel_id, on_message, stop, status=lambda value: None, *, connect=None):
        _id(channel_id)
        self._run_guard = threading.Lock()
        def scoped_message(event):
            source = event.get("source_broadcaster_user_id")
            if source and source != channel_id:
                return
            on_message(event)
        super().__init__(api, channel_id, scoped_message, stop, status, connect=connect)

    async def run(self) -> None:
        if not self._run_guard.acquire(blocking=False):
            raise TwitchAPIError("EventSub listener đã chạy; không mở listener thứ hai.")
        try:
            await super().run()
        finally:
            self._run_guard.release()
