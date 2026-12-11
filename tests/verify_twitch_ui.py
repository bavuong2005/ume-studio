"""Offline panel regression. Remote calls fail closed; process startup mocked."""
import dataclasses
import json
import os
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"local_app")]
from streamlit.testing.v1 import AppTest
import streamlit as st
from twitch_bot.config import BotConfig
import httpx

class FakeAuth:
    def snapshot(self):return {"status":"connected","login":"test_bot","message":"Local mock account"}
    def begin(self):return "https://id.twitch.tv/oauth2/authorize?client_id=fake"
    def disconnect(self):pass

checks={}
def run():
    import twitch_ui
    config=[BotConfig(channel="test_channel")]
    with patch.object(httpx.Client,"request",side_effect=AssertionError("No network in UI tests")), patch.object(twitch_ui,"auth_manager",return_value=FakeAuth()), patch.object(twitch_ui,"load_config",side_effect=lambda:config[0]), patch.object(twitch_ui,"save_config",side_effect=lambda c:config.__setitem__(0,c)), patch.object(twitch_ui,"snapshot",return_value={"phase":"stopped","running":False}), patch.object(twitch_ui,"start_worker",return_value="Mock worker started") as start, patch.object(twitch_ui,"stop_worker",return_value="Mock stop requested") as stop:
        at=AppTest.from_file(str(ROOT/"local_app/app.py"),default_timeout=20).run()
        at.radio(key="workspace").set_value("Twitch").run()
        assert not at.exception,[e.message for e in at.exception]
        assert at.title[0].value=="Trợ lý trên kênh Twitch"
        assert not start.called
        checks["panel_opens_without_network_or_process"]=True
        at.button(key="twitch_preview").click().run()
        assert not at.exception
        assert any("DRY-RUN" in c.value for c in at.code)
        assert not start.called
        checks["offline_preview_without_model"]=True
        at.button(key="twitch_start").click().run()
        assert start.call_count==1
        checks["dry_start_explicit_action"]=True
        config[0]=dataclasses.replace(config[0],dry_run=False)
        at.button(key="twitch_start").click().run()
        assert start.call_count==1
        assert any("xác nhận" in e.value for e in at.error)
        checks["live_start_requires_consent"]=True
        at.checkbox(key="tw_live_ack").set_value(True).run()
        at.button(key="twitch_start").click().run()
        assert start.call_count==2
        checks["live_start_after_explicit_consent"]=True
        at.button(key="twitch_stop").click().run()
        assert stop.call_count==1
        checks["stop_explicit_action"]=True
        at.radio(key="workspace").set_value("Chatbot").run()
        assert not at.exception
        assert len(at.chat_input)==1
        checks["return_to_existing_chat"]=True
    target=ROOT/"artifacts/checks/TWITCH_UI_CHECKS.json"
    target.write_text(json.dumps({"mode":"offline_mock","checks":checks},indent=2),encoding="utf-8")
    print(json.dumps(checks))

if __name__=="__main__":run()
