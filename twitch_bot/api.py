"""Fixed-host Twitch Helix requests and receive-only EventSub WebSocket lifecycle."""
from __future__ import annotations

import asyncio
from collections import deque
import json
import re
import threading
import time
from urllib.parse import urlsplit

import httpx
import websockets
from websockets.exceptions import WebSocketException

from .auth import AuthError, TokenProvider

HELIX = "https://api.twitch.tv/helix"
EVENTSUB = "wss://eventsub.wss.twitch.tv/ws?keepalive_timeout_seconds=30"
SUBSCRIBE_DEADLINE_S = 9.0
SUBSCRIBE_HTTP_TIMEOUT_S = 8.0


class TwitchAPIError(RuntimeError):
    """Categorical safe error, without raw provider response/request bodies."""


TwitchError = TwitchAPIError


class TransientTwitchError(TwitchAPIError):
    pass


class TwitchAPI:
    def __init__(self, provider: TokenProvider, http_client: httpx.Client | None = None,
                 async_client: httpx.AsyncClient | None = None):
        self.provider = provider
        self.http = http_client or httpx.Client(timeout=15, follow_redirects=False)
        self._async_client = async_client
        self._subscription_credentials: tuple[dict, str] | None = None

    def identity(self) -> dict:
        identity = self.provider.identity()
        token = self.provider.get_token()
        # This potentially blocking validation happens before opening EventSub.
        self._subscription_credentials = (dict(identity), token)
        return identity

    def _request(self, method: str, path: str, **kwargs) -> httpx.Response:
        if path not in {"/users", "/eventsub/subscriptions", "/chat/messages", "/shared_chat/session"}:
            raise TwitchAPIError("Endpoint Twitch không được phép.")
        for attempt in range(2):
            token = self.provider.get_token(force_refresh=bool(attempt))
            try:
                response = self.http.request(method, HELIX + path, headers={
                    "Authorization": "Bearer " + token,
                    "Client-Id": self.provider.settings.client_id,
                }, **kwargs)
            except httpx.HTTPError:
                if path == "/chat/messages":
                    raise TwitchAPIError("Không xác nhận được trạng thái gửi Twitch; không tự gửi lại để tránh trùng tin.") from None
                raise TransientTwitchError("Mất kết nối Twitch API; đang chờ kết nối lại.") from None
            if response.status_code == 401:
                if not attempt:
                    continue  # Explicit unauthorized means no message was accepted.
                raise AuthError("Twitch từ chối quyền truy cập. Hãy kết nối lại tài khoản bot.")
            if response.status_code == 403:
                raise TwitchAPIError("Twitch từ chối quyền chat hoặc tài khoản không được vào kênh này.")
            if response.status_code == 429:
                if path == "/chat/messages":
                    raise TwitchAPIError("Twitch giới hạn gửi tin; lượt này không tự gửi lại.")
                raise TransientTwitchError("Twitch giới hạn API; đang chờ thử kết nối lại.")
            if response.status_code >= 500:
                if path == "/chat/messages":
                    raise TwitchAPIError("Twitch lỗi khi gửi; không tự gửi lại để tránh trùng tin.")
                raise TransientTwitchError("Twitch tạm thời không sẵn sàng.")
            if response.status_code not in {200, 202}:
                raise TwitchAPIError("Twitch không chấp nhận yêu cầu. Kiểm tra tài khoản và cấu hình kênh.")
            return response
        raise AuthError("Cần kết nối lại Twitch.")

    @staticmethod
    def _json(response: httpx.Response) -> dict:
        try:
            data = response.json()
            if not isinstance(data, dict):
                raise ValueError
            return data
        except (ValueError, TypeError):
            raise TwitchAPIError("Twitch trả về dữ liệu không hợp lệ.") from None

    def resolve_channel(self, login: str) -> str:
        login = login.strip().lower().removeprefix("#")
        if not re.fullmatch(r"[a-z0-9_]{1,25}", login):
            raise TwitchAPIError("Tên kênh Twitch không hợp lệ; chỉ nhập tên, không nhập URL.")
        rows = self._json(self._request("GET", "/users", params={"login": login})).get("data", [])
        if not isinstance(rows, list) or not rows:
            raise TwitchAPIError("Không tìm thấy kênh Twitch.")
        value = rows[0].get("id") if isinstance(rows[0], dict) else None
        if not isinstance(value, str) or not value.isdigit():
            raise TwitchAPIError("Twitch không trả về ID kênh hợp lệ.")
        return value

    def shared_chat_active(self, channel_id: str) -> bool:
        """Fail closed: only a well-formed explicit empty data array means isolated."""
        if not isinstance(channel_id, str) or not channel_id.isdigit():
            raise TwitchAPIError("ID kênh Twitch không hợp lệ.")
        response = self._request("GET", "/shared_chat/session", params={"broadcaster_id": channel_id})
        data = self._json(response).get("data")
        if not isinstance(data, list):
            raise TwitchAPIError("Không xác nhận được trạng thái Shared Chat; không gửi tin.")
        return bool(data)

    def _subscription_arguments(self, session_id: str, broadcaster_id: str) -> dict:
        if self._subscription_credentials is None:
            raise TwitchAPIError("Cần xác thực tài khoản trước khi mở EventSub.")
        identity, token = self._subscription_credentials
        return {"headers": {"Authorization": "Bearer " + token,
                            "Client-Id": self.provider.settings.client_id},
                "json": {"type": "channel.chat.message", "version": "1",
                         "condition": {"broadcaster_user_id": broadcaster_id, "user_id": identity["user_id"]},
                         "transport": {"method": "websocket", "session_id": session_id}},
                "timeout": httpx.Timeout(SUBSCRIBE_HTTP_TIMEOUT_S, connect=2.0, read=5.0, write=1.0, pool=1.0)}

    @staticmethod
    def _subscription_response(response: httpx.Response) -> None:
        if response.status_code == 401:
            # Refresh and a second POST could exceed Twitch's welcome deadline.
            raise AuthError("Twitch từ chối subscription. Kết nối lại tài khoản trước khi thử lại.")
        if response.status_code == 403:
            raise TwitchAPIError("Twitch từ chối quyền nhận chat trong kênh này.")
        if response.status_code == 429 or response.status_code >= 500:
            raise TransientTwitchError("Twitch chưa tạo được subscription; đang chờ kết nối lại.")
        if response.status_code != 202:
            raise TwitchAPIError("Twitch không chấp nhận subscription chat.")

    def subscribe_chat(self, session_id: str, broadcaster_id: str) -> None:
        """Synchronous compatibility API. Receiver uses cancelable async variant."""
        if self._subscription_credentials is None:
            self.identity()
        try:
            response = self.http.post(HELIX + "/eventsub/subscriptions",
                                      **self._subscription_arguments(session_id, broadcaster_id))
        except httpx.HTTPError:
            raise TransientTwitchError("Hết thời gian tạo subscription Twitch.") from None
        self._subscription_response(response)

    async def subscribe_chat_async(self, session_id: str, broadcaster_id: str) -> None:
        """No token I/O or thread here; cancellation aborts the request on deadline."""
        arguments = self._subscription_arguments(session_id, broadcaster_id)
        try:
            if self._async_client is not None:
                response = await self._async_client.post(HELIX + "/eventsub/subscriptions", **arguments)
            else:
                async with httpx.AsyncClient(follow_redirects=False) as client:
                    response = await client.post(HELIX + "/eventsub/subscriptions", **arguments)
        except httpx.HTTPError:
            raise TransientTwitchError("Hết thời gian tạo subscription Twitch.") from None
        self._subscription_response(response)

    def send_chat(self, broadcaster_id: str, text: str, reply_to: str | None = None) -> dict:
        if not text or len(text) > 500:
            raise TwitchAPIError("Tin nhắn Twitch phải có từ 1 đến 500 ký tự.")
        if text.lstrip().startswith(("/", ".")):
            raise TwitchAPIError("Không gửi lệnh điều khiển qua tài khoản bot.")
        body = {"broadcaster_id": broadcaster_id, "sender_id": self.identity()["user_id"],
                "message": text}
        if reply_to:
            body["reply_parent_message_id"] = reply_to
        # Never retry a timeout/5xx/429: a send may have succeeded upstream.
        response = self._request("POST", "/chat/messages", json=body)
        rows = self._json(response).get("data", [])
        if not isinstance(rows, list) or not rows or not isinstance(rows[0], dict):
            raise TwitchAPIError("Không xác nhận được kết quả gửi Twitch; không tự gửi lại.")
        result = rows[0]
        reason = result.get("drop_reason") or {}
        code = reason.get("code", "unknown") if isinstance(reason, dict) else "unknown"
        if not isinstance(code, str) or not re.fullmatch(r"[a-zA-Z0-9_]{1,80}", code):
            code = "unknown"
        return {"is_sent": result.get("is_sent") is True,
                "message_id": result.get("message_id", ""),
                "drop_reason": {"code": code} if result.get("is_sent") is not True else None}


