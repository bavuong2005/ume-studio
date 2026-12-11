"""Gate 4 worker/CLI checks: fake remote clients, temporary local state only."""
from __future__ import annotations
import asyncio
from contextlib import contextmanager, redirect_stdout, redirect_stderr
from dataclasses import asdict, replace
from io import StringIO
import importlib
import importlib.util
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from filelock import FileLock
import httpx
from twitch_audience import service
from twitch_audience.api import MultiSlotHelix
from twitch_audience.config import AudienceConfig, save_config
from twitch_audience.orchestrator import Orchestrator, RoomMessage

class Stream:
    def __init__(self,text="Một câu trả lời mô phỏng an toàn, chỉ dùng trong kiểm thử offline.",before=None):
        self.text,self.before,self.closed=text,before,False
    def __iter__(self):
        if self.before:self.before()
        yield self.text
    def close(self):self.closed=True

class FakeProvider:
    def __init__(self,slot,user_id):
        self.slot,self.user_id=slot,user_id
        self.token="PRIVATE_TOKEN_"+slot
        self.settings=Mock(client_id="mockclient")
        self.get_token=Mock(return_value=self.token)
    def identity(self):return {"user_id":self.user_id,"login":"bot_"+self.slot}

class Harness:
    """Mock transport/model boundary around the actual pure orchestrator."""
    def __init__(self,*,connected=("slot_1","slot_2","slot_3"),stream=None,shared=None,
                 receiver_hook=None,events=(),clock=None,wall_clock=None,engine_factory=None):
        self.connected=set(connected)
        self.providers={slot:FakeProvider(slot,str(11+i)) for i,slot in enumerate(("slot_1","slot_2","slot_3"))}
        self.auth=Mock()
        self.auth.snapshot.side_effect=lambda slot:{"connected":slot in self.connected,"status":"connected" if slot in self.connected else "idle",**self.providers[slot].identity()}
        self.auth.provider.side_effect=lambda slot:self.providers[slot]
        self.auth_factory=Mock(return_value=self.auth)
        self.clients,self.sent,self.shared_checks={},[],[]
        self.shared,self.receiver_hook,self.events=shared,receiver_hook,list(events)
        self.receiver_calls,self.receiver_ticks,self.engines,self.engine_configs=[],0,[],[]
        self.engine_override=engine_factory
        self.clock,self.wall_clock=clock or time.monotonic,wall_clock or time.time
        self.stream=stream or Stream()
        self.llm=Mock(spec=["stream_chat_completion","check_server_health","client"]);self.llm.client=Mock()
        self.llm.stream_chat_completion.return_value=self.stream
        self.llm.check_server_health.side_effect=AssertionError("No health polling")
        self.llm_factory=Mock(return_value=self.llm)
        self.helix_factory=Mock(side_effect=self.make_helix)
        self.transport_factory=Mock(side_effect=lambda clients:MultiSlotHelix(clients))
        self.receiver_factory=Mock(side_effect=self.make_receiver)
        self.engine_factory=Mock(side_effect=self.make_engine)
    def make_helix(self,provider):
        client=Mock();client.provider=provider;client.identity.side_effect=provider.identity
        client.get_user_by_login.return_value={"id":"91","login":"test_channel","display_name":"Test Channel"}
        client.get_channel_info.return_value={"broadcaster_id":"91","game_name":"Mock Game","title":"Mock Stream"}
        def shared(channel_id):
            self.shared_checks.append(provider.slot)
            if callable(self.shared):return self.shared(channel_id)
            if isinstance(self.shared,list):return self.shared.pop(0)
            return bool(self.shared)
        client.shared_chat_active.side_effect=shared
        def send(token,channel,sender,text,parent=None):
            if token!=provider.token or sender!=provider.user_id:raise AssertionError("Wrong account/token")
            self.sent.append({"slot":provider.slot,"sender_id":sender,"channel":channel,"text":text,"parent":parent})
            return {"is_sent":True,"message_id":"sent-"+str(len(self.sent)),"drop_reason":None}
        client.send_chat_message.side_effect=send
        self.clients[provider.slot]=client
        return client
    def make_engine(self,config,**kwargs):
        self.engine_configs.append(config)
        engine=(self.engine_override or Orchestrator)(config,**kwargs)
        self.engines.append(engine)
        return engine
    def make_receiver(self,listener,channel,on_message,stop,status):
        self.receiver_calls.append((listener,channel,on_message,stop,status));h=self
        class Receiver:
            async def run(self):
                for event in h.events:on_message(event)
                status("connected")
                if h.receiver_hook:await h.receiver_hook(stop,status)
                deadline=time.monotonic()+4
                while not stop.is_set() and time.monotonic()<deadline:
                    h.receiver_ticks+=1
                    await asyncio.sleep(.005)
                if not stop.is_set():raise AssertionError("Mock receiver exceeded bounded lifetime")
        return Receiver()
    def dependencies(self):
        return service.WorkerDependencies(auth_factory=self.auth_factory,helix_factory=self.helix_factory,
            transport_factory=self.transport_factory,receiver_factory=self.receiver_factory,
            engine_factory=self.engine_factory,llm_factory=self.llm_factory,clock=self.clock,wall_clock=self.wall_clock)

