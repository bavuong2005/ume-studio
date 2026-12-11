"""Canonical config schema and Windows-safe atomic writes; all paths are temporary."""
from __future__ import annotations

from dataclasses import asdict, replace
import json
import math
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import call, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from twitch_bot.config import BotConfig, atomic_json, atomic_write, load_config, save_config

CANONICAL_KEYS = {
    "channel_login", "bot_prefix", "persona_prompt", "channel_context", "dry_run",
    "global_cooldown_s", "viewer_cooldown_s", "queue_max", "queue_ttl_s",
    "max_req_per_hour", "max_gen_per_session", "llm_max_tokens", "history_turns",
    "allow_mention", "live_confirmed", "max_reply_chars", "llm_timeout_s", "blocked_terms",
}
LEGACY_KEYS = {"channel", "command", "persona", "global_cooldown", "user_cooldown",
               "queue_limit", "queue_ttl", "max_hourly", "max_session", "max_tokens"}


class ConfigTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "config/twitch_bot.json"
        self.config = BotConfig(channel="test_channel")

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, value):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")

    def test_missing_file_returns_nonwriting_draft_defaults(self):
        config = load_config(self.path)
        self.assertEqual(config, BotConfig())
        self.assertFalse(self.path.parent.exists())
        with self.assertRaises(ValueError):
            config.validated()

    def test_safe_defaults_match_review(self):
        value = self.config.validated()
        self.assertTrue(value.dry_run)
        self.assertFalse(value.live_confirmed)
        self.assertTrue(value.allow_mention)
        self.assertEqual(value.command,"!ai")
        self.assertEqual(value.max_tokens,150)
        self.assertEqual(value.llm_timeout_s,110)
        self.assertEqual(value.max_reply_chars,450)
        self.assertEqual(value.global_cooldown,15)
        self.assertEqual(value.user_cooldown,60)
        self.assertEqual(value.queue_limit,3)
        self.assertEqual(value.queue_ttl,90)
        self.assertEqual(value.max_hourly,120)
        self.assertEqual(value.max_session,60)
        self.assertEqual(value.history_turns,2)
        self.assertGreater(len(value.blocked_terms),0)

    def test_canonical_saved_schema_and_roundtrip(self):
        value = replace(self.config, persona="Trợ lý thân thiện", channel_context="Lịch stream: chủ nhật",
                        blocked_terms=["cụm từ thử nghiệm"], max_tokens=160, llm_timeout_s=115)
        save_config(value,self.path)
        raw = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(set(raw),CANONICAL_KEYS)
        self.assertFalse(LEGACY_KEYS.intersection(raw))
        self.assertEqual(raw["channel_login"],"test_channel")
        self.assertEqual(raw["bot_prefix"],"!ai")
        self.assertEqual(raw["llm_max_tokens"],160)
        self.assertEqual(raw["llm_timeout_s"],115)
        self.assertEqual(load_config(self.path).validated(),value)
        self.assertIn("Trợ lý",self.path.read_text(encoding="utf-8"))
        for secret in ["access_token","refresh_token","client_secret","CHATBOT_API_KEY"]:
            self.assertNotIn(secret,raw)

    def test_legacy_disk_schema_migrates_when_saved(self):
        legacy = asdict(replace(self.config,command="!ask",persona="Legacy assistant",max_tokens=160))
        self.write(legacy)
        migrated = load_config(self.path).validated()
        self.assertEqual(migrated.channel,"test_channel")
        self.assertEqual(migrated.command,"!ask")
        self.assertEqual(migrated.max_tokens,160)
        save_config(migrated,self.path)
        raw = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(set(raw),CANONICAL_KEYS)
        self.assertNotIn("channel",raw)
        self.assertEqual(raw["persona_prompt"],"Legacy assistant")

    def test_mixed_unique_aliases_load(self):
        self.write({"channel_login":"test_channel","command":"!ask","llm_max_tokens":160})
        value = load_config(self.path).validated()
        self.assertEqual(value.command,"!ask")
        self.assertEqual(value.max_tokens,160)

    def test_duplicate_canonical_legacy_aliases_rejected_in_both_orders(self):
        pairs = [("channel","channel_login","test_channel"),("command","bot_prefix","!ai"),
                 ("persona","persona_prompt","Test assistant"),("max_tokens","llm_max_tokens",150),
                 ("global_cooldown","global_cooldown_s",15),("user_cooldown","viewer_cooldown_s",60),
                 ("queue_limit","queue_max",3),("queue_ttl","queue_ttl_s",90),
                 ("max_hourly","max_req_per_hour",120),("max_session","max_gen_per_session",60)]
        for old,new,value in pairs:
            for keys in [(old,new),(new,old)]:
                with self.subTest(keys=keys):
                    self.write({keys[0]:value,keys[1]:value})
                    with self.assertRaises(ValueError):
                        load_config(self.path)

    def test_malformed_unknown_or_secret_fields_rejected_safely(self):
        for raw in [[],None,"wrong",{"unknown":"fixture-sensitive"},{"access_token":"fixture-sensitive"}]:
            with self.subTest(raw_type=type(raw).__name__):
                self.write(raw)
                with self.assertRaises(ValueError) as raised:
                    load_config(self.path)
                self.assertNotIn("fixture-sensitive",str(raised.exception))
        self.path.write_text("{broken fixture-sensitive",encoding="utf-8")
        with self.assertRaises(ValueError) as raised:
            load_config(self.path)
        self.assertNotIn("fixture-sensitive",str(raised.exception))

    def test_missing_channel_and_invalid_identifiers_rejected(self):
        for channel in ["",None,True,12,"UpperCase","has space","@channel","#channel",
                        "https://twitch.tv/channel","../tokens","a"*26,"é"]:
            with self.subTest(channel=channel),self.assertRaises(ValueError):
                replace(self.config,channel=channel).validated()
        for channel in ["a","a"*25,"channel_123"]:
            self.assertEqual(replace(self.config,channel=channel).validated().channel,channel)

    def test_command_boundaries_and_invalid_command_types(self):
        for command in ["!a","!"+"a"*20,"!Ask_123"]:
            self.assertEqual(replace(self.config,command=command).validated().command,command)
        for command in ["ai","!","!1ask","!"+"a"*21,"!ask now","/ban",None,True,2]:
            with self.subTest(command=command),self.assertRaises(ValueError):
                replace(self.config,command=command).validated()

    def test_boolean_fields_accept_only_true_boolean(self):
        for name in ["dry_run","allow_mention","live_confirmed"]:
            for value in [0,1,"true","false",None,[],{}]:
                with self.subTest(name=name,value=value),self.assertRaises(ValueError):
                    replace(self.config,**{name:value}).validated()
            for value in [True,False]:
                self.assertEqual(getattr(replace(self.config,**{name:value}).validated(),name),value)

    def test_all_numeric_boundaries_inclusive(self):
        limits={"global_cooldown":(0,3600),"user_cooldown":(0,3600),"queue_limit":(1,10),
                "queue_ttl":(5,300),"max_hourly":(1,120),"max_session":(1,60),
                "max_tokens":(32,300),"history_turns":(0,2),"max_reply_chars":(40,450),
                "llm_timeout_s":(90,120)}
        for name,(low,high) in limits.items():
            for value in [low,high]:
                with self.subTest(name=name,boundary=value):
                    self.assertEqual(getattr(replace(self.config,**{name:value}).validated(),name),value)
            for value in [low-1,high+1,True,False,None,"12",float("nan"),float("inf"),-float("inf")]:
                with self.subTest(name=name,invalid=value),self.assertRaises(ValueError):
                    replace(self.config,**{name:value}).validated()

    def test_integer_limits_reject_fraction_or_integral_float(self):
        for name in ["queue_limit","max_hourly","max_session","max_tokens","history_turns","max_reply_chars"]:
            for value in [1.5,float(getattr(self.config,name))]:
                with self.subTest(name=name,value=value),self.assertRaises(ValueError):
                    replace(self.config,**{name:value}).validated()

    def test_duration_fields_allow_fractional_values(self):
        for name,value in [("global_cooldown",.5),("user_cooldown",1.25),("queue_ttl",5.5),("llm_timeout_s",110.5)]:
            self.assertEqual(getattr(replace(self.config,**{name:value}).validated(),name),value)

    def test_reply_over_450_rejected_and_no_file_written(self):
        with self.assertRaises(ValueError):
            save_config(replace(self.config,max_reply_chars=451),self.path)
        self.assertFalse(self.path.exists())

    def test_persona_and_channel_context_type_and_length_limits(self):
        for value in [""," ","x"*2001,None,True,[]]:
            with self.subTest(persona_type=type(value).__name__),self.assertRaises(ValueError):
                replace(self.config,persona=value).validated()
        replace(self.config,persona="x"*2000).validated()
        for value in ["x"*4001,None,False,[]]:
            with self.subTest(context_type=type(value).__name__),self.assertRaises(ValueError):
                replace(self.config,channel_context=value).validated()
        replace(self.config,channel_context="").validated()
        replace(self.config,channel_context="x"*4000).validated()

    def test_blocked_terms_limits_and_independent_default_lists(self):
        replace(self.config,blocked_terms=[]).validated()
        replace(self.config,blocked_terms=["x"*100]*200).validated()
        for value in ["not a list",None,False,{},[""],[" "],[None],[3],[True],["x"*101],["x"]*201]:
            with self.subTest(value_type=type(value).__name__),self.assertRaises(ValueError):
                replace(self.config,blocked_terms=value).validated()
        one,two = BotConfig(),BotConfig()
        original=list(two.blocked_terms)
        one.blocked_terms.append("fixture-extra")
        self.assertEqual(two.blocked_terms,original)

    def test_example_file_is_canonical_valid_and_dry_run(self):
        path=ROOT/"config/twitch_bot.example.json"
        data=json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(set(data),CANONICAL_KEYS)
        value=load_config(path).validated()
        self.assertTrue(value.dry_run)
        self.assertFalse(value.live_confirmed)
        self.assertEqual(value.max_tokens,150)
        self.assertEqual(value.llm_timeout_s,110)


class AtomicWriteTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)/"nested/status.json"

    def tearDown(self):
        self.tmp.cleanup()

    def test_parent_directory_utf8_and_no_temp_left(self):
        atomic_write(self.path,"Trạng thái: đã dừng")
        self.assertEqual(self.path.read_text(encoding="utf-8"),"Trạng thái: đã dừng")
        self.assertEqual(list(self.path.parent.iterdir()),[self.path])

    def test_atomic_json_preserves_unicode_and_valid_json(self):
        atomic_json(self.path,{"state":"stopped","message":"Đã dừng"})
        raw=self.path.read_text(encoding="utf-8")
        self.assertIn("Đã dừng",raw)
        self.assertEqual(json.loads(raw),{"state":"stopped","message":"Đã dừng"})

    def test_replace_permission_error_retries_then_succeeds(self):
        atomic_write(self.path,"original")
        original=os.replace
        attempts=[]
        def replace_file(source,target):
            attempts.append((Path(source),Path(target)))
            self.assertEqual(self.path.read_text(encoding="utf-8"),"original")
            if len(attempts)<3:
                raise PermissionError("fixture-read-lock")
            return original(source,target)
        with patch("twitch_bot.config.os.replace",side_effect=replace_file),patch("twitch_bot.config.time.sleep") as sleep:
            atomic_write(self.path,"replacement")
        self.assertEqual(len(attempts),3)
        self.assertEqual(sleep.call_args_list,[call(.02),call(.02)])
        self.assertEqual(self.path.read_text(encoding="utf-8"),"replacement")
        self.assertEqual(list(self.path.parent.glob("*.tmp")),[])

    def test_exhausted_five_retries_preserves_original_and_cleans_temp(self):
        atomic_write(self.path,"original")
        with patch("twitch_bot.config.os.replace",side_effect=PermissionError("fixture-read-lock")) as replace_file,patch("twitch_bot.config.time.sleep") as sleep:
            with self.assertRaises(PermissionError):
                atomic_write(self.path,"replacement")
        self.assertEqual(replace_file.call_count,5)
        self.assertEqual(sleep.call_args_list,[call(.02)]*4)
        self.assertEqual(self.path.read_text(encoding="utf-8"),"original")
        self.assertEqual(list(self.path.parent.glob("*.tmp")),[])

    def test_non_permission_failure_is_not_retried_and_temp_removed(self):
        atomic_write(self.path,"original")
        with patch("twitch_bot.config.os.replace",side_effect=OSError("fixture-storage-failure")) as replace_file,patch("twitch_bot.config.time.sleep") as sleep:
            with self.assertRaises(OSError):
                atomic_write(self.path,"replacement")
        self.assertEqual(replace_file.call_count,1)
        sleep.assert_not_called()
        self.assertEqual(self.path.read_text(encoding="utf-8"),"original")
        self.assertEqual(list(self.path.parent.glob("*.tmp")),[])

    def test_separate_writes_use_unique_sibling_temp_paths(self):
        original=os.replace
        sources=[]
        def replace_file(source,target):
            source=Path(source)
            self.assertEqual(source.parent,self.path.parent)
            self.assertEqual(Path(target),self.path)
            self.assertRegex(source.name,r"^status\.json\.[0-9a-f]{32}\.tmp$")
            sources.append(source)
            return original(source,target)
        with patch("twitch_bot.config.os.replace",side_effect=replace_file):
            atomic_write(self.path,"one")
            atomic_write(self.path,"two")
        self.assertEqual(len(set(sources)),2)
        self.assertEqual(self.path.read_text(encoding="utf-8"),"two")
        self.assertFalse(any(path.exists() for path in sources))


if __name__=="__main__":
    unittest.main()
