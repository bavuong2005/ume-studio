"""Verification Gate 1: local configuration only; no real credentials or network."""
from __future__ import annotations

from dataclasses import asdict, fields, replace
import json
import math
from pathlib import Path
import socket
import sys
import tempfile
import unittest
from unittest.mock import call, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from twitch_audience import config as config_module
from twitch_audience.config import AudienceConfig, BotSlotConfig, load_config, save_config


class OfflineConfigTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.path = self.root / "audience.json"
        self.network = patch.object(socket, "socket", side_effect=AssertionError("Network forbidden in Gate 1"))
        self.network.start()

    def tearDown(self):
        self.network.stop()
        self.tmp.cleanup()

    def invalid(self, **changes):
        with self.assertRaises(ValueError):
            replace(AudienceConfig(), **changes).validated()

    def write_payload(self, payload):
        self.path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


class DefaultsTests(OfflineConfigTestCase):
    def test_safe_dry_run_defaults_and_cost_caps(self):
        value = AudienceConfig().validated()
        self.assertIs(value.dry_run, True)
        self.assertIs(value.live_confirmed, False)
        expected = {"target_channel": "", "game_name": "", "stream_title": "",
                    "burst_min_msgs": 3, "burst_max_msgs": 6,
                    "min_interval_s": 20, "max_interval_s": 45,
                    "rest_min_minutes": 4, "rest_max_minutes": 8,
                    "max_messages_per_session": 60, "max_duration_minutes": 90,
                    "max_reply_chars": 350, "llm_max_tokens": 90}
        for key, expected_value in expected.items():
            with self.subTest(key=key):
                self.assertEqual(getattr(value, key), expected_value)

    def test_exactly_three_default_slots_with_required_colors(self):
        value = AudienceConfig().validated()
        self.assertEqual([s.slot_id for s in value.slots], ["slot_1", "slot_2", "slot_3"])
        self.assertEqual([s.color_hex for s in value.slots], ["#00E676", "#FF6B6B", "#38BDF8"])
        self.assertEqual(len({s.personality for s in value.slots}), 3)
        for slot in value.slots:
            self.assertIsInstance(slot, BotSlotConfig)
            self.assertTrue(slot.display_name.strip())
            self.assertTrue(slot.personality.strip())
            self.assertIs(slot.enabled, True)
            self.assertGreater(slot.weight, 0)

    def test_mutable_defaults_do_not_leak_between_configs(self):
        first, second = AudienceConfig(), AudienceConfig()
        self.assertIsNot(first.slots, second.slots)
        self.assertIsNot(first.blocked_terms, second.blocked_terms)
        first.slots.pop()
        first.blocked_terms.append("unique-test-entry")
        self.assertEqual(len(second.slots), 3)
        self.assertNotIn("unique-test-entry", second.blocked_terms)

    def test_missing_file_returns_fresh_draft_without_creating_directories(self):
        path = self.root / "never-created" / "config.json"
        first = load_config(path)
        second = load_config(path)
        self.assertIs(first.dry_run, True)
        self.assertFalse(first.live_confirmed)
        self.assertEqual(first.target_channel, "")
        self.assertIsNot(first.slots, second.slots)
        self.assertFalse(path.parent.exists())

    def test_example_is_complete_valid_unicode_and_non_secret(self):
        sample_path = ROOT / "config/twitch_audience.example.json"
        raw = sample_path.read_text(encoding="utf-8")
        payload = json.loads(raw)
        self.assertEqual(set(payload), {f.name for f in fields(AudienceConfig)})
        expected_slot_keys = {f.name for f in fields(BotSlotConfig)}
        for slot in payload["slots"]:
            self.assertEqual(set(slot), expected_slot_keys)
        value = load_config(sample_path).validated()
        self.assertTrue(value.dry_run)
        self.assertFalse(value.live_confirmed)
        self.assertEqual([s.color_hex for s in value.slots], ["#00E676", "#FF6B6B", "#38BDF8"])
        self.assertTrue(any(ord(c) > 127 for c in raw))
        for secret_key in ("access_token", "refresh_token", "client_secret", "password"):
            self.assertNotIn(secret_key, payload)
            for slot in payload["slots"]:
                self.assertNotIn(secret_key, slot)