def chat_event(user_id="44",login="viewer",message_id="input-1",text="Xin chào mọi người",**extra):
    event={"broadcaster_user_id":"91","chatter_user_id":user_id,"chatter_user_login":login,
           "chatter_user_name":login,"message_id":message_id,"color":"#38BDF8","message":{"text":text}}
    event.update(extra);return event

class ServiceTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.paths=service.WorkerPaths(self.root)
        self.guards=[patch.object(socket,"getaddrinfo",side_effect=AssertionError("No DNS in Gate 4")),
            patch.object(httpx.Client,"request",side_effect=AssertionError("No HTTP in Gate 4")),
            patch.object(httpx.AsyncClient,"request",side_effect=AssertionError("No async HTTP in Gate 4")),
            patch.object(subprocess,"Popen",side_effect=AssertionError("No process launch in Gate 4"))]
        for guard in self.guards:guard.start()
    def tearDown(self):
        for guard in reversed(self.guards):guard.stop()
        self.tmp.cleanup()
    def config(self,*,live=False,**changes):
        value=replace(AudienceConfig(target_channel="test_channel",dry_run=not live,live_confirmed=live,max_messages_per_session=1),**changes)
        save_config(value,self.paths.config_file);return value
    @contextmanager
    def held(self):
        self.paths.runtime.mkdir(parents=True,exist_ok=True)
        with FileLock(str(self.paths.worker_lock),timeout=0):yield
    def write_status(self,value):
        self.paths.runtime.mkdir(parents=True,exist_ok=True)
        self.paths.status_file.write_text(json.dumps(value),encoding="utf-8")
    def read_status(self):return json.loads(self.paths.status_file.read_text(encoding="utf-8"))
    def run_offline(self,**kwargs):
        forbidden=Mock(side_effect=AssertionError("Offline must not build remote clients"))
        deps=service.WorkerDependencies(auth_factory=forbidden,helix_factory=forbidden,transport_factory=forbidden,
            receiver_factory=forbidden,llm_factory=forbidden)
        return service.run_worker(self.paths,deps=deps,**kwargs),forbidden
    def wait_for(self,predicate,message="Condition not reached",timeout=3):
        end=time.monotonic()+timeout
        while time.monotonic()<end:
            if predicate():return
            threading.Event().wait(.01)
        self.fail(message)
    def threaded_worker(self,harness,*,allow_live=True,listen=False):
        result=[]
        thread=threading.Thread(target=lambda:result.append(service.run_worker(self.paths,deps=harness.dependencies(),allow_live=allow_live,listen=listen)),daemon=True)
        thread.start();return thread,result

