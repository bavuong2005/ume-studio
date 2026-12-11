"""Gate 5 AppTest and renderer regression: no external network or real worker.

Everything with side effects is replaced before the application executes.
Browser-only CSS geometry is tested separately by verify_audience_ui_browser.py.
"""
from __future__ import annotations
from contextlib import ExitStack
from dataclasses import replace
import importlib
import json
import os
import math
from pathlib import Path
import socket
import sys
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

import httpx
import streamlit as st
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "local_app")]
from twitch_audience.config import AudienceConfig
from twitch_audience.service import WorkerError


def room(**changes):
    value = {"message_id": "fixture-msg", "sender_id": "101", "sender_name": "Minh Chill",
             "color_hex": "#00E676", "content": "Một lượt trò chuyện giả lập.",
             "role": "bot", "reply_to_name": "", "timestamp": time.time()}
    value.update(changes)
    return value


class FakeAuth:
    def __init__(self, accounts):
        self.accounts = accounts
        self.started = []
        self.disconnected = []
        self.fail = False
    def snapshot(self, slot_id):
        return dict(self.accounts[slot_id])
    def start_oauth_flow(self, slot_id):
        if self.fail:
            raise RuntimeError("RAW_PRIVATE_TOKEN_DO_NOT_RENDER")
        self.started.append(slot_id)
        self.accounts[slot_id] = {"slot_id": slot_id, "status": "pending", "connected": False,
                                  "login": "", "user_id": "", "message": "Đang chờ OAuth"}
        return "https://id.twitch.tv/oauth2/authorize?client_id=fixture&state=publicfixture"
    def disconnect_slot(self, slot_id):
        if self.fail:
            raise RuntimeError("RAW_PRIVATE_TOKEN_DO_NOT_RENDER")
        self.disconnected.append(slot_id)
        self.accounts[slot_id] = {"slot_id": slot_id, "status": "idle", "connected": False,
                                  "login": "", "user_id": "", "message": "Chưa kết nối"}


class ChatHtmlTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ui = importlib.import_module("audience_ui")

    def render(self, feed, config=None):
        return self.ui.render_chat_html(feed, config)

    def test_empty_room_preserves_full_vietnamese_text(self):
        html = self.render([])
        self.assertIn("Phòng chat đang chờ bạn.", html)
        self.assertIn("Bấm Start để mô phỏng 3 nhân vật.", html)
        self.assertIn("Chế độ mặc định chạy offline, không gọi GPU hay gửi chat Twitch.", html)

    def test_escapes_content_and_preserves_vietnamese(self):
        value = self.render([room(content='<img src=x onerror="alert(1)"> Chào bạn & mọi người')])
        self.assertIn("&lt;img", value)
        self.assertIn("Chào bạn &amp; mọi người", value)
        self.assertNotIn("<img", value)

    def test_escapes_sender_and_reply_names(self):
        value = self.render([room(sender_name='<svg onload="evil()">', reply_to_name='<script>evil()</script>')])
        self.assertIn("&lt;svg", value)
        self.assertIn("&lt;script&gt;", value)
        self.assertNotIn("<svg", value)
        self.assertNotIn("<script>", value)

    def test_rejects_css_attribute_injection(self):
        value = self.render([room(color_hex='#fff" onmouseover="alert(1)')])
        self.assertNotIn("onmouseover", value)
        self.assertNotIn('style="color:#fff"', value)

    def test_streamer_badge_and_reply_context_render(self):
        value = self.render([room(role="streamer", reply_to_name="viewer_one")])
        self.assertIn("STREAMER", value)
        self.assertIn("viewer_one", value)
        self.assertIn("Trả lời", value)

    def test_message_order_is_chronological(self):
        value = self.render([room(content="first-fixture"), room(content="last-fixture")])
        self.assertLess(value.index("first-fixture"), value.index("last-fixture"))

    def test_empty_feed_has_useful_empty_state(self):
        value = self.render([])
        self.assertTrue(value.strip())
        self.assertNotIn("Traceback", value)
        self.assertNotIn("None", value)

    def test_malformed_feed_records_do_not_crash_or_create_html(self):
        for feed in ([None, "bad", 17, {}], [room(timestamp=math.nan)], [room(timestamp="<script>bad</script>")]):
            with self.subTest(feed=repr(feed)[:60]):
                value = self.render(feed)
                self.assertIsInstance(value, str)
                self.assertNotIn("<script>", value)

    def test_persona_display_color_comes_from_validated_configuration(self):
        config = AudienceConfig()
        config = replace(config, slots=[replace(config.slots[0], color_hex="#F472B6"), *config.slots[1:]])
        value = self.render([room(sender_name="Minh Chill")], config)
        self.assertIn("#F472B6", value)
        self.assertNotIn('style="color:javascript:', value)
        self.assertIn("Một lượt", value)


    def test_feed_only_renders_the_most_recent_fifteen_records(self):
        value = self.render([room(content=f"record-{i:02d}-fixture") for i in range(20)])
        self.assertNotIn("record-04-fixture", value)
        self.assertIn("record-05-fixture", value)
        self.assertIn("record-19-fixture", value)
        self.assertEqual(value.count('class="audience-chat-row"'), 15)

    def test_timestamp_renders_a_local_hour_and_minute(self):
        value = self.render([room(timestamp=1700000000)])
        self.assertRegex(value, r'<time[^>]*>\d{2}:\d{2}</time>')


    def test_live_bot_color_matches_slot_by_user_id_even_with_different_login(self):
        config = AudienceConfig()
        accounts = [{"slot_id": "slot_2", "user_id": "202", "login": "real_twitch_login"}]
        value = self.ui.render_chat_html([room(sender_id="202", sender_name="real_twitch_login", color_hex="#FFFFFF")], config, accounts)
        self.assertIn('style="color:#FF6B6B"', value)
        self.assertIn("real_twitch_login", value)
        self.assertNotIn('style="color:#FFFFFF"', value)


class LocalIdentityTests(unittest.TestCase):
    def setUp(self):
        self.ui = importlib.import_module("audience_ui")
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.path = self.root / "private/twitch_slot_1.json"
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.stack.enter_context(patch.object(self.ui.st, "session_state", {}))
        self.path_factory = self.stack.enter_context(patch.object(self.ui, "slot_token_path", return_value=self.path))
        self.remote = self.stack.enter_context(patch.object(httpx.Client, "request", side_effect=AssertionError("Local identity must not validate token remotely")))
        self.env = self.stack.enter_context(patch.dict(os.environ, {}, clear=True))

    def seed(self, record):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(record), encoding="utf-8")

    def test_missing_app_id_and_token_file_open_as_idle_without_writing(self):
        result = self.ui.local_auth_snapshot("slot_1")
        self.assertFalse(result["connected"])
        self.assertEqual(result["status"], "idle")
        self.assertFalse(self.path.parent.exists())
        self.remote.assert_not_called()

    def test_valid_local_token_exposes_only_identity_without_lock_files(self):
        self.seed({"access_token": "PRIVATE_ACCESS_FIXTURE", "refresh_token": "PRIVATE_REFRESH_FIXTURE", "login": "fixture_bot", "user_id": "123"})
        before = set(self.root.rglob("*"))
        result = self.ui.local_auth_snapshot("slot_1")
        self.assertEqual(result["login"], "fixture_bot")
        self.assertTrue(result["connected"])
        self.assertNotIn("PRIVATE_", json.dumps(result))
        self.assertNotIn("access_token", result)
        self.assertNotIn("refresh_token", result)
        self.assertEqual(before, set(self.root.rglob("*")))
        self.remote.assert_not_called()

    def test_corrupt_or_unsafe_identity_has_safe_metadata_only(self):
        for record in ([], None, {"access_token": "PRIVATE_ACCESS_FIXTURE", "login": "<img onerror=evil>", "user_id": "123"}, {"access_token": "PRIVATE_ACCESS_FIXTURE", "login": "fixture_bot", "user_id": "bad"}):
            with self.subTest(record=type(record).__name__):
                self.seed(record)
                result = self.ui.local_auth_snapshot("slot_1")
                self.assertFalse(result["connected"])
                self.assertEqual(result["status"], "error")
                self.assertNotIn("PRIVATE_", json.dumps(result))
                self.assertNotIn("<img", json.dumps(result))
        self.remote.assert_not_called()

    def test_oversized_token_file_does_not_render_or_parse_private_content(self):
        self.path.parent.mkdir(parents=True)
        self.path.write_text("PRIVATE_FIXTURE" * 6000, encoding="utf-8")
        result = self.ui.local_auth_snapshot("slot_1")
        self.assertEqual(result["status"], "error")
        self.assertFalse(result["connected"])
        self.assertNotIn("PRIVATE_", json.dumps(result))

    def test_unknown_slot_never_reads_a_path(self):
        result = self.ui.local_auth_snapshot("slot_9")
        self.assertFalse(result["connected"])
        self.path_factory.assert_not_called()


