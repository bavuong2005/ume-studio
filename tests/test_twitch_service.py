"""Offline service lifecycle tests; Twitch, LLM and child processes are mocked."""
from __future__ import annotations

from contextlib import contextmanager, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import sys
import tempfile
import threading
import time
from types import ModuleType
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from twitch_bot.config import BotConfig
from twitch_bot import service
from twitch_bot import __main__ as cli


class Stream:
    def __init__(self, before_yield=None):
        self.before_yield = before_yield
        self.closed = False

    def __iter__(self):
        if self.before_yield:
            self.before_yield()
        yield "A mocked answer."

    def close(self):
        self.closed = True


def chat_event():
    return {"broadcaster_user_id": "channel-id", "chatter_user_id": "viewer-id",
            "chatter_user_login": "viewer", "message_id": "message-id",
            "message": {"text": "!ai Help me"}}


class ServiceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.state = self.root / "state"
        self.lock = self.root / "locks" / "worker.lock"
        self.status = self.state / "status.json"
        self.stop = self.state / "stop.request"
        self.patches = [patch.object(service, "STATE", self.state),
                        patch.object(service, "LOCK", self.lock),
                        patch.object(service, "STATUS", self.status),
                        patch.object(service, "STOP", self.stop)]
        for p in self.patches:
            p.start()
        self.config = BotConfig(channel="example_channel")

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self.tmp.cleanup()

    def save_status(self, value):
        self.state.mkdir(parents=True, exist_ok=True)
        self.status.write_text(json.dumps(value), encoding="utf-8")

    @contextmanager
    def fake_remote(self, *, message=False, dry=True, stream=None, fail_identity=False, shared_checks=None, receiver_hook=None):
        """All network-bearing types are substituted before lazy imports occur."""
        api = Mock()
        api.identity.return_value = {"user_id": "bot-id", "login": "helperbot"}
        api.resolve_channel.return_value = "channel-id"
        api.shared_chat_active.return_value = False
        if shared_checks is not None:
            api.shared_chat_active.side_effect = shared_checks
        api.send_chat.return_value = {"data": [{"is_sent": True}]}
        if fail_identity:
            api.identity.side_effect = RuntimeError("RAW_PRIVATE_TOKEN_DO_NOT_LOG")
        received = []
        auth_module = ModuleType("twitch_bot.auth")
        auth_module.AuthError = type("AuthError", (Exception,), {})
        auth_module.AuthSettings = Mock()
        auth_module.AuthSettings.from_env.return_value = object()
        auth_module.TokenProvider = Mock()
        api_module = ModuleType("twitch_bot.api")
        api_module.TwitchAPI = Mock(return_value=api)
        from asyncio import sleep
        stop_file = self.stop
        class Receiver:
            def __init__(self, client, channel, on_message, stop, status):
                self.callback = on_message
                self.stop = stop
                self.status = status
            async def run(self):
                received.append({"stop_marker_at_start": stop_file.exists()})
                self.status("connected")
                if message:
                    self.callback(chat_event())
                    if receiver_hook:
                        await receiver_hook()
                    # Wait for completion rather than assuming a fixed scheduler delay.
                    # The async loop must remain free while the consumer works.
                    pending = self.callback.__self__.queue
                    deadline = time.monotonic() + 3
                    while pending.unfinished_tasks and not self.stop.is_set() and time.monotonic() < deadline:
                        await sleep(.01)
                    if pending.unfinished_tasks and not self.stop.is_set():
                        raise AssertionError("Mock consumer did not finish within its test budget")
        api_module.EventSubReceiver = Receiver
        llm_module = ModuleType("local_app.client")
        llm = Mock()
        llm.stream_chat_completion.return_value = stream or Stream()
        llm_module.ModalLLMClient = Mock(return_value=llm)
        config = BotConfig(channel="example_channel", dry_run=dry, live_confirmed=not dry)
        with patch.dict(sys.modules, {"twitch_bot.auth": auth_module,
                                     "twitch_bot.api": api_module,
                                     "local_app.client": llm_module}), \
             patch.object(service, "load_config", return_value=config):
            yield api, llm_module.ModalLLMClient, llm, received

    def test_singleton_lock_reports_running_only_while_held(self):
        self.assertFalse(service.is_running())
        lock = service._lock()
        lock.acquire(timeout=0)
        try:
            self.assertTrue(service.is_running())
        finally:
            lock.release()
        self.assertFalse(service.is_running())

    def test_duplicate_start_does_not_spawn_another_process(self):
        lock = service._lock()
        lock.acquire(timeout=0)
        try:
            with patch.object(service, "load_config", return_value=self.config), \
                 patch.object(service.subprocess, "Popen") as popen:
                result = service.start_worker()
                self.assertIn("đã chạy", result)
                popen.assert_not_called()
        finally:
            lock.release()

    def test_locked_cli_run_does_not_touch_auth_or_network(self):
        lock = service._lock()
        lock.acquire(timeout=0)
        try:
            with self.fake_remote() as (api, model_factory, _, _):
                self.assertEqual(service.run_worker(), 0)
                api.identity.assert_not_called()
                model_factory.assert_not_called()
        finally:
            lock.release()

    def test_stop_requests_are_cooperative_not_process_kills(self):
        lock = service._lock()
        lock.acquire(timeout=0)
        try:
            with patch.object(service.subprocess, "Popen") as popen:
                result = service.stop_worker()
                self.assertTrue(self.stop.exists())
                self.assertIn("yêu cầu dừng", result)
                popen.assert_not_called()
        finally:
            lock.release()

    def test_stopped_worker_does_not_need_stop_marker(self):
        self.assertIn("đã dừng", service.stop_worker())
        self.assertFalse(self.stop.exists())

    def test_stale_connected_status_is_not_reported_running(self):
        self.save_status({"phase": "connected", "message": "old connected"})
        value = service.snapshot()
        self.assertFalse(value["running"])
        self.assertEqual(value["phase"], "stopped")

    def test_corrupt_status_json_falls_back_safely(self):
        self.state.mkdir(parents=True)
        self.status.write_text("{invalid", encoding="utf-8")
        value = service.snapshot()
        self.assertFalse(value["running"])
        self.assertEqual(value["phase"], "stopped")

    def test_non_object_status_json_falls_back_safely(self):
        for value in ([], None, "old state", 42):
            with self.subTest(value=value):
                self.save_status(value)
                result = service.snapshot()
                self.assertFalse(result["running"])
                self.assertEqual(result["phase"], "stopped")

    def test_dry_run_receives_but_never_constructs_model_or_sends(self):
        with self.fake_remote(message=True, dry=True) as (api, model_factory, _, _):
            self.assertEqual(service.run_worker(), 0)
            model_factory.assert_not_called()
            api.send_chat.assert_not_called()
        result = service.snapshot()
        self.assertFalse(result["running"])
        self.assertEqual(result["stats"]["preview"], 1)
        self.assertEqual(result["stats"]["generated"], 0)

    def test_live_idle_worker_never_constructs_model(self):
        with self.fake_remote(message=False, dry=False) as (api, model_factory, _, _):
            self.assertEqual(service.run_worker(), 0)
            model_factory.assert_not_called()
            api.send_chat.assert_not_called()
        self.assertFalse(service.is_running())

    def test_accepted_live_message_constructs_model_lazily_once(self):
        stream = Stream()
        with self.fake_remote(message=True, dry=False, stream=stream) as (api, model_factory, llm, _):
            self.assertEqual(service.run_worker(), 0)
            model_factory.assert_called_once_with(timeout=110, max_retries=0, retry_unavailable=False)
            llm.stream_chat_completion.assert_called_once()
            self.assertTrue(stream.closed)
            api.send_chat.assert_called_once_with("channel-id", "A mocked answer.", "message-id")
        self.assertEqual(service.snapshot()["stats"]["sent"], 1)

    def test_shared_chat_live_start_refuses_before_model(self):
        with self.fake_remote(message=True, dry=False, shared_checks=[True]) as (api, model_factory, _, received):
            self.assertEqual(service.run_worker(), 0)
            model_factory.assert_not_called()
            api.send_chat.assert_not_called()
            self.assertFalse(received)
        self.assertEqual(service.snapshot()["phase"], "error")

    def test_shared_chat_activated_before_generation_does_not_wake_gpu(self):
        with self.fake_remote(message=True, dry=False, shared_checks=[False, True]) as (api, model_factory, _, _):
            self.assertEqual(service.run_worker(), 0)
            model_factory.assert_not_called()
            api.send_chat.assert_not_called()
        self.assertFalse(service.is_running())

    def test_shared_chat_activated_during_generation_suppresses_send(self):
        with self.fake_remote(message=True, dry=False, shared_checks=[False, False, True]) as (api, model_factory, _, _):
            self.assertEqual(service.run_worker(), 0)
            model_factory.assert_called_once_with(timeout=110, max_retries=0, retry_unavailable=False)
            api.send_chat.assert_not_called()
        self.assertFalse(service.is_running())

    def test_receiver_loop_stays_responsive_while_generation_waits(self):
        started = threading.Event()
        release = threading.Event()
        ticks = []
        def wait_for_release():
            started.set()
            release.wait(timeout=1.5)
        async def simulate_keepalives():
            from asyncio import sleep
            deadline = time.monotonic() + 1
            while not started.is_set() and time.monotonic() < deadline:
                await sleep(.01)
            if started.is_set():
                for number in range(5):
                    ticks.append(number)
                    await sleep(.01)
            release.set()
        stream = Stream(before_yield=wait_for_release)
        try:
            with self.fake_remote(message=True, dry=False, stream=stream,
                                  receiver_hook=simulate_keepalives) as (api, _, _, _):
                self.assertEqual(service.run_worker(), 0)
                self.assertEqual(ticks, [0, 1, 2, 3, 4])
                api.send_chat.assert_called_once()
        finally:
            release.set()

    def test_stop_marker_just_before_send_prevents_public_post(self):
        count = [0]
        def check_shared_chat(channel_id):
            count[0] += 1
            if count[0] == 3:
                # Model has completed, and final pre-send Twitch check returns.
                self.stop.touch()
            return False
        with self.fake_remote(message=True, dry=False) as (api, model_factory, _, _):
            api.shared_chat_active.side_effect = check_shared_chat
            self.assertEqual(service.run_worker(), 0)
            model_factory.assert_called_once_with(timeout=110, max_retries=0, retry_unavailable=False)
            api.send_chat.assert_not_called()

    def test_live_without_explicit_confirmation_cannot_start(self):
        with self.fake_remote(dry=False) as (api, model_factory, _, _), \
             patch.object(service, "load_config", return_value=BotConfig(channel="example_channel", dry_run=False, live_confirmed=False)):
            self.assertEqual(service.run_worker(), 0)
            api.identity.assert_not_called()
            model_factory.assert_not_called()
            api.send_chat.assert_not_called()
        self.assertEqual(service.snapshot().get("phase", service.snapshot().get("state")), "error")

    def test_stop_during_inflight_generation_suppresses_public_send(self):
        def request_stop_then_finish():
            self.stop.touch()
            time.sleep(.35)
        stream = Stream(before_yield=request_stop_then_finish)
        with self.fake_remote(message=True, dry=False, stream=stream) as (api, model_factory, _, _):
            self.assertEqual(service.run_worker(), 0)
            model_factory.assert_called_once_with(timeout=110, max_retries=0, retry_unavailable=False)
            self.assertTrue(stream.closed)
            api.send_chat.assert_not_called()
        self.assertFalse(service.is_running())

    def test_direct_run_clears_a_previous_stop_marker(self):
        self.state.mkdir(parents=True)
        self.stop.touch()
        with self.fake_remote() as (_, _, _, received):
            self.assertEqual(service.run_worker(), 0)
        self.assertEqual(received, [{"stop_marker_at_start": False}])

    def test_error_status_never_contains_raw_exception_or_token(self):
        with self.fake_remote(fail_identity=True) as (_, model_factory, _, _):
            self.assertEqual(service.run_worker(), 0)
            model_factory.assert_not_called()
        state = service.snapshot()
        self.assertEqual(state["phase"], "error")
        self.assertNotIn("RAW_PRIVATE_TOKEN_DO_NOT_LOG", json.dumps(state))
        self.assertFalse(state["running"])

    def test_lock_released_even_when_final_status_cannot_be_written(self):
        lock = Mock()
        with patch.object(service, "_lock", return_value=lock), \
             patch.object(service, "load_config", side_effect=ValueError("bad config")), \
             patch.object(service, "atomic_json", side_effect=OSError("disk unavailable")):
            try:
                service.run_worker()
            except OSError:
                pass
        lock.release.assert_called_once_with()

    def test_canonical_status_schema_and_latency_events(self):
        with self.fake_remote(message=True, dry=False) as (_, _, llm, _):
            self.assertEqual(service.run_worker(), 0)
            request = llm.stream_chat_completion.call_args
            self.assertEqual(request.kwargs["max_tokens"], 150)
            self.assertEqual(request.kwargs["temperature"], .7)
            self.assertEqual(request.kwargs["repeat_penalty"], 1.2)
        status = service.snapshot()
        expected = {"state", "mode", "pid", "started_at", "updated_at", "channel_login",
                    "ws_connected", "queue_depth", "accepted_last_hour", "generations_session", "last_error_code"}
        self.assertTrue(expected <= status.keys())
        self.assertEqual(status["state"], "stopped")
        self.assertEqual(status["mode"], "live")
        self.assertEqual(status["queue_depth"], 0)
        self.assertEqual(status["generations_session"], 1)
        self.assertFalse(status["ws_connected"])
        records = [json.loads(line) for line in (self.state / "events.jsonl").read_text(encoding="utf-8").splitlines()]
        generated = [r for r in records if r["event_type"] == "generated"]
        self.assertEqual(len(generated), 1)
        self.assertGreaterEqual(generated[0]["latency_ms"], 0)
        self.assertNotIn("A mocked answer", json.dumps(records))
        self.assertNotIn("Help me", json.dumps(records))

    def test_event_file_is_bounded_and_contains_only_metadata(self):
        from twitch_bot.engine import BotEngine as RealEngine
        def create_engine_with_events(*args, **kwargs):
            engine = RealEngine(*args, **kwargs)
            for index in range(600):
                kwargs["event_sink"]({"kind": "queued", "reason_code": f"r_{index}",
                                      "latency_ms": index, "chat": "PRIVATE_CHAT", "token": "PRIVATE_TOKEN"})
            return engine
        with self.fake_remote() as (_, _, _, _), \
             patch("twitch_bot.engine.BotEngine", side_effect=create_engine_with_events):
            self.assertEqual(service.run_worker(), 0)
        records = [json.loads(line) for line in (self.state / "events.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertEqual(len(records), 500)
        self.assertEqual(records[0]["reason_code"], "r_100")
        self.assertEqual(records[-1]["reason_code"], "r_599")
        for record in records:
            self.assertEqual(set(record), {"ts", "event_type", "reason_code", "latency_ms"})
        self.assertNotIn("PRIVATE", json.dumps(records))

    def test_status_cli_is_local_only(self):
        with patch.object(sys, "argv", ["twitch_bot", "status"]), \
             patch.object(cli, "snapshot", return_value={"phase": "stopped", "running": False}), \
             patch.object(service.subprocess, "Popen") as popen, \
             redirect_stdout(StringIO()) as output:
            self.assertEqual(cli.main(), 0)
        self.assertEqual(json.loads(output.getvalue())["phase"], "stopped")
        popen.assert_not_called()


if __name__ == "__main__":
    unittest.main(verbosity=2)