class LocalControlTests(ServiceTestCase):
    def test_paths_confined_to_selected_project_root(self):
        for name in ("worker_lock","launch_lock","status_file","events_file","stop_marker","pause_marker","cue_file","cue_lock","feed_file"):
            self.assertEqual(getattr(self.paths,name).parent,self.root/"artifacts/audience")
        self.assertEqual(self.paths.config_file,self.root/"config/twitch_audience.json")
        self.assertEqual(self.paths.log_file,self.root/".logs/audience/worker.log")
    def test_import_does_not_load_env_construct_http_or_start_threads(self):
        from twitch_audience.auth import AuthSettings,TokenStore
        name="twitch_audience._service_import_probe"
        spec=importlib.util.spec_from_file_location(name,service.__file__);module=importlib.util.module_from_spec(spec);sys.modules[name]=module
        try:
            with patch.object(AuthSettings,"from_env",side_effect=AssertionError("No env")), patch.object(TokenStore,"load",side_effect=AssertionError("No tokens")), patch.object(httpx.Client,"__init__",side_effect=AssertionError("No client")), patch.object(threading.Thread,"start",side_effect=AssertionError("No thread")):
                spec.loader.exec_module(module)
        finally:sys.modules.pop(name,None)
    def test_missing_status_and_stopped_controls_do_not_create_runtime(self):
        self.assertFalse(service.snapshot(self.paths)["running"]);self.assertFalse(service.is_running(self.paths))
        service.stop_worker(self.paths);self.assertFalse(self.paths.runtime.exists())
    def test_corrupt_nonobject_status_falls_back_safely(self):
        self.paths.runtime.mkdir(parents=True)
        for value in ("{broken","[]","null",'"bad"',"7"):
            with self.subTest(value=value):
                self.paths.status_file.write_text(value,encoding="utf-8")
                data=service.snapshot(self.paths);self.assertFalse(data["running"]);self.assertEqual(data["state"],"stopped")
    def test_stale_active_status_does_not_imply_running_pid(self):
        self.write_status({"state":"running","pid":999999,"mode":"live"})
        status=service.snapshot(self.paths);self.assertFalse(status["running"]);self.assertEqual(status["state"],"stopped")
    def test_status_reader_drops_secrets_raw_errors_and_unknown_fields(self):
        self.write_status({"state":"error","access_token":"PRIVATE_ACCESS","traceback":"PRIVATE_TRACEBACK","message":"PRIVATE_RAW_EXCEPTION","last_error_code":"PRIVATE_SECRET_TOKEN","attempts_session":-10})
        text=json.dumps(service.snapshot(self.paths));self.assertNotIn("PRIVATE_",text);self.assertNotIn("access_token",text);self.assertNotIn("traceback",text)
    def test_os_lock_probe_true_only_during_ownership(self):
        self.assertFalse(service.is_running(self.paths))
        with self.held():self.assertTrue(service.is_running(self.paths))
        self.assertFalse(service.is_running(self.paths))
    def test_duplicate_start_never_spawns_or_clears_owner_stop_marker(self):
        self.config()
        with self.held(),patch.object(service.subprocess,"Popen") as popen:
            self.paths.stop_marker.touch();service.start_worker(self.paths);popen.assert_not_called();self.assertTrue(self.paths.stop_marker.exists())
    def test_second_run_refuses_without_auth_or_clobbering_owner_status(self):
        self.config();self.write_status({"state":"running","message":"owner metadata"});original=self.paths.status_file.read_bytes()
        with self.held():code,forbidden=self.run_offline()
        self.assertEqual(code,1);forbidden.assert_not_called();self.assertEqual(self.paths.status_file.read_bytes(),original)
    def test_stop_only_writes_marker_and_never_kills_process(self):
        with self.held():service.stop_worker(self.paths);self.assertTrue(self.paths.stop_marker.exists())
        self.assertFalse(service.is_running(self.paths))
    def test_pause_resume_are_local_markers(self):
        with self.held():
            service.pause_worker(self.paths);self.assertTrue(self.paths.pause_marker.exists());service.resume_worker(self.paths);self.assertFalse(self.paths.pause_marker.exists())
    def test_start_spawns_hidden_cli_with_explicit_nonsecret_options(self):
        self.config();process=Mock(pid=4321);process.poll.return_value=None
        with patch.object(service,"is_running",side_effect=[False,True]),patch.object(service.subprocess,"Popen",return_value=process) as popen:
            service.start_worker(self.paths,listen=True)
        args,kwargs=popen.call_args;command=args[0]
        self.assertEqual(command[:3],[sys.executable,"-m","twitch_audience"])
        self.assertIn("--root",command);self.assertIn(str(self.root),command);self.assertIn("--listen",command);self.assertNotIn("--live",command)
        self.assertFalse(kwargs.get("shell",False));self.assertEqual(kwargs["stdin"],subprocess.DEVNULL)
        if os.name=="nt":self.assertTrue(kwargs.get("creationflags",0)&subprocess.CREATE_NO_WINDOW)
        else:self.assertTrue(kwargs.get("start_new_session"))
        self.assertNotIn("PRIVATE_",repr(command))
    def test_start_live_requires_fresh_allow_live_flag(self):
        self.config(live=True)
        with patch.object(service.subprocess,"Popen") as popen:
            with self.assertRaises((service.WorkerError,ValueError)):service.start_worker(self.paths)
        popen.assert_not_called()
    def test_cue_requires_running_worker_and_valid_nonempty_text(self):
        with self.assertRaises((service.WorkerError,ValueError)):service.submit_cue("Tình huống thử",self.paths)
        with self.held():
            for value in ("","   ","x"*601,None,12):
                with self.subTest(value=value),self.assertRaises((service.WorkerError,ValueError)):service.submit_cue(value,self.paths)
        self.assertFalse(self.paths.cue_file.exists())
    def test_cues_are_bounded_distinct_atomic_records(self):
        with self.held():
            for index in range(40):service.submit_cue("Tình huống "+str(index),self.paths)
        records=[json.loads(line) for line in self.paths.cue_file.read_text(encoding="utf-8").splitlines()]
        self.assertLessEqual(len(records),32);self.assertEqual(len({r["id"] for r in records}),len(records))
        for record in records:
            self.assertEqual(set(record),{"id","timestamp","text"});self.assertIsInstance(record["timestamp"],(int,float))
        self.assertFalse(list(self.paths.runtime.glob("*.tmp")))
    def test_cue_refused_after_stop_request(self):
        with self.held():
            service.stop_worker(self.paths)
            with self.assertRaises((service.WorkerError,ValueError)):service.submit_cue("Không gửi sau dừng",self.paths)
    def test_feed_prunes_expired_invalid_messages_and_caps_fifteen(self):
        self.paths.runtime.mkdir(parents=True);now=time.time()
        records=[asdict(RoomMessage(f"m{i}","44","viewer","#38BDF8","Public text","viewer",timestamp=now)) for i in range(20)]
        records+=[asdict(RoomMessage("old","44","viewer","#38BDF8","Expired","viewer",timestamp=now-601)),{"access_token":"PRIVATE_TOKEN"}]
        self.paths.feed_file.write_text(json.dumps(records),encoding="utf-8");data=service.read_feed(self.paths)
        self.assertEqual(len(data),15);self.assertEqual([m["message_id"] for m in data],[f"m{i}" for i in range(5,20)]);self.assertNotIn("PRIVATE_",json.dumps(data))
    def test_invalid_feed_cannot_break_status_or_create_files(self):
        self.assertEqual(service.read_feed(self.paths),[]);self.assertFalse(self.paths.runtime.exists());self.paths.runtime.mkdir(parents=True)
        for raw in ("null","{}","{broken"):
            self.paths.feed_file.write_text(raw,encoding="utf-8");self.assertEqual(service.read_feed(self.paths),[])

