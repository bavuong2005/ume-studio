"""Gate 2 auth cases, imported by test_audience_auth_api.py; HTTP/sockets mocked."""
from __future__ import annotations

import base64
from dataclasses import replace
import hashlib
from io import BytesIO
import importlib.util
import json
from pathlib import Path
import socket
import sys
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlencode, urlsplit

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from twitch_audience import auth as audience_auth
from twitch_audience.auth import AudienceAuth, AuthError, AuthSettings, TokenStore, slot_token_path
from twitch_bot import auth as base_auth

__all__ = ["AudienceAuthTests", "AudienceOAuthCallbackTests"]


class FakeThread:
    def __init__(self, *, target, **kwargs):
        self.target = target
        self.alive = False
    def start(self):
        self.alive = True
    def is_alive(self):
        return self.alive
    def join(self, timeout=None):
        self.alive = False


class FakeHTTPServer:
    created = []
    def __init__(self, address, handler):
        self.address, self.handler, self.closed = address, handler, False
        self.created.append(self)
    def server_close(self):
        self.closed = True
    def handle_request(self):
        raise AssertionError("Tests drive the callback directly; no socket calls")


class AuthCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.secret_dir = self.root / "private"
        self.calls = []
        self.validates = []
        self.exchanges = []
        self.override = {}
        self.rotation = 0
        self.http = httpx.Client(transport=httpx.MockTransport(self.handle_http))
        self.settings = AuthSettings(client_id="fixtureClient", token_path=self.root / "never-use-old-token.json")
        self.auth = AudienceAuth(self.settings, secrets_dir=self.secret_dir, http_client=self.http)
        self.network = patch.object(socket, "socket", side_effect=AssertionError("Real sockets forbidden"))
        self.network.start()
    def tearDown(self):
        self.auth.close()
        self.http.close()
        self.network.stop()
        self.tmp.cleanup()
    def handle_http(self, request):
        self.calls.append((request.method, str(request.url)))
        if str(request.url) == base_auth.TOKEN_URL:
            form = {key: values[0] for key, values in parse_qs(request.content.decode()).items()}
            self.exchanges.append(form)
            if form.get("grant_type") == "authorization_code":
                index = int(form["code"].rsplit("_", 1)[1])
                return httpx.Response(200, json={"access_token": f"fixture_access_{index}", "refresh_token": f"fixture_refresh_{index}"})
            self.rotation += 1
            index = int(form["refresh_token"].rsplit("_", 1)[1])
            return httpx.Response(200, json={"access_token": f"fixture_rotated_{self.rotation}_{index}", "refresh_token": f"fixture_refresh_rotated_{index}"})
        if str(request.url) == base_auth.VALIDATE_URL:
            token = request.headers["Authorization"].removeprefix("OAuth ")
            self.validates.append(token)
            index = int(token.rsplit("_", 1)[1])
            data = {"client_id": "fixtureClient", "user_id": str(100+index), "login": f"bot_{index}",
                    "scopes": sorted(base_auth.SCOPES), "expires_in": 3600}
            data.update(self.override)
            return httpx.Response(200, json=data)
        raise AssertionError("Unexpected HTTP endpoint")
    def connect(self, slot_id):
        index = slot_id.rsplit("_", 1)[1]
        return self.auth.provider(slot_id).exchange_code(f"fixture_code_{index}", "v" * 64)
    def connect_all(self):
        for slot_id in ("slot_1", "slot_2", "slot_3"):
            self.connect(slot_id)


