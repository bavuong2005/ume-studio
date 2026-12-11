"""Browser QA fixture: all account, worker and inference dependencies are fake."""
from dataclasses import replace
from pathlib import Path
import runpy
import sys
import time

import httpx
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "local_app")]
import audience_ui as ui
from twitch_audience.config import AudienceConfig

if "_qa_audience_config" not in st.session_state:
    st.session_state["_qa_audience_config"] = AudienceConfig(target_channel="demo_channel", game_name="Just Chatting", stream_title="Offline Studio preview")
if "_qa_audience_state" not in st.session_state:
    st.session_state["_qa_audience_state"] = {"running": False, "state": "stopped", "mode": "dry_run", "connection_mode": "offline", "messages_session": 14, "max_messages_per_session": 60, "elapsed_s": 840, "max_duration_minutes": 90}
if "_qa_audience_accounts" not in st.session_state:
    st.session_state["_qa_audience_accounts"] = {"slot_1": {"connected": True, "status": "connected", "login": "demo_minh", "user_id": "101"}, "slot_2": {"connected": True, "status": "connected", "login": "demo_khang", "user_id": "102"}, "slot_3": {"connected": False, "status": "idle", "login": "", "user_id": ""}}


def account(slot):
    return {"slot_id": slot, **st.session_state["_qa_audience_accounts"][slot]}


def status():
    result = dict(st.session_state["_qa_audience_state"])
    result.update({"target_channel": "demo_channel", "game_name": "Just Chatting", "stream_title": "Offline Studio preview", "next_turn_in_s": 24, "rest_remaining_s": 240, "accounts": [account(s) for s in ("slot_1", "slot_2", "slot_3")]})
    return result


def feed():
    names = [("101", "demo_minh", "bot", "#00E676"), ("102", "demo_khang", "bot", "#FF6B6B"), ("900", "demo_channel", "streamer", "#C7A1FF")]
    messages = ["Pha vừa rồi phối hợp đẹp đấy, thử giữ góc bên trái xem sao.", "Boss còn một chút máu thôi, bình tĩnh là được!", "Mình sẽ thử đổi chiến thuật ở lượt tiếp theo nhé."]
    records = []
    for i in range(15):
        uid, name, role, color = names[i % 3]
        records.append({"message_id": f"qa_{i}", "sender_id": uid, "sender_name": name, "role": role, "color_hex": color, "content": messages[i % 3], "reply_to_name": names[(i - 1) % 3][1] if i % 2 else "", "timestamp": time.time() - (15 - i) * 15})
    records[-1].update(sender_name='<img src=x onerror="window.__qa_xss=1">', content='<script>window.__qa_xss=2</script> Tin nhắn kiểm tra HTML an toàn.', reply_to_name='<svg onload="window.__qa_xss=3">', role="viewer", color_hex='red;position:fixed')
    return records


def save(config):
    st.session_state["_qa_audience_config"] = config


def start(**options):
    c = st.session_state["_qa_audience_config"]
    st.session_state["_qa_audience_state"].update(running=True, state="running", mode="dry_run" if c.dry_run else "live", connection_mode="twitch" if options.get("listen") or not c.dry_run else "offline", max_messages_per_session=c.max_messages_per_session, max_duration_minutes=c.max_duration_minutes)
    return "QA worker started; no subprocess"


def stop():
    st.session_state["_qa_audience_state"].update(running=False, state="stopped")
    return "QA stopped"


def pause():
    st.session_state["_qa_audience_state"]["state"] = "paused"
    return "QA paused"


def resume():
    st.session_state["_qa_audience_state"]["state"] = "running"
    return "QA resumed"


class FakeAuth:
    def start_oauth_flow(self, slot):
        return "https://id.twitch.tv/oauth2/authorize?client_id=offline_fixture&state=fixture"
    def snapshot(self, slot):
        return account(slot)
    def disconnect_slot(self, slot):
        st.session_state["_qa_audience_accounts"][slot] = {"connected": False, "status": "idle", "login": "", "user_id": ""}


class ForbiddenClient:
    def __init__(self, *a, **kw):
        raise AssertionError("No inference or health client in Studio browser QA")


def forbidden(*args, **kwargs):
    raise AssertionError("External HTTP, OAuth callback, and actual worker calls are forbidden")


# Timed fragments run after the entrypoint returns: keep fakes installed for
# this isolated QA process, rather than restoring real readers on script exit.
import client
httpx.Client.request = forbidden
httpx.AsyncClient.request = forbidden
client.ModalLLMClient = ForbiddenClient
ui.load_config = lambda: st.session_state["_qa_audience_config"]
ui.save_config = save
ui.snapshot = status
ui.read_feed = feed
ui.local_auth_snapshot = account
ui.auth_manager = lambda: FakeAuth()
ui.start_worker = start
ui.stop_worker = stop
ui.pause_worker = pause
ui.resume_worker = resume
ui.submit_cue = lambda text: "Offline cue queued"
runpy.run_path(str(ROOT / "local_app/app.py"), run_name="__main__")