class WorkerLifecycleTests(ServiceTestCase):
    def test_actual_offline_simulation_finishes_without_remote_factories(self):
        self.config();code,forbidden=self.run_offline();self.assertEqual(code,0);forbidden.assert_not_called();status=self.read_status()
        self.assertEqual(status["state"],"stopped");self.assertEqual(status["mode"],"dry_run");self.assertEqual(status["messages_session"],1);self.assertEqual(status["generations_session"],0)
        self.assertFalse(service.is_running(self.paths));self.assertEqual(service.read_feed(self.paths),[])
    def test_unconfirmed_live_rejected_before_authentication(self):
        self.config(live=True,live_confirmed=False);code,forbidden=self.run_offline(allow_live=True)
        self.assertEqual(code,1);forbidden.assert_not_called();self.assertEqual(self.read_status()["state"],"error")
    def test_live_needs_fresh_allow_live_even_when_config_confirmed(self):
        self.config(live=True);code,forbidden=self.run_offline();self.assertEqual(code,1);forbidden.assert_not_called()
    def test_invalid_config_and_all_disabled_slots_fail_without_auth(self):
        self.paths.config_file.parent.mkdir(parents=True);self.paths.config_file.write_text('{"min_interval_s":1}',encoding="utf-8")
        code,forbidden=self.run_offline();self.assertEqual(code,1);forbidden.assert_not_called()
        self.config(slots=[replace(s,enabled=False) for s in AudienceConfig().slots]);code,forbidden=self.run_offline()
        self.assertEqual(code,1);forbidden.assert_not_called()
    def test_custom_config_path_used_without_rewriting_default(self):
        alternate=self.root/"alternate.json";save_config(AudienceConfig(game_name="Alternate Game",max_messages_per_session=1),alternate)
        code,forbidden=self.run_offline(config_path=alternate);self.assertEqual(code,0);forbidden.assert_not_called()
        self.assertEqual(self.read_status()["game_name"],"Alternate Game");self.assertFalse(self.paths.config_file.exists())
    def test_owned_worker_clears_stale_controls_before_start(self):
        self.config();self.paths.runtime.mkdir(parents=True);self.paths.stop_marker.touch();self.paths.pause_marker.touch()
        code,_=self.run_offline();self.assertEqual(code,0);self.assertFalse(self.paths.stop_marker.exists());self.assertFalse(self.paths.pause_marker.exists())
    def test_dry_listen_uses_one_listener_never_llm_or_sender(self):
        self.config();h=Harness(connected=("slot_2",));code=service.run_worker(self.paths,listen=True,deps=h.dependencies())
        self.assertEqual(code,0);self.assertEqual(h.receiver_factory.call_count,1);self.assertEqual(h.receiver_calls[0][0],h.clients["slot_2"])
        h.llm_factory.assert_not_called();self.assertFalse(h.sent);self.assertEqual([s.enabled for s in h.engine_configs[0].slots],[True,True,True])
    def test_live_preflight_uses_only_connected_enabled_accounts(self):
        self.config(live=True,slots=[replace(s,enabled=s.slot_id!="slot_2") for s in AudienceConfig().slots]);h=Harness(connected=("slot_1","slot_2"))
        self.assertEqual(service.run_worker(self.paths,allow_live=True,deps=h.dependencies()),0);self.assertEqual(set(h.clients),{"slot_1"})
        self.assertEqual([s.enabled for s in h.engine_configs[0].slots],[True,False,False]);self.assertEqual(h.engines[0].bot_user_ids["slot_1"],"11");self.assertEqual(h.receiver_factory.call_count,1)
    def test_duplicate_account_rejected_before_receiver_model(self):
        self.config(live=True);h=Harness();h.providers["slot_2"].user_id="11"
        self.assertEqual(service.run_worker(self.paths,allow_live=True,deps=h.dependencies()),1);h.receiver_factory.assert_not_called();h.llm_factory.assert_not_called();self.assertFalse(h.sent)
        for client in h.clients.values():client.close.assert_called_once()
        h.auth.close.assert_called_once()
    def test_live_without_connected_accounts_fails_before_receiver(self):
        self.config(live=True);h=Harness(connected=());self.assertEqual(service.run_worker(self.paths,allow_live=True,deps=h.dependencies()),1)
        h.receiver_factory.assert_not_called();h.llm_factory.assert_not_called()
    def test_shared_chat_startup_refuses_before_receiver_model(self):
        self.config(live=True);h=Harness(shared=True);self.assertEqual(service.run_worker(self.paths,allow_live=True,deps=h.dependencies()),1)
        h.receiver_factory.assert_not_called();h.llm_factory.assert_not_called();self.assertFalse(h.sent)
    def test_shared_chat_before_generation_never_wakes_model(self):
        self.config(live=True);h=Harness(shared=[False,True]);service.run_worker(self.paths,allow_live=True,deps=h.dependencies())
        h.llm_factory.assert_not_called();self.assertFalse(h.sent)
    def test_shared_chat_during_generation_suppresses_sender(self):
        self.config(live=True);h=Harness(shared=[False,False,True]);service.run_worker(self.paths,allow_live=True,deps=h.dependencies())
        h.llm_factory.assert_called_once();self.assertFalse(h.sent)
    def test_shared_chat_http_failure_fails_closed(self):
        self.config(live=True)
        def fail(_):raise RuntimeError("PRIVATE_RAW_PROVIDER_BODY")
        h=Harness(shared=fail);self.assertEqual(service.run_worker(self.paths,allow_live=True,deps=h.dependencies()),1)
        h.llm_factory.assert_not_called();self.assertNotIn("PRIVATE_",self.paths.status_file.read_text(encoding="utf-8"))
    def test_lazy_model_exact_options_stream_closed_and_no_health_poll(self):
        self.config(live=True);h=Harness();self.assertEqual(service.run_worker(self.paths,allow_live=True,deps=h.dependencies()),0)
        h.llm_factory.assert_called_once_with(timeout=110,max_retries=0,retry_unavailable=False)
        self.assertEqual(h.llm.stream_chat_completion.call_args.kwargs,{"max_tokens":90,"temperature":.85,"top_p":.95,"repeat_penalty":1.2})
        h.llm.check_server_health.assert_not_called();self.assertTrue(h.stream.closed);self.assertEqual(len(h.sent),1);h.llm.client.close.assert_called_once()
        self.assertEqual(self.read_status()["generations_session"],1)
    def test_stop_marker_at_final_guard_prevents_public_post(self):
        self.config(live=True);count=[0]
        def shared(_):
            count[0]+=1
            if count[0]==3:self.paths.stop_marker.touch()
            return False
        h=Harness(shared=shared);service.run_worker(self.paths,allow_live=True,deps=h.dependencies());h.llm_factory.assert_called_once();self.assertFalse(h.sent)
    def test_stop_after_shared_check_prevents_model_creation(self):
        self.config(live=True);count=[0]
        def shared(_):
            count[0]+=1
            if count[0]==2:self.paths.stop_marker.touch()
            return False
        h=Harness(shared=shared);service.run_worker(self.paths,allow_live=True,deps=h.dependencies());h.llm_factory.assert_not_called();self.assertFalse(h.sent)
    def test_stop_during_generation_holds_lock_until_finish_and_never_sends(self):
        self.config(live=True);started,release=threading.Event(),threading.Event()
        def wait_model():
            started.set()
            if not release.wait(3):raise AssertionError("Mock model was not released")
        h=Harness(stream=Stream(before=wait_model));thread,codes=self.threaded_worker(h)
        try:
            self.assertTrue(started.wait(3));self.assertTrue(service.is_running(self.paths));service.stop_worker(self.paths)
            self.wait_for(lambda:service.snapshot(self.paths)["state"]=="stopping")
            self.assertTrue(service.is_running(self.paths));self.assertFalse(h.sent)
        finally:release.set();thread.join(4)
        self.assertFalse(thread.is_alive());self.assertEqual(codes,[0]);self.assertFalse(h.sent);self.assertFalse(service.is_running(self.paths))
    def test_eventsub_loop_responsive_while_model_waits(self):
        self.config(live=True);started,release=threading.Event(),threading.Event();ticks=[]
        def wait_model():started.set();release.wait(3)
        async def receiver_hook(stop,status):
            deadline=time.monotonic()+2
            while not started.is_set() and time.monotonic()<deadline:await asyncio.sleep(.005)
            for number in range(5):ticks.append(number);await asyncio.sleep(.005)
            release.set()
        h=Harness(stream=Stream(before=wait_model),receiver_hook=receiver_hook)
        try:self.assertEqual(service.run_worker(self.paths,allow_live=True,deps=h.dependencies()),0)
        finally:release.set()
        self.assertTrue(started.is_set());self.assertEqual(ticks,[0,1,2,3,4]);self.assertEqual(len(h.sent),1)
    def test_received_roles_derive_from_verified_ids_not_display_names(self):
        self.config(live=True);h=Harness(events=[chat_event("91","streamer","streamer-msg"),chat_event("11","not_bot_name","bot-msg"),chat_event("44","bot_slot_1","viewer-msg")])
        self.assertEqual(service.run_worker(self.paths,allow_live=True,deps=h.dependencies()),0)
        roles={m.message_id:m.role for m in h.engines[0].room.messages()}
        self.assertEqual(roles["streamer-msg"],"streamer");self.assertEqual(roles["bot-msg"],"bot");self.assertEqual(roles["viewer-msg"],"viewer")
    def test_wrong_channel_and_malformed_events_ignored(self):
        self.config(live=True);h=Harness(events=[None,{},chat_event(message_id="bad-channel",broadcaster_user_id="92"),chat_event(message_id="bad-source",source_broadcaster_user_id="92"),chat_event(message_id="bad-text",message={"text":None})])
        self.assertEqual(service.run_worker(self.paths,allow_live=True,deps=h.dependencies()),0)
        ids={m.message_id for m in h.engines[0].room.messages()};self.assertFalse({"bad-channel","bad-source","bad-text"}&ids)
    def test_model_error_never_retries_or_echoes_runtime_metadata(self):
        self.config(live=True);h=Harness();h.llm.stream_chat_completion.side_effect=RuntimeError("PRIVATE_MODEL_TOKEN_AND_TRACEBACK")
        service.run_worker(self.paths,allow_live=True,deps=h.dependencies());self.assertEqual(h.llm.stream_chat_completion.call_count,1);self.assertFalse(h.sent)
        for path in (self.paths.status_file,self.paths.events_file):self.assertNotIn("PRIVATE_",path.read_text(encoding="utf-8"))
    def test_public_chat_absent_from_metadata_and_token_never_serialized(self):
        self.config(live=True);h=Harness(events=[chat_event(text="PRIVATE_PUBLIC_CHAT_BODY")]);service.run_worker(self.paths,allow_live=True,deps=h.dependencies())
        for path in (self.paths.status_file,self.paths.events_file):
            text=path.read_text(encoding="utf-8");self.assertNotIn("PRIVATE_PUBLIC_CHAT_BODY",text);self.assertNotIn("PRIVATE_TOKEN_",text);self.assertNotIn("Traceback (most recent",text)
    def test_startup_exception_is_safe_and_releases_lock(self):
        self.config(live=True);h=Harness();h.auth_factory.side_effect=RuntimeError("PRIVATE_AUTH_EXCEPTION")
        self.assertEqual(service.run_worker(self.paths,allow_live=True,deps=h.dependencies()),1);self.assertFalse(service.is_running(self.paths));status=self.read_status()
        self.assertEqual(status["state"],"error");self.assertNotIn("PRIVATE_",json.dumps(status))
    def test_disk_write_failure_still_releases_os_lock(self):
        self.config()
        with patch.object(service,"atomic_write",side_effect=PermissionError("PRIVATE_IO_FAILURE")):
            try:self.run_offline()
            except service.WorkerError:pass
        self.assertFalse(service.is_running(self.paths))
    def test_events_are_bounded_to_five_hundred_and_metadata_only(self):
        self.config()
        def factory(config,**kwargs):
            engine=Orchestrator(config,**kwargs)
            for _ in range(600):engine.pause();engine.resume()
            return engine
        h=Harness(engine_factory=factory)
        self.assertEqual(service.run_worker(self.paths,deps=h.dependencies()),0)
        records=[json.loads(line) for line in self.paths.events_file.read_text(encoding="utf-8").splitlines()]
        self.assertLessEqual(len(records),500);self.assertTrue(records)
        allowed={"ts","event_type","reason_code","slot_id","latency_ms"}
        for record in records:self.assertTrue(set(record)<=allowed)
        self.assertNotIn("PRIVATE_",json.dumps(records))
    def test_live_sender_failure_never_uses_another_account(self):
        self.config(live=True);h=Harness()
        original=h.make_helix
        def make(provider):
            client=original(provider);client.send_chat_message.side_effect=RuntimeError("PRIVATE_AMBIGUOUS_SEND");return client
        h.helix_factory.side_effect=make
        service.run_worker(self.paths,allow_live=True,deps=h.dependencies())
        self.assertEqual(sum(c.send_chat_message.call_count for c in h.clients.values()),1)
        self.assertEqual(h.llm.stream_chat_completion.call_count,1);self.assertNotIn("PRIVATE_",self.paths.events_file.read_text(encoding="utf-8"))
    def test_cleanup_waits_for_blocked_monitor_before_releasing_worker_lock(self):
        self.config();publisher_entered,release_publisher=threading.Event(),threading.Event()
        consumer_done,finished=threading.Event(),threading.Event();codes=[]
        original_publish=service._Worker.publish
        def publish(worker,final=False):
            if threading.current_thread().name=="audience-controls":
                publisher_entered.set()
                if not release_publisher.wait(5):raise AssertionError("Mock publisher not released")
            return original_publish(worker,final=final)
        def make_engine(config,**kwargs):
            engine=Orchestrator(config,**kwargs);original_tick=engine.tick
            def tick():
                if not publisher_entered.wait(2):raise AssertionError("Monitor did not publish")
                result=original_tick();consumer_done.set();return result
            engine.tick=tick;return engine
        h=Harness(engine_factory=make_engine)
        def run():
            try:codes.append(service.run_worker(self.paths,deps=h.dependencies()))
            finally:finished.set()
        with patch.object(service._Worker,"publish",publish):
            thread=threading.Thread(target=run,daemon=True);thread.start()
            try:
                self.assertTrue(publisher_entered.wait(2));self.assertTrue(consumer_done.wait(2))
                self.assertFalse(finished.wait(2.2),"Worker released while its publisher could still write")
                self.assertTrue(service.is_running(self.paths))
            finally:release_publisher.set();thread.join(4)
        self.assertFalse(thread.is_alive());self.assertEqual(codes,[0]);self.assertFalse(service.is_running(self.paths))
        h.auth_factory.assert_not_called();h.llm_factory.assert_not_called()
    def test_runtime_channel_refresh_is_applied_without_persisting_user_config(self):
        self.config(max_messages_per_session=60);clock=[1000.0]
        async def receiver_hook(stop,status):
            # Let the independent maintenance task establish its initial deadlines.
            await asyncio.sleep(0)
            clock[0]+=901
            deadline=time.monotonic()+2
            while sum(c.get_channel_info.call_count for c in h.clients.values())<2 and time.monotonic()<deadline:await asyncio.sleep(.01)
            self.paths.stop_marker.touch()
        h=Harness(receiver_hook=receiver_hook,clock=lambda:clock[0])
        service.run_worker(self.paths,listen=True,deps=h.dependencies())
        self.assertGreaterEqual(sum(c.get_channel_info.call_count for c in h.clients.values()),2)
        self.assertEqual(h.engines[0].config.game_name,"Mock Game")
        self.assertEqual(json.loads(self.paths.config_file.read_text(encoding="utf-8"))["game_name"],"")
    def test_periodic_identity_validation_covers_all_slots(self):
        self.config(max_messages_per_session=60);clock=[1000.0]
        async def receiver_hook(stop,status):
            await asyncio.sleep(0)
            clock[0]+=3501
            deadline=time.monotonic()+2
            while any(c.identity.call_count<2 for c in h.clients.values()) and time.monotonic()<deadline:await asyncio.sleep(.01)
            self.paths.stop_marker.touch()
        h=Harness(receiver_hook=receiver_hook,clock=lambda:clock[0]);service.run_worker(self.paths,listen=True,deps=h.dependencies())
        self.assertEqual(len(h.clients),3)
        self.assertTrue(all(c.identity.call_count>=2 for c in h.clients.values()))
    def test_quick_cue_reader_ignores_previous_session_and_consumes_current_once(self):
        self.config(max_messages_per_session=60);self.paths.runtime.mkdir(parents=True,exist_ok=True)
        self.paths.cue_file.write_text(json.dumps({"id":"a"*32,"timestamp":time.time()-30,"text":"OLD_SESSION_CUE"})+"\n",encoding="utf-8")
        def engine_factory(config,**kwargs):
            e=Orchestrator(config,**kwargs);e.quick_cue=Mock(wraps=e.quick_cue);return e
        async def receiver_hook(stop,status):
            service.submit_cue("CUE_FOR_CURRENT_SESSION",self.paths)
            deadline=time.monotonic()+2
            while not h.engines[0].quick_cue.called and time.monotonic()<deadline:await asyncio.sleep(.01)
            self.paths.stop_marker.touch()
        h=Harness(receiver_hook=receiver_hook,engine_factory=engine_factory)
        self.assertEqual(service.run_worker(self.paths,listen=True,deps=h.dependencies()),0)
        h.engines[0].quick_cue.assert_called_once_with("CUE_FOR_CURRENT_SESSION")
        self.assertNotIn("CUE_FOR_CURRENT_SESSION",self.paths.events_file.read_text(encoding="utf-8"))

