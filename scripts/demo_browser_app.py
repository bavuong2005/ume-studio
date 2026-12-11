"""Clean offline browser fixture for Ume Studio v0.1.0 demo video.

Provides natural Vietnamese mock data (no debug/XSS strings) while keeping
all LLM, GPU, Twitch, and worker calls fully offline and reproducible.
"""
from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import time
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import backend_adapter as ba
from server import create_app

sandbox = tempfile.TemporaryDirectory()
root = Path(sandbox.name)
ba.ROOT = root

ap = root / "audience.json"
tp = root / "twitch.json"
ba.ac.save_config(ba.ac.AudienceConfig(), ap)
ba.tc.save_config(
    ba.tc.BotConfig(
        channel="ume_studio_live",
        blocked_terms=["spam", "link_la", "quang_cao"],
    ),
    tp,
)

aload, asave = ba.ac.load_config, ba.ac.save_config
tload, tsave = ba.tc.load_config, ba.tc.save_config
ba.ac.load_config = lambda: aload(ap)
ba.ac.save_config = lambda c: asave(c, ap)
ba.tc.load_config = lambda: tload(tp)
ba.tc.save_config = lambda c: tsave(c, tp)

state = {
    "running": False,
    "state": "stopped",
    "messages_session": 3,
    "max_messages_per_session": 60,
    "max_duration_minutes": 90,
}

feed_items = [
    {
        "sender_name": "Mina",
        "content": "Giao diện pastel nhìn dịu mắt ghê, avatar Vivi tương tác dễ thương quá!",
    },
    {
        "sender_name": "HuyDev",
        "content": "Chào Ume Studio v0.1.0! Streaming trả lời nhanh và mượt thật.",
    },
    {
        "sender_name": "Kira",
        "content": "Mình rất thích chế độ chạy thử dry-run trước khi lên sóng thật.",
    },
]

ba.audience.snapshot = lambda: dict(state)
ba.audience.is_running = lambda: state["running"]
ba.audience.read_feed = lambda: list(feed_items)


def start(**kwargs):
    state.update(running=True, state="running")
    return "started"


def control(name):
    state["state"] = name
    if name == "stopped":
        state["running"] = False
    return name


def submit_cue(text: str):
    feed_items.append(
        {
            "sender_name": "Host Cue",
            "content": text,
        }
    )
    state["messages_session"] = len(feed_items)
    return "queued: " + text


ba.audience.start_worker = start
ba.audience.pause_worker = lambda: control("paused")
ba.audience.resume_worker = lambda: control("running")
ba.audience.stop_worker = lambda: control("stopped")
ba.audience.submit_cue = submit_cue

ba.twitch.snapshot = lambda: {
    "running": False,
    "phase": "stopped",
    "dry_run": True,
}
ba.twitch.is_running = lambda: False
ba.twitch.start_worker = lambda: "started"
ba.twitch.stop_worker = lambda: "stopped"


class DemoLLM:
    client = Mock()

    def check_server_health(self):
        return True, "GPU sẵn sàng · Gemma 4 Local"

    def stream_chat_completion(self, *args, **kwargs):
        chunks = [
            "Chào bạn! **Ume Studio** là không gian làm việc AI dành cho streamer và nhà sáng tạo nội dung.\n\n",
            "Các điểm nổi bật ở bản `v0.1.0`:\n",
            "- **AI Chatbot & Vivi**: Phản hồi streaming mượt mà kèm trợ lý avatar tương tác.\n",
            "- **Virtual Audience**: Giả lập khán giả thông minh để luyện tập kịch bản livestream.\n",
            "- **Twitch Bot**: Tự động tương tác và xem trước an toàn ở chế độ offline.\n",
        ]
        for text in chunks:
            time.sleep(0.32)
            yield text


ba.ModalLLMClient = DemoLLM
backend = ba.Backend()
app = create_app(backend)
