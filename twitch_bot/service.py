"""Separate local worker, controlled by OS lock and cooperative stop marker."""
import asyncio
from collections import deque
import json
import os
import re
from pathlib import Path
import subprocess
import sys
import threading
import time
from filelock import FileLock, Timeout
from .config import ROOT, load_config, atomic_json, atomic_write

STATE=ROOT/"artifacts/twitch"
LOCK=ROOT/".logs/twitch/worker.lock"
STOP=STATE/"stop.marker"
EVENTS=STATE/"events.jsonl"
STATUS=STATE/"status.json"

def _lock():
    LOCK.parent.mkdir(parents=True,exist_ok=True)
    return FileLock(str(LOCK))

def is_running():
    lock=_lock()
    try:lock.acquire(timeout=0)
    except Timeout:return True
    else:lock.release();return False

def snapshot():
    try:data=json.loads(STATUS.read_text(encoding="utf-8"))
    except (OSError,ValueError):data={"phase":"stopped","message":"Chưa chạy worker."}
    if not isinstance(data,dict):data={"phase":"stopped","message":"Trạng thái local không hợp lệ; worker chưa chạy."}
    data["running"]=is_running()
    if not data["running"] and data.get("phase") not in ("error","stopped"):
        data.update(phase="stopped",message="Worker đã dừng; không tự khởi động lại.")
    data.setdefault("state",{"connected":"running","connecting":"starting"}.get(data.get("phase"),data.get("phase","stopped")))
    if not data["running"] and data["state"] not in ("error","stopped"):data["state"]="stopped"
    return data