class StartupCueTests(ServiceTestCase):
    def test_current_session_cue_accepted_during_config_load_precedes_first_tick(self):
        self.config();first_tick_cues=[]
        def factory(config,**kwargs):
            engine=Orchestrator(config,**kwargs)
            engine.quick_cue=Mock(wraps=engine.quick_cue);original_tick=engine.tick
            def tick():
                first_tick_cues.append(list(engine.quick_cue.call_args_list))
                return original_tick()
            engine.tick=tick;return engine
        h=Harness(engine_factory=factory);original_load=service.load_config
        def load(path):
            config=original_load(path)
            service.submit_cue("CUE_DURING_CONFIG_LOAD",self.paths)
            return config
        with patch.object(service,"load_config",side_effect=load):
            self.assertEqual(service.run_worker(self.paths,deps=h.dependencies()),0)
        h.engines[0].quick_cue.assert_called_once_with("CUE_DURING_CONFIG_LOAD")
        self.assertTrue(first_tick_cues and first_tick_cues[0],"Accepted startup cue was delayed until after the first turn")
        h.auth_factory.assert_not_called();h.llm_factory.assert_not_called()
    def test_cue_received_during_account_setup_is_in_first_model_prompt(self):
        self.config(live=True)
        def factory(config,**kwargs):
            engine=Orchestrator(config,**kwargs);engine.quick_cue=Mock(wraps=engine.quick_cue);return engine
        h=Harness(engine_factory=factory)
        def begin_auth():
            service.submit_cue("CUE_DURING_ACCOUNT_SETUP",self.paths)
            return h.auth
        h.auth_factory.side_effect=begin_auth
        self.assertEqual(service.run_worker(self.paths,allow_live=True,deps=h.dependencies()),0)
        h.engines[0].quick_cue.assert_called_once_with("CUE_DURING_ACCOUNT_SETUP")
        prompt=json.dumps(h.llm.stream_chat_completion.call_args.args[0],ensure_ascii=False)
        self.assertIn("CUE_DURING_ACCOUNT_SETUP",prompt)

