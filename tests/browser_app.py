"""Browser-only fixture: replaces every inference call before app execution."""
import runpy
import sys
from pathlib import Path
from unittest.mock import patch
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "local_app"))
sys.path.insert(0, str(ROOT / "tests"))
from verify_ui import MockClient
from verify_twitch_ui import FakeAuth
import twitch_ui
from twitch_bot.config import BotConfig
with patch("client.ModalLLMClient", MockClient), patch.object(twitch_ui,"auth_manager",return_value=FakeAuth()), patch.object(twitch_ui,"load_config",return_value=BotConfig(channel="test_channel")), patch.object(twitch_ui,"snapshot",return_value={"phase":"stopped","running":False,"message":"Offline QA fixture; no network"}):
    runpy.run_path(str(ROOT / "local_app/app.py"), run_name="__main__")
