"""Offline UI regression: all inference calls are replaced with a mock."""
import json
import sys
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "local_app"))
from streamlit.testing.v1 import AppTest
import streamlit as st
from client import ChatbotError

class MockClient:
    calls = []
    fail = False
    def check_server_health(self):
        self.calls.append(("health",))
        return False, "Endpoint mock: HTTP 404. Deployment cần khởi động lại."
    def stream_chat_completion(self, messages, **kwargs):
        self.calls.append(("chat", messages, kwargs))
        if self.fail:
            raise ChatbotError("Mock: không thể kết nối (404).")
        yield "Phản hồi "
        yield "**giả lập** thành công."

results = {}
def clean(at):
    assert not list(at.exception), [e.message for e in at.exception]

def run():
    st.cache_resource.clear()
    with patch("client.ModalLLMClient", MockClient):
        at = AppTest.from_file(str(ROOT / "local_app/app.py"), default_timeout=20).run()
        clean(at)
        assert not MockClient.calls
        results["open_without_remote_call"] = True
        assert at.toggle[0].value is True
        at.toggle[0].set_value(False).run()
        clean(at)
        assert not MockClient.calls
        at.toggle[0].set_value(True).run()
        clean(at)
        assert not MockClient.calls
        results["matrix_toggle_without_remote_call"] = True
        assert [s.value for s in at.slider] == [0.7, 0.95, 1.2, 2048]
        at.slider[0].set_value(0.85).run()
        clean(at)
        assert not MockClient.calls
        results["slider_without_remote_call"] = True
        next(b for b in at.button if "review code" in b.label).click().run()
        clean(at)
        assert not MockClient.calls
        assert "draft_prompt" in at.session_state
        results["suggestion_drafts_only"] = True
        at.button(key="send_draft").click().run()
        clean(at)
        assert len(at.session_state.messages) == 2
        assert MockClient.calls[-1][2]["temperature"] == 0.85
        assert MockClient.calls[-1][1][0]["role"] == "system"
        results["draft_send_stream_and_parameters"] = True
        at.chat_input[0].set_value("Câu hỏi tiếp theo").run()
        clean(at)
        assert len(at.session_state.messages) == 4
        assert len(MockClient.calls[-1][1]) == 4
        results["conversation_context"] = True
        at.button(key="clear_history").click().run()
        clean(at)
        assert not at.session_state.messages
        results["reset"] = True
        MockClient.fail = True
        at.chat_input[0].set_value("Kiểm tra lỗi").run()
        clean(at)
        assert not at.session_state.messages
        assert any("404" in e.value for e in at.error)
        results["safe_error_without_history_pollution"] = True
        at.button(key="check_gpu").click().run()
        clean(at)
        assert MockClient.calls[-1][0] == "health"
        assert any("404" in w.value for w in at.warning)
        count = len(MockClient.calls)
        at.slider[0].set_value(0.7).run()
        clean(at)
        assert len(MockClient.calls) == count
        results["manual_health_persists_without_polling"] = True
    target = ROOT / "artifacts/checks/UI_CHECKS.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps({"mode": "offline_mock", "checks": results}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(results, ensure_ascii=True))

if __name__ == "__main__":
    run()