class ContextRefreshTests(ServiceTestCase):
    def test_context_update_preserves_safety_and_caps_and_not_the_config_file(self):
        config=self.config();e=Orchestrator(config);e.update_stream_context("New Game","New Title")
        self.assertEqual(e.config.game_name,"New Game");self.assertEqual(e.config.stream_title,"New Title")
        self.assertEqual(e.config.dry_run,config.dry_run);self.assertEqual(e.config.max_messages_per_session,config.max_messages_per_session)
        self.assertEqual(json.loads(self.paths.config_file.read_text(encoding="utf-8"))["game_name"],"")
    def test_invalid_context_cannot_partially_replace_current_data(self):
        e=Orchestrator(AudienceConfig(game_name="Original",stream_title="Original Title"))
        for game,title in ((None,"new"),("new","x"*501)):
            with self.assertRaises(ValueError):e.update_stream_context(game,title)
            self.assertEqual(e.config.game_name,"Original");self.assertEqual(e.config.stream_title,"Original Title")
    def test_updated_context_reaches_next_model_prompt(self):
        config=AudienceConfig(target_channel="test_channel",dry_run=False,live_confirmed=True,max_messages_per_session=1)
        model=Mock(return_value="Một câu trả lời an toàn.");sender=Mock(return_value={"is_sent":True,"message_id":"sent"})
        e=Orchestrator(config,llm_fn=model,send_fn=sender);e.update_stream_context("Latest Game","Latest Title");e.tick()
        text=json.dumps(model.call_args.args[0],ensure_ascii=False);self.assertIn("Latest Game",text);self.assertIn("Latest Title",text)