class ValidationTests(OfflineConfigTestCase):
    def test_boolean_fields_reject_numbers_strings_and_null(self):
        for field in ("dry_run", "live_confirmed"):
            for value in (0, 1, "false", None):
                with self.subTest(field=field, value=value):
                    self.invalid(**{field: value})

    def test_empty_target_is_allowed_for_offline_draft_but_not_live(self):
        AudienceConfig().validated()
        self.invalid(target_channel="", dry_run=False, live_confirmed=True)
        AudienceConfig(target_channel="valid_channel", dry_run=False, live_confirmed=True).validated()

    def test_channel_identifier_is_login_not_url_or_command(self):
        for value in ("https://twitch.tv/channel", "@channel", "#channel", "has spaces",
                      "../channel", "foo;command", "UPPERCASE", "x" * 26, None, 123):
            with self.subTest(value=value):
                self.invalid(target_channel=value)
        AudienceConfig(target_channel="a_b1").validated()
        AudienceConfig(target_channel="x" * 25).validated()

    def test_game_and_title_types_and_length_bounds(self):
        AudienceConfig(game_name="g" * 200, stream_title="t" * 500).validated()
        for field, value in (("game_name", "g" * 201), ("stream_title", "t" * 501),
                             ("game_name", None), ("stream_title", [])):
            with self.subTest(field=field):
                self.invalid(**{field: value})

    def test_pacing_minimums_and_pair_order(self):
        AudienceConfig(min_interval_s=15, max_interval_s=15,
                       rest_min_minutes=2, rest_max_minutes=2).validated()
        for changes in ({"min_interval_s": 14.99}, {"rest_min_minutes": 1.99},
                        {"min_interval_s": 46}, {"rest_min_minutes": 9},
                        {"burst_min_msgs": 7}, {"burst_min_msgs": 0},
                        {"burst_max_msgs": 21}, {"max_interval_s": 3601},
                        {"rest_max_minutes": 121}):
            with self.subTest(changes=changes):
                self.invalid(**changes)

    def test_fractional_durations_are_valid(self):
        AudienceConfig(min_interval_s=15.25, max_interval_s=45.5,
                       rest_min_minutes=2.5, rest_max_minutes=8.25,
                       max_duration_minutes=90.5).validated()

    def test_session_message_cap_boundaries_even_with_short_session(self):
        AudienceConfig(max_messages_per_session=1).validated()
        AudienceConfig(max_messages_per_session=200).validated()
        for value in (0, -1, 201):
            with self.subTest(value=value):
                self.invalid(max_messages_per_session=value)

    def test_reply_cap_uses_stricter_350_character_spec(self):
        AudienceConfig(max_reply_chars=1).validated()
        AudienceConfig(max_reply_chars=350).validated()
        for value in (0, -1, 351, 450, 451):
            with self.subTest(value=value):
                self.invalid(max_reply_chars=value)

    def test_token_and_session_duration_bounds(self):
        AudienceConfig(llm_max_tokens=1, max_duration_minutes=1).validated()
        AudienceConfig(llm_max_tokens=90, max_duration_minutes=1440).validated()
        for changes in ({"llm_max_tokens": 0}, {"llm_max_tokens": 91},
                        {"max_duration_minutes": 0}, {"max_duration_minutes": 1441}):
            with self.subTest(changes=changes):
                self.invalid(**changes)

    def test_integer_fields_do_not_accept_bool_or_integral_float(self):
        for field in ("burst_min_msgs", "burst_max_msgs", "max_messages_per_session",
                      "max_reply_chars", "llm_max_tokens"):
            for value in (True, False, 3.0, "3", None):
                with self.subTest(field=field, value=value):
                    self.invalid(**{field: value})

    def test_nonfinite_and_non_numeric_durations_are_rejected(self):
        for field in ("min_interval_s", "max_interval_s", "rest_min_minutes",
                      "rest_max_minutes", "max_duration_minutes"):
            for value in (math.nan, math.inf, -math.inf, True, "20", None):
                with self.subTest(field=field, value=value):
                    self.invalid(**{field: value})

    def test_blocklist_is_bounded_literal_string_list(self):
        AudienceConfig(blocked_terms=[]).validated()
        AudienceConfig(blocked_terms=["literal.*", "Từ tiếng Việt", "x" * 100]).validated()
        for value in ("not-a-list", None, ("tuple",), [""], ["   "], [None],
                      [12], ["x" * 101], ["x"] * 201):
            with self.subTest(value=value):
                self.invalid(blocked_terms=value)

    def test_three_unique_known_slot_ids_are_required(self):
        defaults = AudienceConfig().slots
        for slots in ([], defaults[:2], defaults + [defaults[0]],
                      [defaults[0], defaults[0], defaults[2]],
                      [replace(defaults[0], slot_id="slot_4"), *defaults[1:]],
                      [replace(defaults[0], slot_id="../slot_1"), *defaults[1:]],
                      [asdict(s) for s in defaults], tuple(defaults), None):
            with self.subTest(slots=slots):
                self.invalid(slots=slots)

    def test_slot_strings_colors_and_personality_are_validated(self):
        base = AudienceConfig()
        for changes in ({"display_name": ""}, {"display_name": " "},
                        {"display_name": "x" * 61}, {"display_name": None},
                        {"personality": ""}, {"personality": "x" * 2001},
                        {"personality": []}, {"color_hex": "red"},
                        {"color_hex": "#12345"}, {"color_hex": "#GGGGGG"},
                        {"color_hex": "#123456;display:none"}):
            with self.subTest(changes=changes):
                slot = replace(base.slots[0], **changes)
                self.invalid(slots=[slot, *base.slots[1:]])
        slot = replace(base.slots[0], display_name="a" * 60, personality="p" * 2000,
                       color_hex="#abcdef")
        replace(base, slots=[slot, *base.slots[1:]]).validated()

    def test_slot_flags_and_weights_are_strict_positive_finite(self):
        base = AudienceConfig()
        for changes in ({"enabled": 1}, {"enabled": "true"}, {"weight": 0},
                        {"weight": -1}, {"weight": 101}, {"weight": math.inf},
                        {"weight": math.nan}, {"weight": True}, {"weight": "1"}):
            with self.subTest(changes=changes):
                self.invalid(slots=[replace(base.slots[0], **changes), *base.slots[1:]])
        replace(base, slots=[replace(base.slots[0], weight=.01), *base.slots[1:]]).validated()

    def test_all_disabled_slots_are_valid_as_a_configuration_draft(self):
        base = AudienceConfig()
        replace(base, slots=[replace(s, enabled=False) for s in base.slots]).validated()