class StudioUiTests(unittest.TestCase):
    def setUp(self):
        self.ui = importlib.import_module("audience_ui")
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        st.cache_resource.clear()
        self.config = AudienceConfig(target_channel="fixture_channel")
        self.status = {"state": "stopped", "running": False, "mode": "dry_run",
                       "connection_mode": "offline", "target_channel": "fixture_channel",
                       "game_name": "Fixture Game", "stream_title": "Fixture title",
                       "messages_session": 0, "attempts_session": 0,
                       "elapsed_s": 0, "max_messages_per_session": 60,
                       "max_duration_minutes": 90, "rest_remaining_s": 0,
                       "next_turn_in_s": 0, "inflight": False, "accounts": [],
                       "ws_connected": False, "message": "Worker đã dừng.",
                       "last_error_code": None, "stop_reason": ""}
        self.feed = []
        self.accounts = {f"slot_{i}": {"slot_id": f"slot_{i}", "status": "idle",
                         "connected": False, "login": "", "user_id": "",
                         "message": "Chưa kết nối tài khoản cho slot."} for i in range(1, 4)}
        self.auth = FakeAuth(self.accounts)
        self.loader = self.stack.enter_context(patch.object(self.ui, "load_config", side_effect=lambda *a, **kw: self.config))
        self.saver = self.stack.enter_context(patch.object(self.ui, "save_config", side_effect=self.save))
        self.reader = self.stack.enter_context(patch.object(self.ui, "snapshot", side_effect=lambda *a, **kw: dict(self.status)))
        self.feed_reader = self.stack.enter_context(patch.object(self.ui, "read_feed", side_effect=lambda *a, **kw: list(self.feed)))
        self.account_reader = self.stack.enter_context(patch.object(self.ui, "local_auth_snapshot", side_effect=lambda slot: dict(self.accounts[slot])))
        self.auth_factory = self.stack.enter_context(patch.object(self.ui, "auth_manager", return_value=self.auth))
        self.start = self.stack.enter_context(patch.object(self.ui, "start_worker", return_value="Đã yêu cầu chạy worker giả lập."))
        self.pause = self.stack.enter_context(patch.object(self.ui, "pause_worker", return_value="Đã yêu cầu tạm dừng."))
        self.resume = self.stack.enter_context(patch.object(self.ui, "resume_worker", return_value="Đã yêu cầu tiếp tục."))
        self.stop = self.stack.enter_context(patch.object(self.ui, "stop_worker", return_value="Đã yêu cầu dừng."))
        self.cue = self.stack.enter_context(patch.object(self.ui, "submit_cue", return_value="Đã gửi Quick Cue."))
        self.http = self.stack.enter_context(patch.object(httpx.Client, "request", side_effect=AssertionError("UI must not call HTTP")))
        self.async_http = self.stack.enter_context(patch.object(httpx.AsyncClient, "request", side_effect=AssertionError("UI must not call async HTTP")))
        self.popen = self.stack.enter_context(patch("subprocess.Popen", side_effect=AssertionError("UI test must not start a real process")))
        self.dns = self.stack.enter_context(patch.object(socket, "getaddrinfo", side_effect=AssertionError("UI must not use external DNS")))
        self.sdk = self.stack.enter_context(patch("client.ModalLLMClient", side_effect=AssertionError("UI open must not construct model SDK")))
        self.callbacks = self.stack.enter_context(patch("twitch_bot.auth.HTTPServer", side_effect=AssertionError("UI test must not create real callback server")))

    def save(self, value, *a, **kw):
        value.validated()
        self.config = value

    def connected(self, slot="slot_1"):
        self.accounts[slot] = {"slot_id": slot, "status": "connected", "connected": True,
                               "login": "fixture_bot_" + slot[-1], "user_id": "10" + slot[-1],
                               "message": "Đã kết nối"}

    def open(self, audience=True):
        at = AppTest.from_file(str(ROOT / "local_app/app.py"), default_timeout=20).run()
        self.clean(at)
        if audience:
            at.radio(key="workspace").set_value("Virtual Audience").run()
            self.clean(at)
        return at

    def clean(self, at):
        self.assertFalse(list(at.exception), [e.message for e in at.exception])

    def text(self, at):
        values = []
        for name in ("markdown", "caption", "text", "error", "warning", "success", "info", "toast"):
            for element in at.get(name):
                values.append(str(getattr(element, "value", getattr(element, "body", ""))))
        return "\n".join(values)

    def assert_no_remote(self):
        for fake in (self.http, self.async_http, self.popen, self.dns, self.sdk, self.callbacks):
            fake.assert_not_called()

    def test_default_workspace_is_chatbot_and_no_model_constructed(self):
        at = self.open(False)
        self.assertEqual(at.radio(key="workspace").value, "Chatbot")
        self.assertEqual(len(at.chat_input), 1)
        self.start.assert_not_called()
        self.assert_no_remote()

    def test_studio_opens_offline_with_three_deck_tabs_and_three_slots(self):
        at = self.open()
        self.assertEqual(len(at.tabs), 3)
        self.assertIn("Tài khoản", at.tabs[0].label)
        for i in range(1, 4):
            self.assertFalse(at.button(key=f"audience_connect_slot_{i}").disabled)
        self.auth_factory.assert_not_called()
        self.start.assert_not_called()
        self.saver.assert_not_called()
        self.assert_no_remote()

    def test_design_has_shared_terminal_theme_and_no_json_dump(self):
        at = self.open()
        text = self.text(at)
        self.assertIn("Shared terminal surfaces", text)
        for color in ("#B8FF5C", "#121A17", "#34473C", "#F4F6EF", "#B7C5BC"):
            self.assertIn(color.lower(), text.lower())
        self.assertNotIn("#9146ff", text.lower())
        self.assertFalse(at.get("json"))
        self.assertFalse(at.code)
        self.assertFalse(any(getattr(x, "type", None) == "password" for x in at.text_input))

    def test_config_reruns_do_not_authenticate_start_worker_or_call_model(self):
        at = self.open()
        at.text_input(key="audience_channel").set_value("another_channel").run()
        at.slider(key="audience_burst").set_value((4, 7)).run()
        self.clean(at)
        self.saver.assert_not_called()
        self.start.assert_not_called()
        self.auth_factory.assert_not_called()
        self.assert_no_remote()

    def test_chatbot_history_survives_studio_navigation(self):
        at = self.open(False)
        at.session_state["messages"] = [{"role": "user", "content": "Keep my fixture conversation"}]
        at.radio(key="workspace").set_value("Virtual Audience").run()
        self.clean(at)
        at.radio(key="workspace").set_value("Chatbot").run()
        self.clean(at)
        self.assertEqual(at.session_state["messages"][0]["content"], "Keep my fixture conversation")
        self.assertEqual(len(at.chat_input), 1)
        self.assert_no_remote()

    def test_live_checkbox_defaults_false_even_when_persisted_configuration_was_live(self):
        self.config = replace(self.config, dry_run=False, live_confirmed=True)
        at = self.open()
        self.assertFalse(at.checkbox(key="audience_live_ack").value)
        self.saver.assert_not_called()
        self.start.assert_not_called()
        self.assert_no_remote()

    def test_start_offline_uses_explicit_dry_run_and_no_listen_or_live(self):
        at = self.open()
        at.button(key="audience_start").click().run()
        self.clean(at)
        self.start.assert_called_once()
        self.assertIs(self.start.call_args.kwargs.get("allow_live", False), False)
        self.assertIs(self.start.call_args.kwargs.get("listen", False), False)
        self.assertTrue(self.config.dry_run)
        self.assertFalse(self.config.live_confirmed)
        self.assert_no_remote()

    def test_listener_checkbox_without_start_has_no_remote_effect(self):
        at = self.open()
        at.checkbox(key="audience_listen").set_value(True).run()
        self.clean(at)
        self.start.assert_not_called()
        self.auth_factory.assert_not_called()
        self.assert_no_remote()

    def test_connected_readonly_start_never_enables_live(self):
        self.connected()
        at = self.open()
        at.checkbox(key="audience_listen").set_value(True).run()
        at.button(key="audience_start").click().run()
        self.clean(at)
        self.start.assert_called_once()
        self.assertTrue(self.start.call_args.kwargs["listen"])
        self.assertFalse(self.start.call_args.kwargs.get("allow_live", False))
        self.assertTrue(self.config.dry_run)
        self.assert_no_remote()

    def test_live_start_requires_a_connected_account(self):
        at = self.open()
        at.checkbox(key="audience_live_ack").set_value(True).run()
        at.button(key="audience_start").click().run()
        self.clean(at)
        self.start.assert_not_called()
        self.assert_no_remote()

    def test_live_start_sets_config_consent_and_fresh_worker_flag(self):
        self.connected()
        at = self.open()
        at.checkbox(key="audience_live_ack").set_value(True).run()
        self.start.assert_not_called()
        at.button(key="audience_start").click().run()
        self.clean(at)
        self.start.assert_called_once()
        self.assertTrue(self.start.call_args.kwargs.get("allow_live"))
        self.assertFalse(self.config.dry_run)
        self.assertTrue(self.config.live_confirmed)
        self.assertFalse(at.checkbox(key="audience_live_ack").value)
        self.assert_no_remote()

    def test_start_failure_is_safe_and_consumes_live_consent(self):
        self.connected()
        self.start.side_effect = RuntimeError("RAW_PRIVATE_TOKEN_DO_NOT_RENDER")
        at = self.open()
        at.checkbox(key="audience_live_ack").set_value(True).run()
        at.button(key="audience_start").click().run()
        self.clean(at)
        self.assertNotIn("RAW_PRIVATE_TOKEN", self.text(at))
        self.assertNotIn("Traceback", self.text(at))
        self.assertFalse(at.checkbox(key="audience_live_ack").value)
        self.assert_no_remote()

    def test_save_persona_and_channel_is_explicit_and_keeps_safe_mode(self):
        at = self.open()
        at.text_input(key="audience_channel").set_value("new_channel").run()
        at.text_input(key="audience_slot_2_name").set_value("Bot Hai").run()
        at.text_area(key="audience_slot_2_personality").set_value("Phản hồi gọn và lịch sự.").run()
        self.saver.assert_not_called()
        at.button(key="audience_save").click().run()
        self.clean(at)
        self.saver.assert_called_once()
        self.assertEqual(self.config.target_channel, "new_channel")
        self.assertEqual(self.config.slots[1].display_name, "Bot Hai")
        self.assertTrue(self.config.dry_run)
        self.assertFalse(self.config.live_confirmed)
        self.assert_no_remote()

    def test_invalid_channel_never_saves_or_starts(self):
        at = self.open()
        at.text_input(key="audience_channel").set_value("https://twitch.tv/not-a-login").run()
        at.button(key="audience_save").click().run()
        self.clean(at)
        self.saver.assert_not_called()
        self.start.assert_not_called()
        self.assert_no_remote()

    def test_running_session_disables_start_and_account_changes(self):
        self.status.update(running=True, state="running", messages_session=14, elapsed_s=100)
        at = self.open()
        self.assertTrue(at.button(key="audience_start").disabled)
        for i in range(1, 4):
            self.assertTrue(at.button(key=f"audience_connect_slot_{i}").disabled)
        self.start.assert_not_called()
        self.assertEqual(len(at.get("progress")), 2)
        self.assert_no_remote()

    def test_pause_and_resume_are_explicit_local_controls(self):
        self.status.update(running=True, state="running")
        at = self.open()
        at.button(key="audience_pause").click().run()
        self.clean(at)
        self.pause.assert_called_once()
        self.status.update(state="paused")
        at.run()
        at.button(key="audience_pause").click().run()
        self.clean(at)
        self.resume.assert_called_once()
        self.assert_no_remote()

    def test_stop_is_cooperative_and_does_not_kill_a_process(self):
        self.status.update(running=True, state="running")
        at = self.open()
        at.button(key="audience_stop").click().run()
        self.clean(at)
        self.stop.assert_called_once()
        self.assert_no_remote()

    def test_quick_cue_reaches_current_worker_only_on_submit(self):
        self.status.update(running=True, state="running")
        at = self.open()
        at.text_input(key="audience_cue").set_value("Vừa thắng một màn khó.")
        self.cue.assert_not_called()
        at.button(key="audience_send_cue").click().run()
        self.clean(at)
        self.cue.assert_called_once()
        self.assertEqual(self.cue.call_args.args[0], "Vừa thắng một màn khó.")
        self.assert_no_remote()

    def test_empty_cue_never_reaches_worker(self):
        self.status.update(running=True, state="running")
        at = self.open()
        at.button(key="audience_send_cue").click().run()
        self.clean(at)
        self.cue.assert_not_called()
        self.assert_no_remote()

    def test_account_oauth_action_is_independent_and_user_initiated(self):
        at = self.open()
        self.auth_factory.assert_not_called()
        at.button(key="audience_connect_slot_2").click().run()
        self.clean(at)
        self.assertEqual(self.auth.started, ["slot_2"])
        self.assertEqual(self.auth.disconnected, [])
        self.assert_no_remote()

    def test_disconnect_only_the_selected_slot(self):
        self.connected("slot_1")
        self.connected("slot_3")
        at = self.open()
        at.button(key="audience_disconnect_slot_3").click().run()
        self.clean(at)
        self.assertEqual(self.auth.disconnected, ["slot_3"])
        self.assertTrue(self.accounts["slot_1"]["connected"])
        self.assert_no_remote()

    def test_auth_error_does_not_render_exception_token_or_stacktrace(self):
        self.auth.fail = True
        at = self.open()
        at.button(key="audience_connect_slot_1").click().run()
        self.clean(at)
        self.assertNotIn("RAW_PRIVATE_TOKEN", self.text(at))
        self.assertNotIn("Traceback", self.text(at))
        self.assert_no_remote()

    def test_public_chat_feed_is_escaped_inside_real_studio_render(self):
        self.feed = [room(content='<script>STEAL_TOKEN()</script>', sender_name='<img onerror="oops">', reply_to_name='<svg onload="oops">')]
        at = self.open()
        text = self.text(at)
        self.assertIn("&lt;script&gt;STEAL_TOKEN", text)
        self.assertNotIn("<script>STEAL_TOKEN", text)
        self.assertNotIn("<img onerror", text)
        self.assert_no_remote()

    def test_refresh_rerun_reads_only_local_files(self):
        self.status.update(running=True, state="resting", mode="live", rest_remaining_s=250)
        at = self.open()
        before = self.reader.call_count
        at.run()
        self.clean(at)
        self.assertGreater(self.reader.call_count, before)
        self.feed_reader.assert_called()
        self.start.assert_not_called()
        self.assert_no_remote()


    def test_leaving_studio_discards_unused_live_consent(self):
        at = self.open()
        at.checkbox(key="audience_live_ack").set_value(True).run()
        at.radio(key="workspace").set_value("Chatbot").run()
        at.radio(key="workspace").set_value("Virtual Audience").run()
        self.clean(at)
        self.assertFalse(at.checkbox(key="audience_live_ack").value)
        self.start.assert_not_called()
        self.assert_no_remote()

    def test_bad_configuration_shows_safe_draft_and_disables_start(self):
        self.loader.side_effect = ValueError("PRIVATE_CONFIGURATION_CONTENT")
        at = self.open()
        self.assertTrue(at.button(key="audience_start").disabled)
        self.assertNotIn("PRIVATE_CONFIGURATION_CONTENT", self.text(at))
        self.assertFalse(at.checkbox(key="audience_live_ack").value)
        self.saver.assert_not_called()
        self.assert_no_remote()

    def test_all_personas_disabled_never_starts(self):
        at = self.open()
        for i in range(1, 4):
            at.checkbox(key=f"audience_slot_{i}_enabled").set_value(False).run()
        at.button(key="audience_start").click().run()
        self.clean(at)
        self.start.assert_not_called()
        self.assert_no_remote()

    def test_untrusted_authorization_url_is_never_offered_as_a_link(self):
        self.auth.start_oauth_flow = Mock(return_value="https://evil.example/steal?token=fixture")
        at = self.open()
        at.button(key="audience_connect_slot_2").click().run()
        self.clean(at)
        self.assertNotIn("evil.example", self.text(at))
        self.assertFalse(any("evil.example" in str(getattr(element, "url", "")) for element in at.get("link_button")))
        self.assert_no_remote()


    def test_valid_fractional_weight_opens_and_roundtrips_without_coercion(self):
        self.config = replace(self.config, slots=[replace(self.config.slots[0], weight=0.01), *self.config.slots[1:]])
        at = self.open()
        self.assertEqual(at.number_input(key="audience_slot_1_weight").value, 0.01)
        at.button(key="audience_save").click().run()
        self.clean(at)
        self.assertEqual(self.config.slots[0].weight, 0.01)
        self.assert_no_remote()


    def test_connected_game_title_autofill_uses_local_status_without_saving(self):
        self.status.update(running=True, state="running", connection_mode="twitch",
                           game_name="Verified live game", stream_title="Verified live title")
        self.config = replace(self.config, game_name="Old draft game", stream_title="Old draft title")
        at = self.open()
        self.assertEqual(at.text_input(key="audience_game").value, "Verified live game")
        self.assertEqual(at.text_input(key="audience_title").value, "Verified live title")
        self.assertTrue(at.text_input(key="audience_game").disabled)
        self.assertTrue(at.text_input(key="audience_title").disabled)
        self.assertEqual(self.config.game_name, "Old draft game")
        self.saver.assert_not_called()
        self.assert_no_remote()

    def test_offline_status_never_overwrites_user_game_title_draft(self):
        self.status.update(game_name="Worker offline game", stream_title="Worker offline title")
        at = self.open()
        at.text_input(key="audience_game").set_value("My local game draft").run()
        at.text_input(key="audience_title").set_value("My local title draft").run()
        at.run()
        self.clean(at)
        self.assertEqual(at.text_input(key="audience_game").value, "My local game draft")
        self.assertEqual(at.text_input(key="audience_title").value, "My local title draft")
        self.saver.assert_not_called()
        self.assert_no_remote()


if __name__ == "__main__":
    unittest.main(verbosity=2)
