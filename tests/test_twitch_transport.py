"""Offline OAuth/Helix/EventSub regression. No Twitch/Modal endpoint is contacted."""
from __future__ import annotations
import asyncio
import hashlib
import base64
import json
from pathlib import Path
import socket
import sys
import tempfile
import threading
import time
import unittest
from urllib.parse import parse_qs, urlsplit
from unittest.mock import patch

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from twitch_bot.auth import AuthError, AuthManager, AuthSettings, SCOPES, TokenProvider, TokenStore
from twitch_bot.api import EventSubReceiver, TwitchAPI, TwitchAPIError


def token_identity(**updates):
    return {"client_id": "testclient", "user_id": "11", "login": "testbot",
            "scopes": sorted(SCOPES), "expires_in": 3600, **updates}


class AuthTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "private/tokens.json"
        self.settings = AuthSettings("testclient", token_path=self.path)
        self.store = TokenStore(self.path)

    def tearDown(self):
        self.tmp.cleanup()

    def provider(self, handler):
        return TokenProvider(self.settings, self.store, httpx.Client(transport=httpx.MockTransport(handler)))

    def seed(self, **kwargs):
        self.store.save({"access_token": "fixture-access", "refresh_token": "fixture-refresh", **kwargs})

    def test_public_pkce_settings_and_repr(self):
        self.settings.validate()
        secret = AuthSettings("testclient", "fixture-confidential")
        self.assertNotIn("fixture-confidential", repr(secret))
        for url in ["https://evil.example/callback", "http://0.0.0.0:8765/callback",
                    "http://localhost:8765/not-callback", "http://localhost:8765/callback?x=1"]:
            with self.assertRaises(AuthError):
                AuthSettings("testclient", redirect_uri=url).validate()

    def test_missing_token_snapshot_does_not_create_secret_files(self):
        manager = AuthManager(self.settings)
        self.assertEqual(manager.snapshot()["status"], "idle")
        self.assertFalse(self.path.parent.exists())

    def test_store_roundtrip_and_clear(self):
        self.seed()
        self.assertEqual(self.store.load()["access_token"], "fixture-access")
        self.assertFalse(self.path.with_name(self.path.name + ".tmp").exists())
        self.store.clear()
        self.assertEqual(self.store.load(), {})

    def test_atomic_store_retries_short_windows_replace_contention(self):
        self.seed()
        import os
        replace = os.replace
        calls = []
        def contended(source, target):
            calls.append((source,target))
            if len(calls) <= 2:
                raise PermissionError("fixture-read-lock")
            return replace(source,target)
        with patch("twitch_bot.auth.os.replace",side_effect=contended), patch("twitch_bot.auth.time.sleep") as sleep:
            self.store.save({"access_token":"fixture-replacement","refresh_token":"fixture-refresh"})
        self.assertEqual(len(calls),3)
        self.assertEqual(sleep.call_count,2)
        self.assertEqual(self.store.load()["access_token"],"fixture-replacement")

    def test_atomic_store_failure_preserves_old_file_and_removes_temp(self):
        self.seed()
        with patch("twitch_bot.auth.os.replace",side_effect=PermissionError("fixture-sensitive")) as replace, patch("twitch_bot.auth.time.sleep") as sleep:
            with self.assertRaises(AuthError) as raised:
                self.store.save({"access_token":"fixture-new","refresh_token":"fixture-refresh"})
        self.assertEqual(replace.call_count,5)
        self.assertEqual(sleep.call_count,4)
        self.assertNotIn("fixture-sensitive",str(raised.exception))
        self.assertEqual(self.store.load()["access_token"],"fixture-access")
        self.assertFalse(self.path.with_name(self.path.name+".tmp").exists())

    def test_invalid_store_has_safe_error(self):
        self.path.parent.mkdir(parents=True)
        self.path.write_text("fixture-sensitive-malformed", encoding="utf-8")
        with self.assertRaises(AuthError) as raised:
            self.store.load()
        self.assertNotIn("fixture-sensitive", str(raised.exception))

    def test_validate_startup_hourly_and_identity(self):
        self.seed()
        calls = []
        def handler(request):
            calls.append(request)
            return httpx.Response(200, json=token_identity())
        p = self.provider(handler)
        self.assertEqual(p.identity(), {"user_id": "11", "login": "testbot"})
        p.get_token()
        self.assertEqual(len(calls), 1)
        p._validated_at -= 3600
        p.get_token()
        self.assertEqual(len(calls), 2)

    def test_wrong_client_scope_and_user_are_rejected(self):
        for data in [token_identity(client_id="other"), token_identity(scopes=[]),
                     token_identity(user_id=None), token_identity(login="")]:
            self.seed()
            p = self.provider(lambda request: httpx.Response(200, json=data))
            with self.assertRaises(AuthError):
                p.get_token()

    def test_401_refresh_replaces_rotated_token(self):
        self.seed()
        calls = []
        def handler(request):
            calls.append(request)
            if request.url.path.endswith("/token"):
                params = parse_qs(request.content.decode())
                self.assertNotIn("client_secret", params)
                self.assertEqual(params["refresh_token"], ["fixture-refresh"])
                return httpx.Response(200, json={"access_token": "fixture-new", "refresh_token": "fixture-rotated"})
            if request.headers["Authorization"] == "OAuth fixture-access":
                return httpx.Response(401)
            return httpx.Response(200, json=token_identity())
        p = self.provider(handler)
        self.assertEqual(p.get_token(), "fixture-new")
        self.assertEqual(self.store.load()["refresh_token"], "fixture-rotated")
        self.assertEqual(len(calls), 3)

    def test_confidential_refresh_includes_secret_only_in_body(self):
        self.seed()
        settings = AuthSettings("testclient", "fixture-confidential", token_path=self.path)
        def handler(request):
            self.assertNotIn("fixture-confidential", str(request.url))
            if request.url.path.endswith("/token"):
                self.assertEqual(parse_qs(request.content.decode())["client_secret"], ["fixture-confidential"])
                return httpx.Response(200, json={"access_token":"fixture-new", "refresh_token":"fixture-rotated"})
            return httpx.Response(200,json=token_identity())
        p=TokenProvider(settings,self.store,httpx.Client(transport=httpx.MockTransport(handler)))
        self.assertEqual(p.get_token(force_refresh=True),"fixture-new")

    def test_invalid_refresh_safe_error_and_no_retry(self):
        self.seed()
        calls = []
        def handler(request):
            calls.append(request)
            return httpx.Response(401, json={"message": "fixture-access fixture-refresh"})
        with self.assertRaises(AuthError) as raised:
            self.provider(handler).get_token()
        self.assertEqual(len(calls), 2)
        self.assertNotIn("fixture", str(raised.exception))

    def test_refresh_cannot_change_identity(self):
        self.seed(user_id="11")
        def handler(request):
            if request.url.path.endswith("/token"):
                return httpx.Response(200, json={"access_token": "fixture-new", "refresh_token": "fixture-rotated"})
            return httpx.Response(200, json=token_identity(user_id="22"))
        with self.assertRaises(AuthError):
            self.provider(handler).get_token(force_refresh=True)

    def test_snapshot_keeps_error_when_old_account_exists(self):
        self.seed(login="testbot")
        manager = AuthManager(self.settings)
        manager._set("error", "Test error")
        self.assertEqual(manager.snapshot()["status"], "error")

    def test_oauth_wrong_state_denial_and_cancel(self):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        settings = AuthSettings("testclient", redirect_uri=f"http://localhost:{port}/callback", token_path=self.path)
        manager = AuthManager(settings)
        try:
            url = manager.begin()
            params = parse_qs(urlsplit(url).query)
            self.assertEqual(params["code_challenge_method"], ["S256"])
            self.assertNotIn("client_secret", params)
            self.assertEqual(set(params["scope"][0].split()), SCOPES)
            with httpx.Client(trust_env=False) as local:
                bad = local.get(f"http://127.0.0.1:{port}/callback", params={"code":"fixture-code", "state":"wrong"})
                self.assertEqual(bad.status_code, 400)
                self.assertEqual(manager.snapshot()["status"], "pending")
                denied = local.get(f"http://127.0.0.1:{port}/callback", params={"error":"access_denied", "state":params["state"][0]})
                self.assertEqual(denied.status_code, 400)
                self.assertEqual(denied.headers["Cache-Control"], "no-store")
            self.assertEqual(manager.snapshot()["status"], "error")
            self.assertFalse(self.path.exists())
        finally:
            manager.cancel()

    def test_pkce_success_callback_saves_validated_account(self):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        settings = AuthSettings("testclient", redirect_uri=f"http://localhost:{port}/callback", token_path=self.path)
        params = {}
        def handler(request):
            if request.url.path.endswith("/token"):
                body = parse_qs(request.content.decode())
                challenge=base64.urlsafe_b64encode(hashlib.sha256(body["code_verifier"][0].encode()).digest()).rstrip(b"=").decode()
                self.assertEqual(challenge, params["code_challenge"][0])
                self.assertEqual(body["code"], ["fixture-code"])
                return httpx.Response(200, json={"access_token":"fixture-access", "refresh_token":"fixture-refresh"})
            return httpx.Response(200, json=token_identity())
        provider = TokenProvider(settings, self.store, httpx.Client(transport=httpx.MockTransport(handler)))
        manager = AuthManager(settings, provider)
        try:
            params.update(parse_qs(urlsplit(manager.begin()).query))
            with httpx.Client(trust_env=False) as local:
                response = local.get(f"http://127.0.0.1:{port}/callback", params={"code":"fixture-code", "state":params["state"][0]})
            self.assertEqual(response.status_code, 200)
            self.assertNotIn("fixture-access", response.text)
            self.assertEqual(manager.snapshot()["login"], "testbot")
            self.assertEqual(self.store.load()["user_id"], "11")
        finally:
            manager.cancel()