class SerializationTests(OfflineConfigTestCase):
    def test_save_load_roundtrip_preserves_unicode_and_nested_slot_types(self):
        value = replace(AudienceConfig(), target_channel="kenh_thu", game_name="Trò chơi",
                        stream_title="Một buổi tối vui vẻ", blocked_terms=["literal.*", "từ cấm"])
        save_config(value, self.path)
        loaded = load_config(self.path)
        self.assertEqual(loaded, value)
        self.assertTrue(all(isinstance(s, BotSlotConfig) for s in loaded.slots))
        raw = self.path.read_text(encoding="utf-8")
        self.assertIn("Trò chơi", raw)
        payload = json.loads(raw)
        self.assertEqual(set(payload), {f.name for f in fields(AudienceConfig)})
        for slot in payload["slots"]:
            self.assertEqual(set(slot), {f.name for f in fields(BotSlotConfig)})

    def test_partial_valid_json_uses_safe_defaults(self):
        self.write_payload({"target_channel": "my_channel"})
        value = load_config(self.path)
        self.assertEqual(value.target_channel, "my_channel")
        self.assertTrue(value.dry_run)
        self.assertFalse(value.live_confirmed)
        self.assertEqual(len(value.slots), 3)

    def test_malformed_or_non_object_json_is_rejected(self):
        for raw in ("{broken", "[]", "null", '"string"', "42", ""):
            with self.subTest(raw=raw):
                self.path.write_text(raw, encoding="utf-8")
                with self.assertRaises(ValueError):
                    load_config(self.path)

    def test_unknown_fields_and_credentials_are_rejected_without_echoing_values(self):
        payloads = [{"unexpected": 1}, {"access_token": "PRIVATE_ACCESS_VALUE"},
                    {"password": "PRIVATE_PASSWORD_VALUE"}]
        data = asdict(AudienceConfig())
        data["slots"][0]["refresh_token"] = "PRIVATE_REFRESH_VALUE"
        payloads.append(data)
        for payload in payloads:
            with self.subTest(keys=list(payload)):
                self.write_payload(payload)
                with self.assertRaises(ValueError) as raised:
                    load_config(self.path)
                self.assertNotIn("PRIVATE_", str(raised.exception))

    def test_root_and_nested_duplicate_json_keys_are_rejected(self):
        nested = json.dumps(asdict(AudienceConfig()))
        nested = nested.replace('"slot_id": "slot_1"', '"slot_id": "slot_1", "slot_id": "slot_2"', 1)
        for raw in ('{"dry_run": true, "dry_run": false}', nested):
            with self.subTest(raw=raw[:60]):
                self.path.write_text(raw, encoding="utf-8")
                with self.assertRaises(ValueError):
                    load_config(self.path)

    def test_invalid_nested_slot_and_invalid_config_cannot_be_loaded(self):
        payloads = [{"slots": []}, {"slots": [None, None, None]},
                    {"min_interval_s": 1}, {"max_messages_per_session": 201},
                    {"dry_run": "false"}, {"max_reply_chars": 450}]
        for payload in payloads:
            with self.subTest(payload=payload):
                self.write_payload(payload)
                with self.assertRaises(ValueError):
                    load_config(self.path)

    def test_nonfinite_json_numbers_are_rejected(self):
        for raw in ('{"min_interval_s": NaN}', '{"max_interval_s": Infinity}',
                    '{"max_duration_minutes": -Infinity}'):
            with self.subTest(raw=raw):
                self.path.write_text(raw, encoding="utf-8")
                with self.assertRaises(ValueError):
                    load_config(self.path)

    def test_explicit_fallback_returns_fresh_dry_defaults_without_overwriting(self):
        raw = '{"dry_run": false, "access_token": "PRIVATE_VALUE"}'
        self.path.write_text(raw, encoding="utf-8")
        first = load_config(self.path, fallback=True)
        second = load_config(self.path, fallback=True)
        self.assertTrue(first.dry_run)
        self.assertFalse(first.live_confirmed)
        self.assertEqual(first.target_channel, "")
        self.assertIsNot(first.slots, second.slots)
        self.assertEqual(self.path.read_text(encoding="utf-8"), raw)

    def test_invalid_save_is_rejected_before_any_directory_or_replace(self):
        target = self.root / "not-created" / "config.json"
        invalid = replace(AudienceConfig(), min_interval_s=1)
        with patch.object(config_module.os, "replace") as replace_file:
            with self.assertRaises(ValueError):
                save_config(invalid, target)
            replace_file.assert_not_called()
        self.assertFalse(target.parent.exists())