class CLITests(ServiceTestCase):
    def setUp(self):super().setUp();self.cli=importlib.import_module("twitch_audience.__main__")
    def call(self,args):
        with redirect_stdout(StringIO()) as stdout,redirect_stderr(StringIO()) as stderr:code=self.cli.main(["--root",str(self.root),*args])
        return code,stdout.getvalue(),stderr.getvalue()
    def test_status_is_local_human_readable_not_raw_dict(self):
        with patch.object(service,"snapshot",return_value={"state":"stopped","mode":"dry_run","running":False,"messages_session":0,"max_messages_per_session":60,"access_token":"PRIVATE_TOKEN"}) as status:
            code,out,err=self.call(["status"])
        self.assertEqual(code,0);status.assert_called_once();self.assertIn("stopped",out.lower());self.assertNotIn("PRIVATE_TOKEN",out+err);self.assertNotIn("{'",out)
    def test_run_forwards_fresh_live_listen_flags(self):
        path=self.root/"custom.json"
        with patch.object(service,"run_worker",return_value=0) as run:code,_,_=self.call(["run","--config",str(path),"--listen","--live"])
        self.assertEqual(code,0);self.assertTrue(run.call_args.kwargs["listen"]);self.assertTrue(run.call_args.kwargs["allow_live"]);self.assertEqual(Path(run.call_args.kwargs["config_path"]),path)
    def test_run_defaults_do_not_allow_live_or_listener(self):
        with patch.object(service,"run_worker",return_value=0) as run:self.assertEqual(self.call(["run"])[0],0)
        self.assertFalse(run.call_args.kwargs["listen"]);self.assertFalse(run.call_args.kwargs["allow_live"])
    def test_run_propagates_worker_failure_exit_code(self):
        with patch.object(service,"run_worker",return_value=1):self.assertEqual(self.call(["run"])[0],1)
    def test_stop_pause_resume_use_only_local_controls(self):
        for command,function in (("stop","stop_worker"),("pause","pause_worker"),("resume","resume_worker")):
            with self.subTest(command=command),patch.object(service,function,return_value="Local request") as action:
                self.assertEqual(self.call([command])[0],0);action.assert_called_once()
    def test_cue_forwards_requested_public_context(self):
        with patch.object(service,"submit_cue",return_value="Cue queued") as action:self.assertEqual(self.call(["cue","Vừa thắng vòng đấu"])[0],0)
        self.assertEqual(action.call_args.args[0],"Vừa thắng vòng đấu")
    def test_runtime_errors_do_not_echo_private_exception_or_traceback(self):
        with patch.object(service,"run_worker",side_effect=RuntimeError("PRIVATE_RAW_EXCEPTION")):code,out,err=self.call(["run"])
        self.assertEqual(code,1);self.assertNotIn("PRIVATE_",out+err);self.assertNotIn("Traceback",out+err)
    def test_help_has_no_password_token_input_option(self):
        with redirect_stdout(StringIO()) as output,self.assertRaises(SystemExit) as exit_:self.cli.main(["run","--help"])
        self.assertEqual(exit_.exception.code,0);text=output.getvalue().lower();self.assertNotIn("--password",text);self.assertNotIn("--token",text)