class AudienceAuthTests(AuthCase):
    def test_import_has_no_env_token_network_or_callback_side_effect(self):
        with patch.object(base_auth, "load_dotenv", side_effect=AssertionError("No .env read")), \
             patch.object(TokenStore, "load", side_effect=AssertionError("No token read")), \
             patch.object(base_auth, "HTTPServer", side_effect=AssertionError("No callback server")), \
             patch.object(base_auth.httpx, "Client", side_effect=AssertionError("No HTTP-client creation")):
            spec = importlib.util.spec_from_file_location("twitch_audience.auth_import_probe", ROOT / "twitch_audience/auth.py")
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
        self.assertIsNone(module._default_auth)
        self.assertFalse(self.secret_dir.exists())

    def test_three_exact_paths_and_cached_independent_providers(self):
        providers = [self.auth.provider(f"slot_{i}") for i in (1,2,3)]
        self.assertEqual(len({id(provider) for provider in providers}), 3)
        for index, provider in enumerate(providers, 1):
            self.assertEqual(provider.store.path, self.secret_dir / f"twitch_slot_{index}.json")
            self.assertIs(self.auth.provider(f"slot_{index}"), provider)
        self.assertFalse(self.settings.token_path.exists())
        self.assertFalse(self.calls)

    def test_invalid_slot_ids_never_create_paths_or_providers(self):
        for slot_id in ("slot_0", "slot_4", "../slot_1", "slot_1.json", "SLOT_1", None, 1, []):
            with self.subTest(slot_id=slot_id):
                with self.assertRaises(AuthError):
                    slot_token_path(slot_id, self.secret_dir)
                with self.assertRaises(AuthError):
                    self.auth.provider(slot_id)
        self.assertFalse(self.secret_dir.exists())

    def test_missing_snapshot_and_load_do_not_create_private_directory(self):
        self.assertEqual(self.auth.load_slot_token("slot_1"), {})
        value = self.auth.snapshot("slot_1")
        self.assertEqual(value["status"], "idle")
        self.assertFalse(value["connected"])
        self.assertFalse(self.secret_dir.exists())
        self.assertFalse(self.auth._providers)
        self.assertFalse(self.calls)

    def test_three_tokens_are_separate_and_snapshots_are_metadata_only(self):
        self.connect_all()
        for index in (1,2,3):
            slot = f"slot_{index}"
            record = self.auth.load_slot_token(slot)
            self.assertEqual(record["user_id"], str(100+index))
            self.assertEqual(record["access_token"], f"fixture_access_{index}")
            value = self.auth.snapshot(slot)
            self.assertEqual(value["login"], f"bot_{index}")
            self.assertEqual(value["status"], "connected")
            self.assertEqual(set(value), {"slot_id", "status", "connected", "login", "user_id", "message"})
            self.assertNotIn("fixture_access", json.dumps(value))
            self.assertNotIn("refresh_token", json.dumps(value))
        self.assertFalse(self.settings.token_path.exists())

    def test_local_snapshots_never_validate_or_refresh(self):
        self.connect_all()
        before = list(self.calls)
        with patch.object(base_auth.httpx, "Client", side_effect=AssertionError("No HTTP client")):
            for index in (1,2,3):
                self.auth.snapshot(f"slot_{index}")
        self.assertEqual(self.calls, before)

    def test_refresh_rotates_only_the_selected_slot(self):
        self.connect_all()
        before = {slot:self.auth.load_slot_token(slot) for slot in ("slot_1","slot_2","slot_3")}
        identity = self.auth.refresh_slot_token("slot_2")
        self.assertEqual(identity, {"user_id":"102", "login":"bot_2"})
        self.assertNotEqual(self.auth.load_slot_token("slot_2")["access_token"], before["slot_2"]["access_token"])
        self.assertNotEqual(self.auth.load_slot_token("slot_2")["refresh_token"], before["slot_2"]["refresh_token"])
        self.assertEqual(self.auth.load_slot_token("slot_1"), before["slot_1"])
        self.assertEqual(self.auth.load_slot_token("slot_3"), before["slot_3"])

    def test_validation_uses_each_accounts_own_bearer_token(self):
        self.connect_all()
        for index in (1,2,3):
            self.assertEqual(self.auth.validate_slot_token(f"slot_{index}")["user_id"], str(100+index))
        self.assertTrue(set(f"fixture_access_{i}" for i in (1,2,3)) <= set(self.validates))

    def test_periodic_validation_runs_again_after_3500_seconds(self):
        self.connect("slot_1")
        provider = self.auth.provider("slot_1")
        before = len(self.validates)
        self.auth.validate_slot_token("slot_1")
        self.assertEqual(len(self.validates), before)
        with patch.object(base_auth.time, "monotonic", return_value=provider._validated_at + 3501):
            self.auth.validate_slot_token("slot_1")
        self.assertEqual(len(self.validates), before+1)

    def test_near_expiry_refreshes_without_changing_identity(self):
        self.connect("slot_1")
        provider = self.auth.provider("slot_1")
        record = provider.store.load()
        record["expires_at"] = 0
        provider.store.save(record)
        self.assertEqual(self.auth.validate_slot_token("slot_1")["user_id"], "101")
        self.assertEqual(self.rotation, 1)

    def test_identity_cannot_change_during_refresh(self):
        self.connect("slot_1")
        before = self.auth.load_slot_token("slot_1")
        self.override["user_id"] = "999"
        with self.assertRaises(AuthError):
            self.auth.refresh_slot_token("slot_1")
        self.assertEqual(self.auth.load_slot_token("slot_1"), before)

    def test_wrong_client_or_missing_scopes_cannot_create_token_file(self):
        for override in ({"client_id":"wrongClient"}, {"scopes":["user:read:chat"]}):
            with self.subTest(override=override):
                self.override = override
                with self.assertRaises(AuthError):
                    self.connect("slot_1")
                self.assertFalse(slot_token_path("slot_1", self.secret_dir).exists())

    def test_disconnect_removes_only_requested_slot_and_cached_identity(self):
        self.connect_all()
        first = self.auth.load_slot_token("slot_1")
        third = self.auth.load_slot_token("slot_3")
        self.auth.disconnect_slot("slot_2")
        self.assertEqual(self.auth.load_slot_token("slot_2"), {})
        self.assertEqual(self.auth.snapshot("slot_2")["status"], "idle")
        self.assertEqual(self.auth.load_slot_token("slot_1"), first)
        self.assertEqual(self.auth.load_slot_token("slot_3"), third)
        with self.assertRaises(AuthError):
            self.auth.validate_slot_token("slot_2")

    def test_corrupt_private_record_reports_safe_metadata_error(self):
        self.secret_dir.mkdir()
        slot_token_path("slot_1", self.secret_dir).write_text('{broken PRIVATE_VALUE', encoding="utf-8")
        value = self.auth.snapshot("slot_1")
        self.assertEqual(value["status"], "error")
        self.assertNotIn("PRIVATE_VALUE", json.dumps(value))
        self.assertFalse(self.calls)

    def test_invalid_local_identity_cannot_be_echoed_by_snapshot(self):
        TokenStore(slot_token_path("slot_1", self.secret_dir)).save({"access_token":"fixture_token", "user_id":"101", "login":"<script>PRIVATE</script>"})
        value = self.auth.snapshot("slot_1")
        self.assertEqual(value["status"], "error")
        self.assertNotIn("PRIVATE", json.dumps(value))

    def test_public_exchange_uses_verifier_and_not_client_secret(self):
        self.connect("slot_1")
        self.assertEqual(self.exchanges[0]["code_verifier"], "v"*64)
        self.assertEqual(self.exchanges[0]["client_id"], "fixtureClient")
        self.assertEqual(self.exchanges[0]["redirect_uri"], self.settings.redirect_uri)
        self.assertNotIn("client_secret", self.exchanges[0])

    def test_confidential_secret_is_optional_hidden_and_sent_only_in_body(self):
        self.auth.close()
        settings = replace(self.settings, client_secret="PRIVATE_CLIENT_SECRET")
        self.assertNotIn("PRIVATE_CLIENT_SECRET", repr(settings))
        self.auth = AudienceAuth(settings, secrets_dir=self.secret_dir, http_client=self.http)
        self.connect("slot_1")
        self.assertEqual(self.exchanges[0]["client_secret"], "PRIVATE_CLIENT_SECRET")
        self.assertNotIn("PRIVATE_CLIENT_SECRET", json.dumps(self.calls))
        self.assertNotIn("PRIVATE_CLIENT_SECRET", json.dumps(self.auth.snapshot("slot_1")))

    def test_raw_provider_failure_is_not_returned_or_saved(self):
        with httpx.Client(transport=httpx.MockTransport(lambda request:httpx.Response(400,text="PRIVATE_PROVIDER_RESPONSE"))) as client:
            auth = AudienceAuth(self.settings, secrets_dir=self.secret_dir, http_client=client)
            with self.assertRaises(AuthError) as raised:
                auth.provider("slot_1").exchange_code("fixture_code_1", "v"*64)
            self.assertNotIn("PRIVATE_PROVIDER", str(raised.exception))
            auth.close()
        self.assertFalse(slot_token_path("slot_1",self.secret_dir).exists())

    def test_invalid_module_slot_rejected_before_default_env_load(self):
        with patch.object(audience_auth, "_default_auth", None), \
             patch.object(AuthSettings, "from_env", side_effect=AssertionError("Must validate slot first")):
            for name in ("start_oauth_flow","load_slot_token","disconnect_slot","refresh_slot_token","validate_slot_token","snapshot"):
                with self.subTest(name=name), self.assertRaises(AuthError):
                    getattr(audience_auth,name)("../slot_1")

    def test_module_helpers_lazily_share_one_manager(self):
        fake = Mock()
        with patch.object(audience_auth, "_default_auth", fake), \
             patch.object(AuthSettings, "from_env", side_effect=AssertionError("No extra env load")):
            for name in ("start_oauth_flow","load_slot_token","disconnect_slot","refresh_slot_token","validate_slot_token","snapshot"):
                getattr(audience_auth,name)("slot_3")
                getattr(fake,name).assert_called_once_with("slot_3")

    def test_missing_snapshot_does_not_construct_provider_or_http_client(self):
        with patch.object(audience_auth, "TokenProvider", side_effect=AssertionError("No provider")), \
             patch.object(base_auth.httpx, "Client", side_effect=AssertionError("No HTTP client")):
            self.assertEqual(self.auth.snapshot("slot_3")["status"], "idle")
        self.assertFalse(self.secret_dir.exists())

    def test_close_keeps_injected_http_client_owned_by_caller(self):
        with patch.object(self.http,"close") as close:
            self.auth.provider("slot_1")
            self.auth.close()
            close.assert_not_called()