def start_worker():
    config=load_config().validated()
    if not config.dry_run and not config.live_confirmed:raise ValueError("LIVE chưa được xác nhận. Xác nhận trong UI trước khi chạy.")
    STATE.mkdir(parents=True,exist_ok=True);LOCK.parent.mkdir(parents=True,exist_ok=True)
    with FileLock(str(LOCK.with_name("launch.lock")),timeout=3):
        if is_running():return "Worker đã chạy; không tạo tiến trình trùng."
        STOP.unlink(missing_ok=True)
        atomic_json(STATUS,{"state":"starting","phase":"starting","mode":"dry_run" if config.dry_run else "live","message":"Đang khởi động worker.","dry_run":config.dry_run,"pid":None,"started_at":time.time(),"updated_at":time.time(),"channel_login":config.channel,"ws_connected":False,"queue_depth":0,"accepted_last_hour":0,"generations_session":0,"last_error_code":None})
        with (LOCK.parent/"worker.log").open("a",encoding="utf-8") as log:
            process=subprocess.Popen([sys.executable,"-m","twitch_bot","run"],cwd=ROOT,stdin=subprocess.DEVNULL,stdout=log,stderr=log,
                    creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        for _ in range(30):
            if is_running():return "Worker đang khởi động. Bấm cập nhật trạng thái để xem kết nối."
            if process.poll() is not None:break
            time.sleep(.1)
        return "Worker chưa khởi động được. Xem trạng thái/lỗi cấu hình."

def stop_worker():
    if not is_running():return "Worker đã dừng."
    STATE.mkdir(parents=True,exist_ok=True);STOP.touch()
    return "Đã yêu cầu dừng. Không gửi thêm sau khi nhận tín hiệu; request LLM đang chạy có thể cần chờ kết thúc."

def run_worker():
    lock=_lock()
    try:lock.acquire(timeout=0)
    except Timeout:return 0
    stop=threading.Event();state_lock=threading.RLock();events=deque(maxlen=500)
    state={"phase":"starting","state":"starting","mode":"dry_run","pid":os.getpid(),"channel_login":"","ws_connected":False,"queue_depth":0,"accepted_last_hour":0,"generations_session":0,"last_error_code":None,"message":"Đang đọc cấu hình.","started_at":time.time()}
    engine=None;consumer=None;watcher=None;failure=None
    def event(record):
        kind=record.get("kind","error")
        kind={"queued":"accepted","request_error":"error","dropped":"send_dropped","expired":"dropped","preview":"accepted"}.get(kind,kind)
        allowed={"accepted","dropped","generated","sent","send_dropped","blocked_output","ws_reconnect","auth_revoked","error"}
        if kind not in allowed:kind="error"
        reason=str(record.get("reason_code",record.get("kind","event")))
        if not re.fullmatch(r"[a-z0-9_]{1,80}",reason):reason="unspecified"
        latency=record.get("latency_ms")
        if not isinstance(latency,(int,float)) or latency<0:latency=None
        events.append({"ts":time.time(),"event_type":kind,"reason_code":reason,"latency_ms":latency})
    def publish(phase=None):
        with state_lock:
            if phase:
                state.update(phase=phase,message={"connecting":"Đang kết nối Twitch.","connected":"Đang nghe chat Twitch.","reconnecting":"Đang kết nối lại Twitch.","stopped":"Worker đã dừng.","stopping":"Đang dừng; chờ request hiện tại kết thúc.","auth_revoked":"Twitch đã thu hồi quyền; cần đăng nhập lại."}.get(phase,phase))
                if phase=="reconnecting":event({"kind":"ws_reconnect"})
                if phase=="auth_revoked":
                    state["last_error_code"]="auth_revoked";event({"kind":"auth_revoked"})
            state["state"]={"connected":"running","connecting":"starting","auth_revoked":"error"}.get(state["phase"],state["phase"])
            state["ws_connected"]=state["phase"]=="connected"
            state["updated_at"]=time.time()
            state["events"]=[{"at":e["ts"],"kind":e["event_type"]} for e in list(events)[-20:]]
            if engine:
                view=engine.snapshot();state.update(view)
                state["preview"]="[DRY-RUN] Đã nhận yêu cầu; không gọi model hoặc gửi Twitch." if view.get("preview") else ""
                state["queue_depth"]=view["queue"];state["generations_session"]=view["stats"]["generated"]
                with engine.lock:state["accepted_last_hour"]=sum(engine.clock()-ts<3600 for ts in engine.hour)
            atomic_json(STATUS,state)
            atomic_write(STATE/"events.jsonl","".join(json.dumps(e,ensure_ascii=False)+"\n" for e in list(events)))
    def drain():
        if engine:engine.discard_pending()
    def monitor():
        last=0
        while not stop.wait(.25):
            if STOP.exists():
                stop.set();drain()
                try:publish("stopping")
                except OSError:pass
                return
            if time.monotonic()-last>=1:
                try:publish();last=time.monotonic()
                except OSError:stop.set();drain();return
    try:
        STOP.unlink(missing_ok=True)
        config=load_config().validated()
        if not config.dry_run and not config.live_confirmed:raise ValueError("live_unconfirmed")
        state.update(channel=config.channel,channel_login=config.channel,dry_run=config.dry_run,mode="dry_run" if config.dry_run else "live")
        from .auth import AuthSettings, TokenProvider, AuthError
        from .api import TwitchAPI, EventSubReceiver
        from .engine import BotEngine
        watcher=threading.Thread(target=monitor,daemon=True);watcher.start()
        api=TwitchAPI(TokenProvider(AuthSettings.from_env()))
        identity=api.identity();channel_id=api.resolve_channel(config.channel)
        state["bot_login"]=identity["login"]
        if not config.dry_run and api.shared_chat_active(channel_id):
            raise ValueError("Shared Chat unsupported for one-channel live mode")
        llm=[None]
        def generate(messages,max_tokens):
            if STOP.exists():stop.set()
            if stop.is_set():return ""
            if api.shared_chat_active(channel_id):
                stop.set();raise RuntimeError("Shared Chat detected; live stopped")
            if llm[0] is None:
                from local_app.client import ModalLLMClient
                llm[0]=ModalLLMClient(timeout=config.llm_timeout_s,max_retries=0,retry_unavailable=False)
            started=time.monotonic()
            stream=llm[0].stream_chat_completion(messages,max_tokens=max_tokens,temperature=0.7,top_p=0.95,repeat_penalty=1.2)
            try:
                output="".join(stream)
                event({"kind":"generated","latency_ms":round((time.monotonic()-started)*1000,2)})
                return output
            finally:stream.close()
        def send(text,reply_to):
            if STOP.exists():stop.set()
            if stop.is_set():return {"is_sent":False}
            if api.shared_chat_active(channel_id):
                stop.set();return {"is_sent":False}
            if STOP.exists():stop.set()
            if stop.is_set():return {"is_sent":False}
            try:
                result=api.send_chat(channel_id,text,reply_to)
            except AuthError:
                stop.set();raise
            return result.get("data",[{}])[0] if "data" in result else result
        engine=BotEngine(config,identity["user_id"],identity["login"],generate,send,stop=stop,event_sink=event)
        def consume():
            while not stop.is_set():
                outcome=engine.process_one()
                if outcome=="idle":stop.wait(.2)
        consumer=threading.Thread(target=consume,daemon=True);consumer.start()
        publish("connecting")
        if not stop.is_set():asyncio.run(EventSubReceiver(api,channel_id,engine.admit,stop,publish).run())
    except KeyboardInterrupt:
        stop.set()
    except Exception:
        state["last_error_code"]=state.get("last_error_code") or "worker_error"
        event({"kind":"error","reason_code":state["last_error_code"]})
        failure="Worker không thể tiếp tục. Kiểm tra OAuth/quyền, tên kênh, Shared Chat và kết nối; xem docs/USER_GUIDE.md. Không tự gửi lại."
        with state_lock:state.update(phase="error",message=failure)
    finally:
        try:
            stop.set();drain()
            if consumer:
                if consumer.is_alive():
                    try:publish("stopping")
                    except OSError:pass
                consumer.join()  # Keep singleton until current call ends; never kill unrelated PIDs.
            if watcher:watcher.join(timeout=2)
            if failure:state.update(phase="error",message=failure)
            else:state.update(phase="stopped",message="Worker đã dừng.")
            try:publish()
            except OSError:pass
        finally:lock.release()
    return 0