class FakeProvider:
    class settings:
        client_id = "testclient"
    def __init__(self):
        self.refreshes = 0
    def identity(self):
        return {"user_id":"11", "login":"testbot"}
    def get_token(self, force_refresh=False):
        self.refreshes += int(force_refresh)
        return "fixture-token"


class APITests(unittest.TestCase):
    def api(self, handler):
        return TwitchAPI(FakeProvider(), httpx.Client(transport=httpx.MockTransport(handler)))

    def test_resolve_channel_and_subscribe_uses_bot_identity(self):
        calls=[]
        def handler(request):
            calls.append(request)
            if request.method == "GET":
                self.assertEqual(request.url.params["login"], "streamer")
                return httpx.Response(200, json={"data":[{"id":"22"}]})
            body=json.loads(request.content)
            self.assertEqual(body["condition"],{"broadcaster_user_id":"22", "user_id":"11"})
            self.assertEqual(body["transport"],{"method":"websocket", "session_id":"session"})
            return httpx.Response(202, json={"data":[]})
        api=self.api(handler)
        self.assertEqual(api.resolve_channel("#Streamer"),"22")
        api.subscribe_chat("session","22")
        self.assertEqual(len(calls),2)

    def test_shared_chat_no_session_and_active(self):
        for data, expected in [([],False),([{"session_id":"shared","participants":[]}],True)]:
            def handler(request):
                self.assertEqual(request.url.path,"/helix/shared_chat/session")
                self.assertEqual(request.url.params["broadcaster_id"],"22")
                return httpx.Response(200,json={"data":data})
            self.assertEqual(self.api(handler).shared_chat_active("22"),expected)

    def test_shared_chat_malformed_or_http_failure_never_means_false(self):
        for response in [httpx.Response(200,json={}),httpx.Response(200,json={"data":None}),
                         httpx.Response(404),httpx.Response(403),httpx.Response(503)]:
            with self.assertRaises(TwitchAPIError):
                self.api(lambda request:response).shared_chat_active("22")

    def test_shared_chat_requires_numeric_channel(self):
        def handler(request):raise AssertionError("No HTTP expected")
        with self.assertRaises(TwitchAPIError):
            self.api(handler).shared_chat_active("https://evil.example")

    def test_send_reply_does_not_set_app_token_only_option(self):
        def handler(request):
            body=json.loads(request.content)
            self.assertEqual(body["reply_parent_message_id"], "parent")
            self.assertEqual(body["sender_id"], "11")
            self.assertNotIn("for_source_only", body)
            return httpx.Response(200,json={"data":[{"is_sent":True,"message_id":"reply"}]})
        self.assertTrue(self.api(handler).send_chat("22","hello","parent")["is_sent"])

    def test_explicit_401_refresh_once(self):
        calls=[]
        def handler(request):
            calls.append(request)
            if len(calls)==1:return httpx.Response(401)
            return httpx.Response(200,json={"data":[{"is_sent":True,"message_id":"reply"}]})
        api=self.api(handler)
        self.assertTrue(api.send_chat("22","hello")["is_sent"])
        self.assertEqual(api.provider.refreshes,1)
        self.assertEqual(len(calls),2)

    def test_ambiguous_send_never_retried(self):
        for code in [429,500,503,"timeout"]:
            calls=[]
            def handler(request):
                calls.append(request)
                if code=="timeout":raise httpx.ReadTimeout("fixture-sensitive",request=request)
                return httpx.Response(code,json={"error":"fixture-sensitive"})
            with self.assertRaises(TwitchAPIError) as raised:
                self.api(handler).send_chat("22","hello")
            self.assertEqual(len(calls),1)
            self.assertNotIn("fixture-sensitive",str(raised.exception))

    def test_reject_arbitrary_endpoint_or_channel(self):
        def handler(request):raise AssertionError("No HTTP expected")
        api=self.api(handler)
        for channel in ["https://evil.example", "space name", "a"*26]:
            with self.assertRaises(TwitchAPIError):api.resolve_channel(channel)
        with self.assertRaises(TwitchAPIError):api._request("GET","https://evil.example")

    def test_send_drop_code_and_no_raw_body(self):
        api=self.api(lambda request:httpx.Response(200,json={"data":[{"is_sent":False,"drop_reason":{"code":"automod_held","message":"fixture-sensitive"}}]}))
        result=api.send_chat("22","hello")
        self.assertFalse(result["is_sent"])
        self.assertEqual(result["drop_reason"],{"code":"automod_held"})
        self.assertNotIn("fixture-sensitive",str(result))

    def test_send_length_and_commands_rejected_without_http(self):
        def handler(request):raise AssertionError("No HTTP expected")
        api=self.api(handler)
        for text in ["", "x"*501, "/ban user", ".command"]:
            with self.assertRaises(TwitchAPIError):api.send_chat("22",text)