class AudienceOAuthCallbackTests(AuthCase):
    def setUp(self):
        super().setUp()
        FakeHTTPServer.created = []
        self.server_patch = patch.object(base_auth, "HTTPServer", FakeHTTPServer)
        self.thread_patch = patch.object(base_auth.threading, "Thread", FakeThread)
        self.server_patch.start()
        self.thread_patch.start()
    def tearDown(self):
        super().tearDown()
        self.thread_patch.stop()
        self.server_patch.stop()
    def begin(self, slot_id):
        url = self.auth.start_oauth_flow(slot_id)
        return url, parse_qs(urlsplit(url).query), FakeHTTPServer.created[-1]
    def callback(self, server, query, path="/callback"):
        handler = object.__new__(server.handler)
        handler.path = path + "?" + urlencode(query)
        handler.wfile = BytesIO()
        handler.send_response = Mock()
        handler.send_header = Mock()
        handler.end_headers = Mock()
        handler.send_error = Mock()
        handler.do_GET()
        return handler

    def test_pkce_url_has_s256_scopes_and_no_browser_or_network_call(self):
        url, query, server = self.begin("slot_1")
        self.assertEqual(urlsplit(url).netloc,"id.twitch.tv")
        self.assertEqual(query["response_type"],["code"])
        self.assertEqual(query["code_challenge_method"],["S256"])
        self.assertEqual(len(query["code_challenge"][0]),43)
        self.assertEqual(set(query["scope"][0].split()),set(base_auth.SCOPES))
        self.assertEqual(server.address,("127.0.0.1",8765))
        self.assertGreaterEqual(len(query["state"][0]),32)
        self.assertFalse(self.calls)
        self.assertFalse(self.secret_dir.exists())

    def test_success_callback_verifier_matches_challenge_and_saves_selected_slot(self):
        _,query,server = self.begin("slot_2")
        handler = self.callback(server,{"state":query["state"][0],"code":"fixture_code_2"})
        handler.send_response.assert_called_once_with(200)
        verifier = self.exchanges[0]["code_verifier"]
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        self.assertEqual(challenge,query["code_challenge"][0])
        self.assertEqual(self.auth.snapshot("slot_2")["login"],"bot_2")
        self.assertFalse(slot_token_path("slot_1",self.secret_dir).exists())
        self.assertFalse(slot_token_path("slot_3",self.secret_dir).exists())

    def test_wrong_state_never_exchanges_or_creates_token(self):
        _,query,server = self.begin("slot_1")
        handler = self.callback(server,{"state":"WRONG_STATE","code":"fixture_code_1"})
        handler.send_response.assert_called_once_with(400)
        self.assertFalse(self.calls)
        self.assertFalse(slot_token_path("slot_1",self.secret_dir).exists())
        self.assertEqual(self.auth.snapshot("slot_1")["status"],"pending")

    def test_duplicate_state_or_missing_code_does_not_exchange(self):
        _,query,server = self.begin("slot_1")
        handler = self.callback(server,{"state":[query["state"][0],query["state"][0]],"code":"fixture_code_1"})
        handler.send_response.assert_called_once_with(400)
        handler = self.callback(server,{"state":query["state"][0]})
        handler.send_response.assert_called_once_with(400)
        self.assertFalse(self.calls)

    def test_denied_consent_is_safe_error_without_token(self):
        _,query,server = self.begin("slot_1")
        handler = self.callback(server,{"state":query["state"][0],"error":"access_denied","error_description":"PRIVATE_QUERY_VALUE"})
        handler.send_response.assert_called_once_with(400)
        value = self.auth.snapshot("slot_1")
        self.assertEqual(value["status"],"error")
        self.assertNotIn("PRIVATE_QUERY",json.dumps(value))
        self.assertFalse(self.calls)

    def test_switching_slot_cancels_previous_state_and_does_not_cross_write(self):
        _,query1,server1 = self.begin("slot_1")
        _,query2,server2 = self.begin("slot_2")
        self.assertNotEqual(query1["state"],query2["state"])
        self.assertNotEqual(query1["code_challenge"],query2["code_challenge"])
        old = self.callback(server1,{"state":query1["state"][0],"code":"fixture_code_1"})
        old.send_response.assert_called_once_with(410)
        self.assertFalse(self.calls)
        new = self.callback(server2,{"state":query2["state"][0],"code":"fixture_code_2"})
        new.send_response.assert_called_once_with(200)
        self.assertFalse(slot_token_path("slot_1",self.secret_dir).exists())
        self.assertEqual(self.auth.snapshot("slot_2")["user_id"],"102")

    def test_repeat_connect_same_pending_slot_reuses_one_callback(self):
        url,_,_ = self.begin("slot_1")
        self.assertEqual(self.auth.start_oauth_flow("slot_1"),url)
        self.assertEqual(len(FakeHTTPServer.created),1)

    def test_disconnect_canceled_flow_cannot_commit_a_late_exchange(self):
        self.begin("slot_1")
        provider = self.auth._managers["slot_1"].provider
        self.auth.disconnect_slot("slot_1")
        with self.assertRaises(AuthError):
            provider.exchange_code("fixture_code_1","v"*64)
        self.assertFalse(slot_token_path("slot_1",self.secret_dir).exists())
        self.assertEqual(self.auth.snapshot("slot_1")["status"],"idle")

    def test_callback_local_timeout_is_180_seconds_and_closes_server(self):
        _,_,server = self.begin("slot_1")
        thread = self.auth._managers["slot_1"]._thread
        with patch.object(base_auth.time,"monotonic",side_effect=[10,191]):
            thread.target()
        self.assertTrue(server.closed)
        self.assertEqual(self.auth.snapshot("slot_1")["status"],"error")
        self.assertFalse(self.calls)

    def test_snapshot_does_not_claim_connected_after_token_file_removed(self):
        _,query,server = self.begin("slot_1")
        self.callback(server,{"state":query["state"][0],"code":"fixture_code_1"})
        slot_token_path("slot_1",self.secret_dir).unlink()
        self.assertEqual(self.auth.snapshot("slot_1")["status"],"idle")

    def test_cancelled_snapshot_does_not_leak_pending_url_or_state(self):
        _,query,_ = self.begin("slot_1")
        self.auth.disconnect_slot("slot_1")
        self.assertNotIn(query["state"][0],json.dumps(self.auth.snapshot("slot_1")))
        self.assertNotIn("url",self.auth.snapshot("slot_1"))

    def test_each_slot_oauth_callback_uses_its_own_state_and_store(self):
        states, challenges = set(), set()
        for index in (1,2,3):
            slot = f"slot_{index}"
            _,query,server = self.begin(slot)
            states.add(query["state"][0])
            challenges.add(query["code_challenge"][0])
            handler = self.callback(server,{"state":query["state"][0],"code":f"fixture_code_{index}"})
            handler.send_response.assert_called_once_with(200)
            self.assertEqual(self.auth.snapshot(slot)["user_id"],str(100+index))
        self.assertEqual(len(states),3)
        self.assertEqual(len(challenges),3)
        for index in (1,2,3):
            self.assertEqual(self.auth.load_slot_token(f"slot_{index}")["login"],f"bot_{index}")

    def test_callback_server_failure_has_categorical_error(self):
        class UnavailableServer(FakeHTTPServer):
            def __init__(self, address, handler):
                raise OSError("PRIVATE_PORT_DETAILS")
        # AuthManager defines a LoopbackServer subclass; patch with a real type.
        with patch.object(base_auth,"HTTPServer",UnavailableServer):
            with self.assertRaises(AuthError) as raised:
                self.auth.start_oauth_flow("slot_1")
        self.assertNotIn("PRIVATE_PORT_DETAILS",str(raised.exception))
