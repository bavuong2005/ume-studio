"""Offline Chromium/agent-API QA against the synthetic Audience fixture only."""
from __future__ import annotations
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(ROOT / ".tools/browsers")
from playwright.sync_api import sync_playwright

TARGET = ROOT / "artifacts/checks/AUDIENCE_UI_BROWSER_CHECKS.json"
SHOTS = ROOT / "artifacts/screenshots/audience"
LOG = ROOT / "artifacts/logs/AUDIENCE_UI_BROWSER_SERVER.log"


def main():
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    SHOTS.mkdir(parents=True, exist_ok=True)
    LOG.parent.mkdir(parents=True, exist_ok=True)
    checks, evidence, errors, requests, external = {}, {}, [], [], []
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    args = [sys.executable, "-m", "streamlit", "run", "tests/audience_browser_app.py", "--server.address=127.0.0.1", f"--server.port={port}", "--server.headless=true", "--server.enableAgentApi=true", "--browser.gatherUsageStats=false", "--server.fileWatcherType=none"]
    options = {"cwd": ROOT, "stdin": subprocess.DEVNULL}
    if os.name == "nt": options["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    failure = None
    with LOG.open("w", encoding="utf-8") as log:
        proc = subprocess.Popen(args, stdout=log, stderr=log, **options)
        try:
            for _ in range(100):
                if proc.poll() is not None: raise AssertionError("QA Streamlit process exited")
                try:
                    with urlopen(base + "/_stcore/health", timeout=1) as response:
                        if response.status == 200: break
                except OSError: time.sleep(.1)
            else: raise AssertionError("QA local server did not become ready")

            # Read the running version's protocol before interacting with the app.
            with urlopen(base + "/_stcore/agent/openapi.json", timeout=5) as response:
                protocol = json.load(response)
            assert protocol.get("paths"), "Missing agent API protocol"
            def interact(value):
                req = Request(base + "/_stcore/agent/interact", data=json.dumps(value).encode(), headers={"Content-Type": "application/json"})
                try:
                    with urlopen(req, timeout=30) as response: result = json.load(response)
                except HTTPError as exc:
                    raise AssertionError(exc.read().decode("utf-8", "replace")) from None
                assert result.get("status") == "ready", str(result)[:1500]
                return result
            first = interact({})
            sid = first["session_id"]
            studio = interact({"session_id": sid, "widget_state": {"workspace": "🎭 Virtual Audience (3 AI)"}})
            assert "Virtual Audience Studio" in json.dumps(studio, ensure_ascii=False)
            checks["agent_api_real_runtime_both_routes_ready"] = True

            with sync_playwright() as p:
                browser = p.chromium.launch(args=["--disable-background-networking"])
                context = browser.new_context(viewport={"width": 1600, "height": 1050}, device_scale_factor=1)
                def route_handler(route):
                    u = urlsplit(route.request.url)
                    if u.scheme in {"http", "https"} and u.hostname not in {"127.0.0.1", "localhost"}:
                        external.append(route.request.url)
                        route.abort()
                    else: route.continue_()
                context.route("**/*", route_handler)
                page = context.new_page()
                page.on("pageerror", lambda err: errors.append(str(err)))
                page.on("request", lambda req: requests.append(req.url))
                page.goto(base, wait_until="networkidle")
                page.get_by_text("Bắt đầu từ một câu hỏi.", exact=False).wait_for()
                assert not page.get_by_test_id("stException").count()
                page.get_by_text("🎭 Virtual Audience (3 AI)", exact=True).click()
                page.get_by_role("heading", name="Virtual Audience Studio", exact=True).wait_for()
                root = page.locator(".st-key-audience_studio")
                page.locator(".audience-chat-row").last.wait_for()
                assert not page.get_by_test_id("stException").count()
                assert page.locator(".stApp").evaluate("e=>getComputedStyle(e).backgroundColor") == "rgb(14, 14, 16)"
                assert page.locator(".st-key-audience_deck").evaluate("e=>getComputedStyle(e).backgroundColor") == "rgb(24, 24, 27)"
                assert root.get_by_role("tab").count() == 3
                assert root.locator(".audience-account").count() == 3
                assert len(root.locator(".audience-account-title").all_text_contents()) == 3
                checks["twitch_palette_three_tabs_three_account_cards"] = True
                title_box = page.get_by_role("heading", name="Virtual Audience Studio", exact=True).bounding_box()
                chrome_box = page.get_by_test_id("stHeader").bounding_box()
                assert title_box["y"] >= chrome_box["y"] + chrome_box["height"], (title_box, chrome_box)
                checks["desktop_header_clear_of_streamlit_toolbar"] = True
                chat = page.locator(".st-key-audience_chat")
                deck = page.locator(".st-key-audience_deck")
                a, b = chat.bounding_box(), deck.bounding_box()
                ratio = a["width"] / (a["width"] + b["width"])
                assert .60 <= ratio <= .70, ratio
                assert abs(a["height"] - 460) <= 2, a
                assert b["x"] > a["x"] + a["width"]
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                evidence["desktop_left_width_ratio"] = round(ratio, 3)
                evidence["chat_height_px"] = a["height"]
                checks["desktop_65_35_grid_and_460px_chat"] = True
                assert chat.locator(".audience-chat-row").count() == 15
                assert chat.locator("img,script,svg").count() == 0
                assert page.evaluate("window.__qa_xss || 0") == 0
                assert '<script>window.__qa_xss=2</script>' in chat.inner_text()
                assert chat.locator(".audience-streamer").count() >= 1
                assert chat.locator(".audience-reply").count() >= 1
                checks["chat_html_escaped_reply_streamer_badges"] = True
                page.wait_for_function("""()=>{const e=document.querySelector('.st-key-audience_chat');if(!e)return false;const x=[e,...e.querySelectorAll('*')].find(n=>n.scrollHeight>n.clientHeight+8&&['auto','scroll'].includes(getComputedStyle(n).overflowY));return x&&x.scrollHeight-x.clientHeight-x.scrollTop<=16}""", timeout=5000)
                page.screenshot(path=str(SHOTS / "studio-desktop.png"), full_page=True)
                scroll = chat.evaluate("""e=>{const nodes=[e,...e.querySelectorAll('*')];const x=nodes.find(n=>n.scrollHeight>n.clientHeight+8&&['auto','scroll'].includes(getComputedStyle(n).overflowY));return x?{height:x.clientHeight,total:x.scrollHeight,bottom:x.scrollHeight-x.clientHeight-x.scrollTop}:null}""")
                assert scroll and scroll["bottom"] <= 16, scroll  # Native scroll padding keeps the last row clear.
                last = chat.locator(".audience-chat-row").last.bounding_box()
                assert last["y"] + last["height"] <= a["y"] + a["height"] + 2, (last, a)  # One-pixel border/subpixel rounding.
                evidence["chat_scroll"] = scroll
                checks["chat_autoscroll_latest_message_visible"] = True

                def contrast(locator, pseudo=None):
                    return locator.evaluate(r"""(el,pseudo)=>{
                      const rgb=s=>(s.match(/[\d.]+/g)||[]).map(Number);
                      let fg=rgb(getComputedStyle(el,pseudo).color),bg=[14,14,16],chain=[],node=el;
                      while(node){chain.unshift(rgb(getComputedStyle(node).backgroundColor));node=node.parentElement;}
                      for(const c of chain){const a=c.length>3?c[3]:1;if(c.length>=3)bg=bg.map((v,i)=>c[i]*a+v*(1-a));}
                      const alpha=fg.length>3?fg[3]:1;fg=fg.slice(0,3).map((v,i)=>v*alpha+bg[i]*(1-alpha));
                      const lum=c=>c.map(v=>{v/=255;return v<=.04045?v/12.92:((v+.055)/1.055)**2.4}).reduce((s,v,i)=>s+v*[.2126,.7152,.0722][i],0);
                      const a=lum(fg),b=lum(bg);return(Math.max(a,b)+.05)/(Math.min(a,b)+.05);
                    }""", pseudo)
                samples = [root.locator(".audience-message").first, root.locator(".audience-time").first, root.locator(".audience-account-sub").first, root.locator(".audience-footnote"), root.get_by_role("button", name="Start", exact=True).locator("p")]
                ratios = [contrast(x) for x in samples]
                assert min(ratios) >= 4.5, ratios
                evidence["sample_contrast_minimum"] = round(min(ratios), 2)
                checks["text_timestamp_caption_primary_button_contrast"] = True
                page.screenshot(path=str(SHOTS / "studio-desktop.png"), full_page=True)

                root.get_by_role("tab", name="Nhân vật & Kênh", exact=True).click()
                channel = root.get_by_role("textbox", name="Target Channel Username", exact=True)
                channel.fill("draft_channel")
                channel.press("Tab")
                page.wait_for_timeout(300)
                root.get_by_role("button", name="Start", exact=True).click()
                root.get_by_role("button", name="Pause", exact=True).wait_for(state="visible")
                page.wait_for_function("document.querySelector('.audience-pill')?.textContent==='DRY-RUN'")
                page.wait_for_timeout(2300)
                assert channel.input_value() == "draft_channel"
                assert root.get_by_role("button", name="Start", exact=True).is_disabled()
                checks["local_fragment_preserves_draft_with_mock_worker"] = True
                root.get_by_role("button", name="Pause", exact=True).click()
                root.get_by_role("button", name="Resume", exact=True).wait_for()
                root.get_by_role("button", name="Resume", exact=True).click()
                root.get_by_role("button", name="Pause", exact=True).wait_for()
                cue = root.get_by_role("textbox", name="Tình huống vừa xảy ra", exact=True)
                cue.fill("Vừa thắng màn đấu trong mô phỏng offline.")
                root.get_by_role("button", name="Gửi", exact=True).click()
                root.get_by_role("button", name="Stop", exact=True).click()
                page.wait_for_function("document.querySelector('.audience-pill')?.textContent==='STOPPED'")
                checks["native_controls_and_cue_with_mock_worker"] = True
                root.get_by_role("tab", name="Nhịp & Chi phí", exact=True).click()
                live = root.get_by_role("checkbox", name="Bật Live Mode (Gửi tin thật lên Twitch)", exact=True)
                assert not live.is_checked()
                root.get_by_text("Bật Live Mode (Gửi tin thật lên Twitch)", exact=True).click()
                assert live.is_checked()
                page.get_by_text("💬 AI Chatbot", exact=True).click()
                page.get_by_text("Bắt đầu từ một câu hỏi.", exact=False).wait_for()
                assert page.locator('iframe[title="Gemma Terminal Studio"]').count() == 1
                page.get_by_text("🎭 Virtual Audience (3 AI)", exact=True).click()
                page.get_by_role("heading", name="Virtual Audience Studio", exact=True).wait_for()
                root.get_by_role("tab", name="Nhịp & Chi phí", exact=True).click()
                assert not live.is_checked()
                checks["navigation_restores_chatbot_and_clears_live_consent"] = True
                page.screenshot(path=str(SHOTS / "studio-cost.png"), full_page=True)
                root.get_by_role("button", name="Start", exact=True).focus()
                assert root.get_by_role("button", name="Start", exact=True).evaluate("e=>document.activeElement===e")
                assert root.locator('input[aria-label=""],textarea[aria-label=""]').count() == 0
                checks["native_labels_and_keyboard_focus"] = True
                root.get_by_role("tab", name="Tài khoản (3)", exact=True).click()
                # Collapse while the desktop control is stable; mobile resizing
                # can auto-hide it between an is_visible() check and a click.
                collapse = page.get_by_role("button", name="Collapse sidebar", exact=True)
                if collapse.is_visible(): collapse.click()
                page.set_viewport_size({"width": 390, "height": 844})
                page.wait_for_timeout(500)
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "Mobile page overflows"
                ca, db = chat.bounding_box(), deck.bounding_box()
                assert db["y"] > ca["y"] + ca["height"], (ca, db)
                checks["mobile_columns_stack_without_horizontal_overflow"] = True
                page.get_by_test_id("stMain").evaluate("e=>e.scrollTop=0")
                title_box = page.get_by_role("heading", name="Virtual Audience Studio", exact=True).bounding_box()
                chrome_box = page.get_by_test_id("stHeader").bounding_box()
                assert title_box["y"] >= chrome_box["y"] + chrome_box["height"], (title_box, chrome_box)
                checks["mobile_header_clear_of_streamlit_toolbar"] = True
                page.screenshot(path=str(SHOTS / "studio-mobile.png"), full_page=True)
                deck.scroll_into_view_if_needed()
                page.screenshot(path=str(SHOTS / "studio-mobile-deck.png"), full_page=True)
                page.emulate_media(reduced_motion="reduce")
                assert root.locator(".audience-chat-row").first.evaluate("e=>getComputedStyle(e).animationName") == "none"
                checks["reduced_motion_respected"] = True
                assert not errors, errors
                assert not external, external
                checks["no_browser_exceptions_or_external_requests"] = True
                context.close()
                browser.close()
        except Exception as exc:
            failure = f"{type(exc).__name__}: {exc}"
        finally:
            proc.terminate()
            try: proc.wait(timeout=10)
            except subprocess.TimeoutExpired: proc.kill(); proc.wait(timeout=5)
    log_text = LOG.read_text(encoding="utf-8", errors="replace")
    assert not proc.poll() is None, "QA server left running"
    checks["qa_server_stopped"] = True
    evidence["new_studio_warning_or_traceback"] = any(x in log_text for x in ("Uncaught app execution", "StreamlitAPIException", "Traceback (most recent call last)"))
    if evidence["new_studio_warning_or_traceback"] and not failure: failure = "QA server logged a traceback"
    payload = {"mode": "offline_mock_browser", "passed": failure is None and all(checks.values()), "checks": checks, "evidence": evidence, "external_requests": len(external), "browser_errors": errors, "oauth_real": False, "modal_requests": 0, "production_worker_started": False, "screenshots": [str(p.relative_to(ROOT)).replace('\\','/') for p in SHOTS.glob('studio-*.png')], "source_sha256": {str(p.relative_to(ROOT)).replace('\\','/'): hashlib.sha256(p.read_bytes()).hexdigest() for p in [ROOT/'local_app/app.py', ROOT/'local_app/audience_ui.py', ROOT/'tests/audience_browser_app.py', Path(__file__)]}}
    if failure: payload["failure"] = failure
    TARGET.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(payload, ensure_ascii=True))
    return 0 if payload["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