def packet(kind, **payload):
    return {"metadata":{"message_type":kind, "message_id":payload.pop("packet_id",kind)}, "payload":payload}

def welcome(identifier="s"):
    return packet("session_welcome",session={"id":identifier,"keepalive_timeout_seconds":30})

def notification(identifier="event"):
    return packet("notification",packet_id=identifier,subscription={"type":"channel.chat.message"},
                  event={"broadcaster_user_id":"22","chatter_user_id":"33","message_id":identifier,"message":{"text":"!ai hello"}})


class FakeSocket:
    def __init__(self, packets, events=None, name="socket"):
        self.packets=list(packets)
        self.closed=False
        self.events=events if events is not None else []
        self.name=name
    async def recv(self):
        if not self.packets:
            await asyncio.Future()
        value=self.packets.pop(0)
        if isinstance(value,tuple):
            delay,value=value
            await asyncio.sleep(delay)
        self.events.append((self.name,value["metadata"]["message_type"]))
        return json.dumps(value)
    async def close(self):
        self.closed=True
        self.events.append((self.name,"closed"))


class FakeAPI:
    def __init__(self):self.subscriptions=[];self.identities=0
    def identity(self):self.identities+=1;return {"user_id":"11","login":"testbot"}
    def subscribe_chat(self,sid,cid):self.subscriptions.append((sid,cid))


