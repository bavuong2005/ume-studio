"""Mock-only cases imported by the Phase 2 verification-gate module."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path
import socket
import sys
import threading
import unittest
from unittest.mock import patch

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from twitch_audience.api import EventSubClient, HelixClient, MultiSlotHelix
from twitch_bot.api import TwitchAPIError
from twitch_bot.auth import AuthError

__all__ = ["AudienceHelixTests", "AudienceRoutingTests", "AudienceEventSubTests"]


class Clock:
    def __init__(self):
        self.now = 10000.0
    def __call__(self):
        return self.now
    def advance(self, seconds):
        self.now += seconds


class FakeProvider:
    class settings:
        client_id = "fixtureclient"
    def __init__(self, user_id="101", login="slotone", token="fixture-slot-one"):
        self.user_id, self.login, self.token = user_id, login, token
        self.identities = 0
        self.token_calls = 0
        self.refreshes = 0
    def identity(self):
        self.identities += 1
        return {"user_id": self.user_id, "login": self.login}
    def get_token(self, force_refresh=False):
        self.token_calls += 1
        if force_refresh:
            self.refreshes += 1
            self.token = self.token + "-rotated"
        return self.token


class NoDnsMixin:
    def setUp(self):
        super().setUp()
        guard = patch.object(socket, "getaddrinfo", side_effect=AssertionError("External DNS forbidden in offline transport tests"))
        guard.start()
        self.addCleanup(guard.stop)


class AudienceHelixTests(NoDnsMixin, unittest.TestCase):
    def api(self, handler, provider=None, clock=None):
        http = httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=False)
        self.addCleanup(http.close)
        return HelixClient(provider or FakeProvider(), http_client=http,
                           **({"clock": clock} if clock is not None else {}))

    def test_constructor_is_passive_without_provider_or_http_requests(self):
        calls = []
        provider = FakeProvider()
        self.api(lambda request: calls.append(request), provider)
        self.assertEqual(calls, [])
        self.assertEqual(provider.identities, 0)
        self.assertEqual(provider.token_calls, 0)

    def test_user_lookup_returns_identity_and_uses_fixed_helix_endpoint(self):
        calls = []
        def handle(request):
            calls.append(request)
            self.assertEqual(request.method, "GET")
            self.assertEqual(str(request.url.copy_with(query=None)), "https://api.twitch.tv/helix/users")
            self.assertEqual(request.url.params["login"], "target_channel")
            return httpx.Response(200, json={"data": [{"id": "222", "login": "target_channel", "display_name": "Target Channel", "private_extra": "notneeded"}]})
        result = self.api(handle).get_user_by_login("target_channel")
        self.assertEqual(result, {"id": "222", "login": "target_channel", "display_name": "Target Channel"})
        self.assertEqual(len(calls), 1)

    def test_bad_login_never_reaches_http(self):
        api = self.api(lambda request: self.fail("No HTTP for invalid login"))
        for value in ("https://evil.example", "../channel", "space name", "@channel", "x" * 26, None, 123):
            with self.subTest(value=value), self.assertRaises((TwitchAPIError, ValueError)):
                api.get_user_by_login(value)

    def test_missing_or_malformed_user_does_not_become_a_channel_id(self):
        for data in ([], None, [None], [{"id": "notnumeric"}], [{"id": 222}]):
            with self.subTest(data=data), self.assertRaises(TwitchAPIError):
                self.api(lambda request: httpx.Response(200, json={"data": data})).get_user_by_login("target")

    def test_channel_context_is_cached_for_fifteen_minutes_then_refreshed(self):
        clock = Clock()
        requests = []
        def handle(request):
            requests.append(request)
            self.assertEqual(request.url.path, "/helix/channels")
            self.assertEqual(request.url.params["broadcaster_id"], "222")
            return httpx.Response(200, json={"data": [{"broadcaster_id": "222", "game_name": "Game", "title": "Session " + str(len(requests))}]})
        api = self.api(handle, clock=clock)
        first = api.get_channel_info("222")
        self.assertEqual(first, {"broadcaster_id": "222", "game_name": "Game", "title": "Session 1"})
        clock.advance(899)
        self.assertEqual(api.get_channel_info("222"), first)
        self.assertEqual(len(requests), 1)
        clock.advance(1)
        self.assertEqual(api.get_channel_info("222")["title"], "Session 2")
        self.assertEqual(len(requests), 2)

    def test_channel_context_force_refresh_and_cache_copy(self):
        requests = []
        api = self.api(lambda request: (requests.append(request) or httpx.Response(200, json={"data": [{"broadcaster_id": "222", "game_name": "Real Game", "title": "Real Title"}]})))
        first = api.get_channel_info("222")
        first["game_name"] = "Injected local change"
        self.assertEqual(api.get_channel_info("222")["game_name"], "Real Game")
        api.get_channel_info("222", force=True)
        self.assertEqual(len(requests), 2)

    def test_channel_metadata_requires_well_formed_fields(self):
        for data in ([], None, [None], [{"broadcaster_id": "222", "game_name": 12, "title": "Title"}]):
            with self.subTest(data=data), self.assertRaises(TwitchAPIError):
                self.api(lambda request: httpx.Response(200, json={"data": data})).get_channel_info("222")

    def test_arbitrary_endpoints_and_nonnumeric_channel_are_rejected(self):
        api = self.api(lambda request: self.fail("No HTTP expected"))
        for path in ("https://evil.example", "/channels/../../users", "/moderation/bans"):
            with self.subTest(path=path), self.assertRaises(TwitchAPIError):
                api._request("GET", path)
        for channel in ("https://evil.example", "abc", 222, None, ""):
            with self.subTest(channel=channel), self.assertRaises((TwitchAPIError, ValueError)):
                api.get_channel_info(channel)

    def test_send_uses_matching_sender_token_and_reply_parent(self):
        requests = []
        def handle(request):
            requests.append(request)
            self.assertEqual(str(request.url), "https://api.twitch.tv/helix/chat/messages")
            self.assertEqual(request.headers["Authorization"], "Bearer fixture-slot-one")
            self.assertEqual(request.headers["Client-Id"], "fixtureclient")
            self.assertEqual(json.loads(request.content), {"broadcaster_id": "222", "sender_id": "101", "message": "A public reply", "reply_parent_message_id": "original-message"})
            return httpx.Response(200, json={"data": [{"is_sent": True, "message_id": "reply"}]})
        result = self.api(handle).send_chat_message("fixture-slot-one", "222", "101", "A public reply", "original-message")
        self.assertTrue(result["is_sent"])
        self.assertEqual(result["message_id"], "reply")
        self.assertEqual(len(requests), 1)

    def test_wrong_token_or_sender_is_rejected_before_chat_post(self):
        api = self.api(lambda request: self.fail("No HTTP for identity mismatch"))
        for token, sender in (("wrong-slot-token", "101"), ("fixture-slot-one", "102")):
            with self.subTest(sender=sender), self.assertRaises((AuthError, TwitchAPIError, ValueError)):
                api.send_chat_message(token, "222", sender, "A reply")

    def test_invalid_sender_or_broadcaster_never_posts(self):
        api = self.api(lambda request: self.fail("No HTTP expected"))
        for broadcaster, sender in (("bad", "101"), (222, "101"), ("222", "bad"), ("222", 101)):
            with self.subTest(broadcaster=broadcaster, sender=sender), self.assertRaises((AuthError, TwitchAPIError, ValueError)):
                api.send_chat_message("fixture-slot-one", broadcaster, sender, "A reply")

    def test_transport_rejects_overlong_multiline_commands_and_mass_mentions(self):
        api = self.api(lambda request: self.fail("Unsafe public message reached HTTP"))
        for text in (None, "", "   ", "x" * 351, "/ban someone", " .command", "／ban user", "．command", "hello\nworld", "@EVERYONE hello", "hello @here"):
            with self.subTest(text=text), self.assertRaises((TwitchAPIError, ValueError)):
                api.send_chat_message("fixture-slot-one", "222", "101", text)

    def test_send_drop_only_exposes_reason_code(self):
        api = self.api(lambda request: httpx.Response(200, json={"data": [{"is_sent": False, "message_id": "", "drop_reason": {"code": "automod_held", "message": "PRIVATE_PROVIDER_DETAIL"}}]}))
        result = api.send_chat_message("fixture-slot-one", "222", "101", "A reply")
        self.assertIs(result["is_sent"], False)
        self.assertEqual(result["drop_reason"], {"code": "automod_held"})
        self.assertNotIn("PRIVATE_PROVIDER_DETAIL", json.dumps(result))

    def test_truthy_nonboolean_is_sent_is_not_counted_success(self):
        api = self.api(lambda request: httpx.Response(200, json={"data": [{"is_sent": "true"}]}))
        self.assertIs(api.send_chat_message("fixture-slot-one", "222", "101", "A reply")["is_sent"], False)

    def test_malformed_send_response_never_counts_as_sent(self):
        for data in ([], None, [None]):
            with self.subTest(data=data), self.assertRaises(TwitchAPIError):
                self.api(lambda request: httpx.Response(200, json={"data": data})).send_chat_message("fixture-slot-one", "222", "101", "A reply")

    def test_ambiguous_send_never_retries_and_hides_raw_error(self):
        for status in (429, 500, 503, "timeout"):
            requests = []
            def handle(request):
                requests.append(request)
                if status == "timeout":
                    raise httpx.ReadTimeout("PRIVATE_ERROR_BODY", request=request)
                return httpx.Response(status, json={"error": "PRIVATE_ERROR_BODY"})
            api = self.api(handle)
            with self.subTest(status=status), self.assertRaises(TwitchAPIError) as error:
                api.send_chat_message("fixture-slot-one", "222", "101", "A reply")
            self.assertEqual(len(requests), 1)
            self.assertNotIn("PRIVATE_ERROR_BODY", str(error.exception))
            self.assertEqual(api.provider.refreshes, 0)

    def test_explicit_401_refreshes_only_this_provider_once(self):
        requests = []
        def handle(request):
            requests.append(request)
            if len(requests) == 1:
                return httpx.Response(401)
            self.assertEqual(request.headers["Authorization"], "Bearer fixture-slot-one-rotated")
            return httpx.Response(200, json={"data": [{"is_sent": True, "message_id": "reply"}]})
        api = self.api(handle)
        self.assertTrue(api.send_chat_message("fixture-slot-one", "222", "101", "A reply")["is_sent"])
        self.assertEqual(len(requests), 2)
        self.assertEqual(api.provider.refreshes, 1)

    def test_second_401_stops_after_two_posts(self):
        requests = []
        api = self.api(lambda request: (requests.append(request) or httpx.Response(401)))
        with self.assertRaises(AuthError):
            api.send_chat_message("fixture-slot-one", "222", "101", "A reply")
        self.assertEqual(len(requests), 2)
        self.assertEqual(api.provider.refreshes, 1)


class AudienceRoutingTests(NoDnsMixin, unittest.TestCase):
    def clients(self, handler=None, identities=None):
        result = {}
        for number in (1, 2, 3):
            provider = FakeProvider(str((identities or {}).get(number, 100 + number)), "bot" + str(number), "fixture-slot-" + str(number))
            http = httpx.Client(transport=httpx.MockTransport(handler or (lambda request: httpx.Response(200, json={"data": [{"is_sent": True, "message_id": "reply"}]}))))
            self.addCleanup(http.close)
            result["slot_" + str(number)] = HelixClient(provider, http_client=http)
        return result

    def test_listener_prefers_slot_one_even_when_mapping_order_differs(self):
        clients = self.clients()
        bus = MultiSlotHelix({key: clients[key] for key in ("slot_3", "slot_2", "slot_1")})
        self.assertEqual(bus.listener_slot_id(), "slot_1")
        self.assertIs(bus.listener_client(), clients["slot_1"])
        self.assertTrue(all(c.provider.identities == 0 and c.provider.token_calls == 0 for c in clients.values()))

    def test_listener_falls_back_only_to_connected_enabled_slots(self):
        clients = self.clients()
        self.assertEqual(MultiSlotHelix({"slot_3": clients["slot_3"], "slot_2": clients["slot_2"]}).listener_slot_id(), "slot_2")
        bus = MultiSlotHelix(clients)
        self.assertEqual(bus.listener_slot_id(["slot_2", "slot_3"]), "slot_2")
        self.assertEqual(bus.listener_slot_id(["slot_3"]), "slot_3")
        with self.assertRaises((AuthError, TwitchAPIError, ValueError)):
            bus.listener_slot_id([])

    def test_send_uses_only_selected_account_provider(self):
        requests = []
        clients = self.clients(lambda request: (requests.append(request) or httpx.Response(200, json={"data": [{"is_sent": True, "message_id": "reply"}]})))
        result = MultiSlotHelix(clients).send_from_slot("slot_2", "222", "Slot two speaking")
        self.assertTrue(result["is_sent"])
        self.assertEqual(len(requests), 1)
        self.assertEqual(requests[0].headers["Authorization"], "Bearer fixture-slot-2")
        self.assertEqual(json.loads(requests[0].content)["sender_id"], "102")
        for key in ("slot_1", "slot_3"):
            self.assertEqual(clients[key].provider.identities, 0)
            self.assertEqual(clients[key].provider.token_calls, 0)

    def test_three_slots_keep_three_sender_token_pairs(self):
        requests = []
        clients = self.clients(lambda request: (requests.append(request) or httpx.Response(200, json={"data": [{"is_sent": True, "message_id": "reply"}]})))
        bus = MultiSlotHelix(clients)
        for number in (1, 2, 3):
            bus.send_from_slot("slot_" + str(number), "222", "A reply", "parent-" + str(number))
        self.assertEqual(len(requests), 3)
        for number, request in enumerate(requests, 1):
            body = json.loads(request.content)
            self.assertEqual(request.headers["Authorization"], "Bearer fixture-slot-" + str(number))
            self.assertEqual(body["sender_id"], str(100 + number))
            self.assertEqual(body["reply_parent_message_id"], "parent-" + str(number))
            self.assertNotIn("for_source_only", body)

    def test_unknown_or_missing_slot_cannot_fall_back_to_another_sender(self):
        clients = self.clients()
        bus = MultiSlotHelix({"slot_1": clients["slot_1"]})
        for key in ("slot_2", "slot_4", "../slot_1"):
            with self.subTest(key=key), self.assertRaises((AuthError, TwitchAPIError, ValueError)):
                bus.send_from_slot(key, "222", "A reply")
        self.assertEqual(clients["slot_1"].provider.token_calls, 0)
        for mapping in ({}, {"slot_4": clients["slot_1"]}, {"../slot_1": clients["slot_1"]}):
            with self.subTest(mapping=list(mapping)), self.assertRaises((AuthError, TwitchAPIError, ValueError)):
                MultiSlotHelix(mapping)

    def test_duplicate_real_accounts_fail_preflight(self):
        clients = self.clients(identities={1: 101, 2: 101, 3: 103})
        with self.assertRaises((AuthError, TwitchAPIError, ValueError)):
            MultiSlotHelix(clients).validate_identities()

    def test_distinct_accounts_validate_without_exposing_tokens(self):
        clients = self.clients()
        result = MultiSlotHelix(clients).validate_identities()
        self.assertNotIn("fixture-slot-", json.dumps(result))
        self.assertTrue(all(c.provider.identities > 0 for c in clients.values()))

    def test_failed_slot_send_does_not_use_another_account(self):
        requests = []
        def handle(request):
            requests.append(request)
            raise httpx.ReadTimeout("ambiguous", request=request)
        clients = self.clients(handle)
        with self.assertRaises(TwitchAPIError):
            MultiSlotHelix(clients).send_from_slot("slot_2", "222", "A reply")
        self.assertEqual(len(requests), 1)
        self.assertEqual(requests[0].headers["Authorization"], "Bearer fixture-slot-2")
        self.assertEqual(clients["slot_1"].provider.token_calls, 0)
        self.assertEqual(clients["slot_3"].provider.token_calls, 0)


def packet(kind, packet_id=None, **payload):
    return {"metadata": {"message_type": kind, "message_id": packet_id or kind}, "payload": payload}


def welcome(identifier="initial"):
    return packet("session_welcome", session={"id": identifier, "keepalive_timeout_seconds": 30})


def notification(identifier="event", channel="222", source=None):
    event = {"broadcaster_user_id": channel, "chatter_user_id": "888", "message_id": identifier, "message": {"text": "Chat context"}}
    if source is not None:
        event["source_broadcaster_user_id"] = source
    return packet("notification", packet_id=identifier, subscription={"type": "channel.chat.message"}, event=event)


class FakeSocket:
    def __init__(self, packets, events=None, name="socket"):
        self.packets = list(packets)
        self.events = events if events is not None else []
        self.name = name
        self.closed = False
    async def recv(self):
        if not self.packets:
            await asyncio.Future()
        value = self.packets.pop(0)
        if isinstance(value, tuple):
            delay, value = value
            await asyncio.sleep(delay)
        self.events.append((self.name, value["metadata"]["message_type"]))
        return json.dumps(value)
    async def close(self):
        self.closed = True
        self.events.append((self.name, "closed"))
    async def send(self, value):
        raise AssertionError("No application data may be sent through EventSub WebSocket")


class FakeAPI:
    def __init__(self):
        self.subscriptions = []
        self.identities = 0
        self.on_subscribe = lambda: None
    def identity(self):
        self.identities += 1
        return {"user_id": "101", "login": "listener"}
    async def subscribe_chat_async(self, sid, cid):
        self.subscriptions.append((sid, cid))
        self.on_subscribe()


class AudienceEventSubTests(NoDnsMixin, unittest.IsolatedAsyncioTestCase):
    def api(self, async_handler, provider=None):
        sync_http = httpx.Client(transport=httpx.MockTransport(lambda request: self.fail("Unexpected synchronous HTTP")))
        async_http = httpx.AsyncClient(transport=httpx.MockTransport(async_handler))
        self.addCleanup(sync_http.close)
        self.addAsyncCleanup(async_http.aclose)
        return HelixClient(provider or FakeProvider(), http_client=sync_http, async_client=async_http)

    async def test_invalid_channel_is_rejected_before_connect(self):
        for channel in ("bad", 222, None, ""):
            with self.subTest(channel=channel), self.assertRaises((TwitchAPIError, ValueError)):
                EventSubClient(FakeAPI(), channel, lambda event: None, threading.Event(), connect=lambda *args, **kwargs: self.fail("No connect"))

    async def test_receiver_filters_other_channels_shared_sources_and_duplicates(self):
        stop, api, messages = threading.Event(), FakeAPI(), []
        ws = FakeSocket([welcome(), notification("foreign", "999"), notification("shared", source="999"), notification("one"), notification("one"), notification("last")])
        async def connect(*args, **kwargs):
            return ws
        def receive(event):
            messages.append(event["message_id"])
            if event["message_id"] == "last":
                stop.set()
        await asyncio.wait_for(EventSubClient(api, "222", receive, stop, connect=connect).run(), 2)
        self.assertEqual(messages, ["one", "last"])
        self.assertEqual(api.subscriptions, [("initial", "222")])
        self.assertTrue(ws.closed)

    async def test_reconnect_waits_for_new_welcome_before_old_close_without_resubscribe(self):
        stop, api, messages, events, urls = threading.Event(), FakeAPI(), [], [], []
        old = FakeSocket([welcome(), packet("session_reconnect", session={"reconnect_url": "wss://eventsub.wss.twitch.tv/ws?resume=fixture"}), notification("old-event")], events, "old")
        new = FakeSocket([(.03, welcome("resumed")), notification("new-event")], events, "new")
        async def connect(url, **kwargs):
            urls.append(url)
            return old if len(urls) == 1 else new
        def receive(event):
            messages.append(event["message_id"])
            if event["message_id"] == "new-event":
                stop.set()
        await asyncio.wait_for(EventSubClient(api, "222", receive, stop, connect=connect).run(), 2)
        self.assertEqual(messages, ["old-event", "new-event"])
        self.assertEqual(len(api.subscriptions), 1)
        self.assertEqual(len(urls), 2)
        self.assertLess(events.index(("new", "session_welcome")), events.index(("old", "closed")))
        self.assertTrue(old.closed and new.closed)

    async def test_revocation_closes_listener_without_reconnect(self):
        stop, api, statuses, urls = threading.Event(), FakeAPI(), [], []
        ws = FakeSocket([welcome(), packet("revocation", subscription={"status": "authorization_revoked"})])
        async def connect(url, **kwargs):
            urls.append(url)
            return ws
        with self.assertRaises(AuthError):
            await EventSubClient(api, "222", lambda event: None, stop, statuses.append, connect=connect).run()
        self.assertEqual(len(urls), 1)
        self.assertIn("auth_revoked", statuses)
        self.assertTrue(ws.closed)

    async def test_reconnect_url_rejects_untrusted_host(self):
        ws = FakeSocket([welcome(), packet("session_reconnect", session={"reconnect_url": "wss://evil.example/ws"})])
        urls = []
        async def connect(url, **kwargs):
            urls.append(url)
            return ws
        with self.assertRaises(TwitchAPIError):
            await EventSubClient(FakeAPI(), "222", lambda event: None, threading.Event(), connect=connect).run()
        self.assertEqual(len(urls), 1)
        self.assertTrue(ws.closed)

    async def test_keepalive_timeout_establishes_fresh_subscription(self):
        stop, api, urls = threading.Event(), FakeAPI(), []
        first, second = FakeSocket([welcome("old")]), FakeSocket([welcome("new"), notification("done")])
        async def connect(url, **kwargs):
            urls.append(url)
            return first if len(urls) == 1 else second
        receiver = EventSubClient(api, "222", lambda event: stop.set(), stop, connect=connect)
        original = receiver._read
        async def read(ws, timeout):
            if ws is first and not first.packets:
                raise TimeoutError("simulated lost keepalive")
            return await original(ws, timeout)
        async def immediate_backoff(seconds):
            pass
        receiver._read = read
        receiver._backoff = immediate_backoff
        await asyncio.wait_for(receiver.run(), 2)
        self.assertEqual(api.subscriptions, [("old", "222"), ("new", "222")])
        self.assertTrue(first.closed and second.closed)

    async def test_stop_interrupts_a_quiet_socket(self):
        stop = threading.Event()
        ws = FakeSocket([welcome()])
        async def connect(*args, **kwargs):
            return ws
        task = asyncio.create_task(EventSubClient(FakeAPI(), "222", lambda event: None, stop, connect=connect).run())
        await asyncio.sleep(.02)
        stop.set()
        await asyncio.wait_for(task, 2)
        self.assertTrue(ws.closed)

    async def test_identity_prevalidated_before_socket_and_subscription_is_async(self):
        events, stop = [], threading.Event()
        class Provider(FakeProvider):
            def identity(self):
                events.append("identity")
                return super().identity()
            def get_token(self, force_refresh=False):
                events.append("token")
                return super().get_token(force_refresh)
        async def handle(request):
            events.append("subscribe")
            self.assertEqual(request.url.path, "/helix/eventsub/subscriptions")
            self.assertIn("opened", events)
            self.assertEqual(request.extensions["timeout"], {"connect": 2., "read": 5., "write": 1., "pool": 1.})
            self.assertEqual(json.loads(request.content)["condition"], {"broadcaster_user_id": "222", "user_id": "101"})
            return httpx.Response(202, json={"data": []})
        api = self.api(handle, Provider())
        ws = FakeSocket([welcome(), notification("done")])
        async def connect(*args, **kwargs):
            events.append("opened")
            return ws
        await asyncio.wait_for(EventSubClient(api, "222", lambda event: stop.set(), stop, connect=connect).run(), 2)
        self.assertLess(events.index("identity"), events.index("opened"))
        self.assertLess(events.index("token"), events.index("opened"))
        self.assertEqual(events.count("subscribe"), 1)
        self.assertEqual(events.count("token"), 1)

    async def test_subscription_deadline_cancels_request_before_late_acceptance(self):
        cancelled, accepted, stop, statuses = asyncio.Event(), [], threading.Event(), []
        async def handle(request):
            try:
                await asyncio.sleep(1)
                accepted.append(True)
                return httpx.Response(202, json={"data": []})
            except asyncio.CancelledError:
                cancelled.set()
                raise
        api = self.api(handle)
        ws = FakeSocket([welcome()])
        async def connect(*args, **kwargs):
            return ws
        receiver = EventSubClient(api, "222", lambda event: None, stop, statuses.append, connect=connect)
        async def no_retry(seconds):
            stop.set()
        receiver._backoff = no_retry
        with patch("twitch_bot.api.SUBSCRIBE_DEADLINE_S", .025):
            await asyncio.wait_for(receiver.run(), .7)
        self.assertTrue(cancelled.is_set())
        self.assertFalse(accepted)
        self.assertNotIn("connected", statuses)
        self.assertTrue(ws.closed)

    async def test_explicit_subscription_binds_listener_and_rejects_other_identity(self):
        requests = []
        async def handle(request):
            requests.append(request)
            return httpx.Response(202, json={"data": []})
        api = self.api(handle)
        with self.assertRaises((AuthError, TwitchAPIError)):
            await api.create_chat_subscription("session", "222", "101")
        api.identity()
        with self.assertRaises((AuthError, TwitchAPIError)):
            await api.create_chat_subscription("session", "222", "102")
        self.assertEqual(requests, [])
        await api.create_chat_subscription("session", "222", "101")
        self.assertEqual(len(requests), 1)
        self.assertEqual(json.loads(requests[0].content)["condition"]["user_id"], "101")

    async def test_subscription_401_does_not_refresh_or_retry_inside_welcome_budget(self):
        requests = []
        async def handle(request):
            requests.append(request)
            return httpx.Response(401)
        api = self.api(handle)
        api.identity()
        with self.assertRaises(AuthError):
            await api.create_chat_subscription("session", "222", "101")
        self.assertEqual(len(requests), 1)
        self.assertEqual(api.provider.refreshes, 0)

    async def test_quiet_listener_still_revalidates_periodically(self):
        stop, api = threading.Event(), FakeAPI()
        ws = FakeSocket([welcome(), notification("done")])
        async def connect(*args, **kwargs):
            return ws
        receiver = EventSubClient(api, "222", lambda event: stop.set(), stop, connect=connect)
        api.on_subscribe = lambda: setattr(receiver, "_last_validate", 0)
        await asyncio.wait_for(receiver.run(), 2)
        self.assertGreaterEqual(api.identities, 2)