class UnicodeIPCTests(ServiceTestCase):
    def test_thirty_two_maximum_unicode_or_escaped_control_cues_fit_reader_budget(self):
        for value in (chr(0x1F600)*600,chr(0)*600):
            with self.subTest(kind=ord(value[0])),self.held():
                self.paths.cue_file.unlink(missing_ok=True)
                for _ in range(32):service.submit_cue(value,self.paths)
                records=[json.loads(line) for line in self.paths.cue_file.read_text(encoding="utf-8").splitlines()]
                self.assertEqual(len(records),32)
                self.assertTrue(all(record["text"]==value for record in records))
                self.assertGreater(self.paths.cue_file.stat().st_size,65536)
                service.submit_cue("Another cue",self.paths)
                records=[json.loads(line) for line in self.paths.cue_file.read_text(encoding="utf-8").splitlines()]
                self.assertEqual(len(records),32)
                self.assertEqual(records[-1]["text"],"Another cue")
    def test_surrogate_cue_fails_safely_without_writing_and_bad_feed_is_rejected(self):
        value=chr(0xD800)
        with self.held():
            with self.assertRaises(service.WorkerError) as raised:service.submit_cue(value,self.paths)
            self.assertNotIn(value,str(raised.exception));self.assertFalse(self.paths.cue_file.exists())
        record=asdict(RoomMessage("surrogate","44","viewer","#38BDF8",value,"viewer",timestamp=time.time()))
        self.paths.feed_file.write_text(json.dumps([record]),encoding="utf-8")
        self.assertEqual(service.read_feed(self.paths),[])

if __name__=="__main__":unittest.main(verbosity=2)