class EventSubReceiver:
    """No outbound WS data. Helix creates subscriptions; websockets handles Pong."""
    def __init__(self, api: TwitchAPI, channel_id: str, on_message, stop: threading.Event,
                 status=lambda value: None, *, connect=None):
        self.api, self.channel_id, self.on_message = api, channel_id, on_message
        self.stop, self.status = stop, status
        self.connect = connect or websockets.connect
        self._last_validate = 0.0
        self._seen: set[str] = set()
        self._seen_order: deque[str] = deque()

    @staticmethod
    def _safe_url(url: str) -> bool:
        try:
            p = urlsplit(url)
            return (p.scheme == "wss" and p.hostname == "eventsub.wss.twitch.tv"
                    and p.port in {None, 443} and not p.username and not p.password and not p.fragment)
        except (TypeError, ValueError):
            return False

    async def _read(self, ws, timeout: float):
        deadline = time.monotonic() + timeout
        while not self.stop.is_set():
            if time.monotonic() - self._last_validate >= 3500:
                await asyncio.to_thread(self.api.identity)
                self._last_validate = time.monotonic()
            left = deadline - time.monotonic()
            if left <= 0:
                raise TimeoutError("EventSub keepalive timed out")
            try:
                message = await asyncio.wait_for(ws.recv(), timeout=min(1, left))
            except asyncio.TimeoutError:
                continue
            try:
                data = json.loads(message)
                if not isinstance(data, dict):
                    raise ValueError
                return data
            except (ValueError, TypeError):
                raise TransientTwitchError("EventSub trả về dữ liệu không hợp lệ.") from None
        raise asyncio.CancelledError

    async def _open(self, url: str):
        if not self._safe_url(url):
            raise TwitchAPIError("Từ chối địa chỉ reconnect EventSub không hợp lệ.")
        ws = await self.connect(url, ping_interval=None, open_timeout=10, close_timeout=2, max_size=131072)
        try:
            welcome = await self._read(ws, 10)
            if welcome.get("metadata", {}).get("message_type") != "session_welcome":
                raise TransientTwitchError("Thiếu EventSub welcome.")
            session = welcome.get("payload", {}).get("session", {})
            if not isinstance(session.get("id"), str) or not session["id"]:
                raise TransientTwitchError("EventSub welcome không có session ID.")
            keepalive = session.get("keepalive_timeout_seconds") or 30
            if not isinstance(keepalive, (int, float)) or not 1 <= keepalive <= 600:
                raise TransientTwitchError("EventSub keepalive không hợp lệ.")
            return ws, session["id"], float(keepalive)
        except BaseException:
            await ws.close()
            raise

    def _notification(self, data: dict) -> str | None:
        metadata = data.get("metadata", {})
        kind = metadata.get("message_type")
        if kind == "revocation":
            self.status("auth_revoked")
            raise AuthError("Quyền nhận chat Twitch bị thu hồi. Dừng bot và kết nối lại.")
        if kind == "session_reconnect":
            url = data.get("payload", {}).get("session", {}).get("reconnect_url")
            if not isinstance(url, str) or not self._safe_url(url):
                raise TwitchAPIError("Từ chối địa chỉ reconnect EventSub không hợp lệ.")
            return url
        if kind != "notification":
            return None
        payload = data.get("payload", {})
        if payload.get("subscription", {}).get("type") != "channel.chat.message":
            return None
        event = payload.get("event", {})
        if not isinstance(event, dict) or event.get("broadcaster_user_id") != self.channel_id:
            return None
        message_id = metadata.get("message_id")
        if isinstance(message_id, str) and message_id:
            if message_id in self._seen:
                return None
            self._seen.add(message_id)
            self._seen_order.append(message_id)
            if len(self._seen_order) > 2000:
                self._seen.discard(self._seen_order.popleft())
        self.on_message(event)
        return None

    async def _migrate(self, old, keepalive: float, url: str):
        """Keep consuming the old socket until the replacement welcome arrives."""
        opening = asyncio.create_task(self._open(url))
        incoming = None
        transferred = False
        try:
            while True:
                incoming = asyncio.create_task(self._read(old, keepalive + 1))
                done, _ = await asyncio.wait({opening, incoming}, return_when=asyncio.FIRST_COMPLETED)
                if incoming in done:
                    self._notification(incoming.result())
                if opening in done:
                    if not incoming.done():
                        incoming.cancel()
                        await asyncio.gather(incoming, return_exceptions=True)
                    result = opening.result()
                    transferred = True
                    return result
        finally:
            if incoming and not incoming.done():
                incoming.cancel()
                await asyncio.gather(incoming, return_exceptions=True)
            if not opening.done():
                opening.cancel()
                await asyncio.gather(opening, return_exceptions=True)
            elif not opening.cancelled() and not transferred:
                # A revocation/error on the old socket must not orphan the new one.
                try:
                    replacement, _, _ = opening.result()
                except BaseException:
                    pass
                else:
                    await replacement.close()

    async def _backoff(self, seconds: float):
        end = time.monotonic() + seconds
        while not self.stop.is_set() and time.monotonic() < end:
            await asyncio.sleep(min(.2, max(0, end - time.monotonic())))

    async def run(self) -> None:
        delay = 1.0
        self.status("connecting")
        try:
            while not self.stop.is_set():
                ws = None
                try:
                    await asyncio.to_thread(self.api.identity)
                    self._last_validate = time.monotonic()
                    ws, session_id, keepalive = await self._open(EVENTSUB)
                    if self.stop.is_set():
                        break
                    async_subscribe = getattr(self.api, "subscribe_chat_async", None)
                    if async_subscribe is not None:
                        operation = async_subscribe(session_id, self.channel_id)
                    else:
                        # Compatibility for injected test transports. Production is async.
                        operation = asyncio.to_thread(self.api.subscribe_chat, session_id, self.channel_id)
                    await asyncio.wait_for(operation, timeout=SUBSCRIBE_DEADLINE_S)
                    self.status("connected")
                    delay = 1.0
                    while not self.stop.is_set():
                        data = await self._read(ws, keepalive + 1)
                        reconnect_url = self._notification(data)
                        if reconnect_url:
                            self.status("reconnecting")
                            old = ws
                            ws, _, keepalive = await self._migrate(old, keepalive, reconnect_url)
                            await old.close()
                            # The transferred session already owns its subscriptions.
                            self.status("connected")
                except (AuthError, TwitchAPIError) as exc:
                    if not isinstance(exc, TransientTwitchError):
                        raise
                    self.status("reconnecting")
                except (OSError, TimeoutError, WebSocketException):
                    self.status("reconnecting")
                except asyncio.CancelledError:
                    if not self.stop.is_set():
                        raise
                finally:
                    if ws is not None:
                        await ws.close()
                if not self.stop.is_set():
                    await self._backoff(delay)
                    delay = min(30.0, delay * 2)
        finally:
            self.status("stopped")