class AtomicWriteTests(OfflineConfigTestCase):
    def test_save_creates_parent_and_leaves_only_final_file(self):
        target = self.root / "cấu hình" / "config.json"
        save_config(AudienceConfig(), target)
        self.assertEqual(load_config(target), AudienceConfig())
        self.assertEqual(list(target.parent.iterdir()), [target])

    def test_windows_permission_contention_retries_then_succeeds(self):
        real_replace = config_module.os.replace
        attempts = []
        def temporarily_locked(source, destination):
            attempts.append(Path(source))
            if len(attempts) < 3:
                raise PermissionError("simulated Windows file contention")
            return real_replace(source, destination)
        with patch.object(config_module.os, "replace", side_effect=temporarily_locked), \
             patch.object(config_module.time, "sleep") as sleep:
            save_config(AudienceConfig(), self.path)
        self.assertEqual(len(attempts), 3)
        self.assertEqual(sleep.call_args_list, [call(.02), call(.02)])
        self.assertTrue(load_config(self.path).dry_run)
        self.assertEqual(list(self.root.iterdir()), [self.path])

    def test_five_failed_replace_attempts_preserve_original_and_clean_temp(self):
        original = '{"original": "keep unchanged"}'
        self.path.write_text(original, encoding="utf-8")
        with patch.object(config_module.os, "replace", side_effect=PermissionError("busy")) as rename, \
             patch.object(config_module.time, "sleep") as sleep:
            with self.assertRaises(PermissionError):
                save_config(AudienceConfig(), self.path)
        self.assertEqual(rename.call_count, 5)
        self.assertEqual(sleep.call_count, 4)
        self.assertEqual(self.path.read_text(encoding="utf-8"), original)
        self.assertEqual(list(self.root.iterdir()), [self.path])

    def test_other_io_failure_does_not_retry_or_destroy_original(self):
        original = '{"original": true}'
        self.path.write_text(original, encoding="utf-8")
        with patch.object(config_module.os, "replace", side_effect=OSError("disk unavailable")) as rename, \
             patch.object(config_module.time, "sleep") as sleep:
            with self.assertRaises(OSError):
                save_config(AudienceConfig(), self.path)
        rename.assert_called_once()
        sleep.assert_not_called()
        self.assertEqual(self.path.read_text(encoding="utf-8"), original)
        self.assertEqual(list(self.root.iterdir()), [self.path])

    def test_successive_writes_use_distinct_sibling_temp_paths(self):
        sources = []
        real_replace = config_module.os.replace
        def record(source, destination):
            sources.append(Path(source))
            self.assertEqual(Path(source).parent, self.path.parent)
            self.assertNotEqual(Path(source), self.path)
            return real_replace(source, destination)
        with patch.object(config_module.os, "replace", side_effect=record):
            save_config(AudienceConfig(), self.path)
            save_config(replace(AudienceConfig(), target_channel="updated_channel"), self.path)
        self.assertEqual(len(sources), 2)
        self.assertNotEqual(sources[0], sources[1])
        self.assertEqual(load_config(self.path).target_channel, "updated_channel")


if __name__ == "__main__":
    unittest.main(verbosity=2)