class ReceiverTests(unittest.IsolatedAsyncioTestCase):
    async def test_receive_original_event_dedupe_and_stop(self):
        stop=threading.Event();api=FakeAPI();messages=[]
        ws=FakeSocket([welcome(),notification(),notification(),notification("last")])
        async def connect(*args,**kwargs):return ws
        def received(event):
            messages.append(event)
            if event["message_id"]=="last":stop.set()
        receiver=EventSubReceiver(api,"22",received,stop,connect=connect)
        await asyncio.wait_for(receiver.run(),3)
        self.assertEqual([e["message_id"] for e in messages],["event","last"])
        self.assertEqual(messages[0]["message"]["text"],"!ai hello")
        self.assertEqual(api.subscriptions,[("s","22")])
        self.assertTrue(ws.closed)

    async def test_reconnect_transfer_does_not_resubscribe_or_drop_old(self):
        stop=threading.Event();api=FakeAPI();messages=[];events=[]
        old=FakeSocket([welcome(),packet("session_reconnect",session={"reconnect_url":"wss://eventsub.wss.twitch.tv/ws?resume=fixture"}),notification("old-event")],events,"old")
        new=FakeSocket([(.04,welcome("resumed")),notification("new-event")],events,"new")
        urls=[]
        async def connect(url,**kwargs):
            urls.append(url);return old if len(urls)==1 else new
        def received(event):
            messages.append(event["message_id"])
            if event["message_id"]=="new-event":stop.set()
        await asyncio.wait_for(EventSubReceiver(api,"22",received,stop,connect=connect).run(),3)
        self.assertEqual(messages,["old-event","new-event"])
        self.assertEqual(len(api.subscriptions),1)
        self.assertLess(events.index(("new","session_welcome")),events.index(("old","closed")))

    async def test_revocation_fatal_without_reconnect(self):
        stop=threading.Event();api=FakeAPI();urls=[];statuses=[]
        ws=FakeSocket([welcome(),packet("revocation",subscription={"status":"authorization_revoked"})])
        async def connect(url,**kwargs):urls.append(url);return ws
        with self.assertRaises(AuthError):
            await EventSubReceiver(api,"22",lambda e:None,stop,statuses.append,connect=connect).run()
        self.assertEqual(len(urls),1)
        self.assertTrue(ws.closed)
        self.assertIn("auth_revoked",statuses)
        self.assertLess(statuses.index("auth_revoked"),statuses.index("stopped"))

    async def test_bad_reconnect_url_rejected_before_connect(self):
        stop=threading.Event();api=FakeAPI();urls=[]
        ws=FakeSocket([welcome(),packet("session_reconnect",session={"reconnect_url":"wss://evil.example/ws"})])
        async def connect(url,**kwargs):urls.append(url);return ws
        with self.assertRaises(TwitchAPIError):
            await EventSubReceiver(api,"22",lambda e:None,stop,connect=connect).run()
        self.assertEqual(len(urls),1)
        for url in ["wss://eventsub.wss.twitch.tv.evil/ws","ws://eventsub.wss.twitch.tv/ws", "wss://eventsub.wss.twitch.tv:1234/ws"]:
            self.assertFalse(EventSubReceiver._safe_url(url))

    async def test_subscription_prepares_identity_before_ws_and_uses_short_http_timeout(self):
        stop=threading.Event();events=[]
        class Provider(FakeProvider):
            def identity(self):
                events.append("validated")
                return super().identity()
            def get_token(self,force_refresh=False):
                events.append("token")
                return super().get_token(force_refresh)
        async def handler(request):
            events.append("subscribe")
            self.assertIn("opened",events)
            self.assertEqual(request.extensions["timeout"],{"connect":2.,"read":5.,"write":1.,"pool":1.})
            return httpx.Response(202,json={"data":[]})
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            api=TwitchAPI(Provider(),async_client=http)
            ws=FakeSocket([welcome(),notification("done")])
            async def connect(url,**kwargs):
                events.append("opened")
                return ws
            await asyncio.wait_for(EventSubReceiver(api,"22",lambda e:stop.set(),stop,connect=connect).run(),3)
        self.assertLess(events.index("validated"),events.index("opened"))
        self.assertLess(events.index("token"),events.index("opened"))
        self.assertEqual(events.count("token"),1)

    async def test_subscription_deadline_cancels_http_before_any_late_post(self):
        stop=threading.Event();cancelled=asyncio.Event();accepted=[];statuses=[]
        async def handler(request):
            try:
                await asyncio.sleep(1)
                accepted.append(True)
                return httpx.Response(202,json={"data":[]})
            except asyncio.CancelledError:
                cancelled.set()
                raise
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            api=TwitchAPI(FakeProvider(),async_client=http)
            ws=FakeSocket([welcome()])
            async def connect(url,**kwargs):return ws
            receiver=EventSubReceiver(api,"22",lambda e:None,stop,statuses.append,connect=connect)
            async def no_retry(seconds):stop.set()
            receiver._backoff=no_retry
            with patch("twitch_bot.api.SUBSCRIBE_DEADLINE_S",.025):
                await asyncio.wait_for(receiver.run(),.5)
        self.assertTrue(cancelled.is_set())
        self.assertFalse(accepted)
        self.assertTrue(ws.closed)
        self.assertNotIn("connected",statuses)
        self.assertIn("reconnecting",statuses)

    async def test_async_subscription_requires_prevalidated_credentials(self):
        api=TwitchAPI(FakeProvider())
        with self.assertRaises(TwitchAPIError):
            await api.subscribe_chat_async("session","22")

    async def test_async_subscription_401_is_not_retried_in_welcome_budget(self):
        posts=[]
        async def handler(request):
            posts.append(request)
            return httpx.Response(401)
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            api=TwitchAPI(FakeProvider(),async_client=http)
            api.identity()
            with self.assertRaises(AuthError):
                await api.subscribe_chat_async("session","22")
        self.assertEqual(len(posts),1)
        self.assertEqual(api.provider.refreshes,0)

    async def test_keepalive_timeout_reconnects_with_new_subscription(self):
        stop=threading.Event();api=FakeAPI();urls=[]
        first=FakeSocket([welcome("old")])
        second=FakeSocket([welcome("new"),notification("done")])
        async def connect(url,**kwargs):
            urls.append(url)
            return first if len(urls)==1 else second
        def receive(event):stop.set()
        receiver=EventSubReceiver(api,"22",receive,stop,connect=connect)
        original_read=receiver._read
        async def read(ws,timeout):
            if ws is first and not first.packets:
                raise TimeoutError("fixture keepalive")
            return await original_read(ws,timeout)
        receiver._read=read
        async def no_wait(seconds):pass
        receiver._backoff=no_wait
        await asyncio.wait_for(receiver.run(),3)
        self.assertEqual(api.subscriptions,[("old","22"),("new","22")])
        self.assertTrue(first.closed)
        self.assertTrue(second.closed)

    async def test_quiet_receiver_calls_hourly_validation(self):
        stop=threading.Event();api=FakeAPI();ws=FakeSocket([welcome(),notification("done")])
        async def connect(url,**kwargs):return ws
        receiver=EventSubReceiver(api,"22",lambda event:stop.set(),stop,connect=connect)
        original=receiver._notification
        # Force validation expiry after subscription but before event processing.
        old_subscribe=api.subscribe_chat
        def subscribe(sid,cid):
            old_subscribe(sid,cid)
            receiver._last_validate=0
        api.subscribe_chat=subscribe
        await asyncio.wait_for(receiver.run(),3)
        self.assertGreaterEqual(api.identities,2)

    async def test_stop_interrupts_quiet_receiver(self):
        stop=threading.Event();api=FakeAPI();ws=FakeSocket([welcome()])
        async def connect(url,**kwargs):return ws
        task=asyncio.create_task(EventSubReceiver(api,"22",lambda e:None,stop,connect=connect).run())
        await asyncio.sleep(.05);stop.set()
        await asyncio.wait_for(task,2)
        self.assertTrue(ws.closed)

if __name__=="__main__":
    unittest.main()
