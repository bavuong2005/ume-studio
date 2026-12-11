"""Record a clean 16:9 master demo video for Ume Studio v0.1.0.

Outputs to artifacts/demo-v0.1.0/ (or DEMO_OUT_DIR):
  - raw.webm
  - chapters.json
  - events.json
  - recording_meta.json
  - studio_hero_capture.png (high-res screenshot for thumbnail)

No burn-in captions or archive badges are rendered on the UI.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
import httpx
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
_out_env = os.environ.get("DEMO_OUT_DIR")
OUT = Path(_out_env) if _out_env and Path(_out_env).is_absolute() else ROOT / (_out_env or "artifacts/demo-v0.1.0")
OUT.mkdir(parents=True, exist_ok=True)

VIEWPORT = {"width": 1440, "height": 810}  # Exact 16:9

# Reuse sibling main repo Playwright browsers if local .tools/browsers is absent
local_browsers = ROOT / ".tools" / "browsers"
sibling_browsers = ROOT.parent / "gemma4-modal-chatbot" / ".tools" / "browsers"
if local_browsers.exists():
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(local_browsers)
elif sibling_browsers.exists():
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(sibling_browsers)

with socket.socket() as sock:
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]

url = f"http://127.0.0.1:{port}"


def main() -> None:
    chapters: list[dict] = []
    events: list[dict] = []

    with (OUT / "fixture-server.log").open("w", encoding="utf-8") as log:
        proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "demo_browser_app:app",
                "--app-dir",
                "scripts",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
            ],
            cwd=ROOT,
            stdout=log,
            stderr=log,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        try:
            for _ in range(150):
                try:
                    if httpx.get(url + "/api/gpu/status", trust_env=False, timeout=1).status_code == 200:
                        break
                except httpx.TransportError:
                    time.sleep(0.1)
            else:
                raise RuntimeError(f"Demo fixture did not start; see {OUT / 'fixture-server.log'}")

            with sync_playwright() as p:
                browser = p.chromium.launch()
                context = browser.new_context(
                    viewport=VIEWPORT,
                    record_video_dir=str(OUT),
                    record_video_size=VIEWPORT,
                    locale="vi-VN",
                )
                page = context.new_page()
                video_start = time.monotonic()

                def install_subtle_cursor() -> None:
                    """Install only a minimal click-ripple indicator; zero captions or badges."""
                    page.evaluate(
                        """() => {
                        if (document.getElementById('demo-cursor-style')) return;
                        const style = document.createElement('style');
                        style.id = 'demo-cursor-style';
                        style.textContent = `
                            #demo-cursor {
                                position: fixed;
                                z-index: 2147483647;
                                left: -100px;
                                top: -100px;
                                width: 18px;
                                height: 18px;
                                border: 2px solid #ff4e9b;
                                border-radius: 50%;
                                background: rgba(255, 78, 155, 0.22);
                                pointer-events: none;
                                transform: translate(-50%, -50%);
                                transition: width .12s ease, height .12s ease, background .12s ease;
                                box-shadow: 0 0 10px rgba(255, 78, 155, 0.35);
                            }
                            #demo-cursor.down {
                                width: 30px;
                                height: 30px;
                                background: rgba(184, 146, 255, 0.45);
                                border-color: #9b6bff;
                            }
                        `;
                        document.head.appendChild(style);
                        const c = document.createElement('div');
                        c.id = 'demo-cursor';
                        document.body.appendChild(c);
                        addEventListener('pointermove', e => {
                            c.style.left = e.clientX + 'px';
                            c.style.top = e.clientY + 'px';
                        });
                        addEventListener('pointerdown', () => c.classList.add('down'));
                        addEventListener('pointerup', () => c.classList.remove('down'));
                    }"""
                    )

                # Navigate and wait until fully rendered before setting t = 0
                page.goto(url + "/", wait_until="networkidle")
                page.wait_for_function('document.querySelector("#theme-toggle") && document.querySelector("#try-vivi")')
                install_subtle_cursor()
                page.wait_for_timeout(350)  # Ensure fonts & first paint settle

                clean_start = time.monotonic()
                trim_start_seconds = round(clean_start - video_start, 3)

                def now_clean() -> float:
                    return round(time.monotonic() - clean_start, 3)

                def record_event(
                    action: str,
                    x: float,
                    y: float,
                    selector: str,
                    zoom_scale: float = 1.2,
                    duration_sec: float = 2.0,
                ) -> None:
                    events.append(
                        {
                            "time_sec": now_clean(),
                            "x": round(x, 1),
                            "y": round(y, 1),
                            "action": action,
                            "selector": selector,
                            "zoom_scale": zoom_scale,
                            "duration_sec": duration_sec,
                        }
                    )

                def begin_chapter(cid: str, title: str) -> dict:
                    if chapters and "end_sec" not in chapters[-1]:
                        chapters[-1]["end_sec"] = now_clean()
                    ch = {"id": cid, "title": title, "start_sec": now_clean()}
                    chapters.append(ch)
                    return ch

                def resolve_target(selector: str):
                    if selector.startswith("[data-va-tab="):
                        value = selector.split('"')[1]
                        index = {"accounts": 0, "personas": 1, "cost": 2}[value]
                        target = page.locator("sakuga-tabs button[role=tab]").nth(index)
                    else:
                        target = page.locator(selector).first
                    box = target.bounding_box()
                    if (not box or box["width"] == 0) and selector.startswith("#"):
                        target = page.locator(f'sakuga-button[data-for="{selector[1:]}"]').first
                        box = target.bounding_box()
                    if not box or box["width"] == 0:
                        raise RuntimeError(f"Could not find visible control: {selector}")
                    target.scroll_into_view_if_needed()
                    box = target.bounding_box()
                    return target, box

                def tap(
                    selector: str,
                    pause: float = 0.8,
                    zoom_scale: float | None = None,
                    zoom_duration: float = 2.2,
                ) -> tuple[float, float]:
                    _, box = resolve_target(selector)
                    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
                    page.mouse.move(x, y, steps=14)
                    page.wait_for_timeout(160)
                    if zoom_scale:
                        record_event("click", x, y, selector, zoom_scale=zoom_scale, duration_sec=zoom_duration)
                    page.mouse.click(x, y)
                    page.wait_for_timeout(round(pause * 1000))
                    return x, y

                # =========================================================
                # Chapter 1: Landing Page & Vivi Preview
                # =========================================================
                begin_chapter("landing_intro", "Mở đầu · Landing Page & Trợ lý Vivi")
                page.wait_for_timeout(1800)
                tap("#try-vivi", pause=1.6, zoom_scale=1.22, zoom_duration=3.2)
                tap("#try-vivi", pause=1.8)

                # =========================================================
                # Chapter 2: Landing Theme Toggle & Enter Studio
                # =========================================================
                begin_chapter("landing_theme", "Chuyển giao diện Sáng / Tối & Mở Studio")
                tap("#theme-toggle", pause=2.0)
                tap("#theme-toggle", pause=1.2)
                tap("#nav-open-studio", pause=0.5)
                try:
                    page.wait_for_url("**/studio", timeout=4000)
                except Exception:
                    page.goto(url + "/studio", wait_until="networkidle")
                page.wait_for_function('window.appReady && document.querySelector("#theme-toggle") && window.SakugaFX')
                install_subtle_cursor()
                page.evaluate("ThemeManager.set('light')")
                page.wait_for_timeout(1400)

                # =========================================================
                # Chapter 3: Studio & Vivi Avatar Interaction (Click + Drag)
                # =========================================================
                begin_chapter("studio_vivi", "Không gian Studio & Tương tác avatar Vivi")
                avatar = page.locator(".vivi-companion-av").first
                box = avatar.bounding_box()
                if not box:
                    raise RuntimeError("Vivi companion avatar is not visible")
                cx, cy = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
                record_event("click", cx, cy, ".vivi-companion-av", zoom_scale=1.32, duration_sec=5.5)
                page.mouse.move(cx, cy, steps=14)
                for _ in range(3):
                    page.mouse.click(cx, cy)
                    page.wait_for_timeout(520)

                # Horizontal drag to flip Vivi and trigger pop chat
                box = avatar.bounding_box()
                sx, sy = box["x"] + box["width"] * 0.78, box["y"] + box["height"] / 2
                ex = box["x"] + box["width"] * 0.12
                record_event("drag", cx, cy, ".vivi-companion-av", zoom_scale=1.30, duration_sec=2.6)
                page.mouse.move(sx, sy, steps=8)
                page.mouse.down()
                page.mouse.move(ex, sy, steps=20)
                page.mouse.up()
                page.wait_for_timeout(1800)

                tap("#hero-replay", pause=0.6)
                tap("#hero-stop", pause=0.6)
                tap("#hero-replay", pause=1.2)

                # =========================================================
                # Chapter 4: Midnight Dark Theme & Language Switch (EN -> VI)
                # =========================================================
                begin_chapter("studio_theme_lang", "Chế độ Midnight tối & Đổi ngôn ngữ EN / VI")
                tap("#theme-toggle", pause=2.1)
                tap("#theme-toggle", pause=1.6)
                tap('.lang-switch button[data-lang="en"]', pause=2.0)
                tap('.lang-switch button[data-lang="vi"]', pause=1.8)

                # =========================================================
                # Chapter 5: Inference Params & AI Chat Streaming
                # =========================================================
                begin_chapter("chat_streaming", "Tham số suy luận & Chat streaming với AI")
                tap("#chat-controls details:first-of-type > summary", pause=0.9, zoom_scale=1.18, zoom_duration=2.4)
                slider = page.locator('sakuga-slider[data-bind="chat.params.temperature"]')
                sbox = slider.bounding_box()
                if sbox:
                    tx = sbox["x"] + sbox["width"] * 0.62
                    ty = sbox["y"] + sbox["height"] / 2
                    page.mouse.move(tx, ty, steps=14)
                    page.mouse.click(tx, ty)
                    page.wait_for_timeout(700)
                tap("#chat-controls details:nth-of-type(2) > summary", pause=0.9)
                page.locator("#chat-draft").fill("Giới thiệu nhanh những điểm nổi bật của Ume Studio v0.1.0 nhé!")
                page.wait_for_timeout(600)
                tap("#chat-send", pause=0.3, zoom_scale=1.22, zoom_duration=4.5)
                page.wait_for_function("AppState.chat.streaming === false", timeout=15000)
                page.wait_for_timeout(2000)

                # Capture a crisp hero screenshot of Studio with completed chat + Vivi for thumbnail
                page.screenshot(path=str(OUT / "studio_hero_capture.png"))

                # =========================================================
                # Chapter 6: Virtual Audience Dry-Run
                # =========================================================
                begin_chapter("virtual_audience", "Virtual Audience · Khán giả ảo & Dry-run")
                tap("#sidebar-advanced > summary", pause=0.6)
                tap('[data-workspace="virtual-audience"]', pause=1.8)
                tap('[data-va-tab="personas"]', pause=1.0)
                tap('[data-va-tab="cost"]', pause=1.0)
                tap('[data-va-tab="accounts"]', pause=0.9)
                tap("#va-start", pause=1.5, zoom_scale=1.22, zoom_duration=4.0)
                page.locator('sakuga-input[data-bind="va.cue"] input').fill(
                    "Chuyển cảnh sang phần hỏi đáp cùng khán giả nhé!"
                )
                page.wait_for_timeout(500)
                tap("#cue-send", pause=1.2)
                tap("#va-pause", pause=1.1)
                tap("#va-pause", pause=1.1)
                tap("#va-stop", pause=1.4)

                # =========================================================
                # Chapter 7: Twitch Bot Offline Preview
                # =========================================================
                begin_chapter("twitch_bot", "Twitch Bot · Cấu hình & Xem trước Offline")
                tap('[data-workspace="twitch-v1"]', pause=1.8)
                tap("#tw-preview", pause=2.2, zoom_scale=1.20, zoom_duration=3.2)
                tap("#tw-refresh", pause=2.0)

                # Close final chapter
                if chapters and "end_sec" not in chapters[-1]:
                    chapters[-1]["end_sec"] = now_clean()

                clean_duration = now_clean()
                raw_duration = round(time.monotonic() - video_start, 3)

                video = page.video
                temp_video = Path(video.path())
                context.close()
                browser.close()

                target = OUT / "raw.webm"
                if target.exists():
                    target.unlink()
                temp_video.replace(target)

                for stale in OUT.glob("page@*.webm"):
                    stale.unlink()

                (OUT / "chapters.json").write_text(
                    json.dumps(chapters, ensure_ascii=False, indent=2), encoding="utf-8"
                )
                (OUT / "events.json").write_text(
                    json.dumps(events, ensure_ascii=False, indent=2), encoding="utf-8"
                )
                meta = {
                    "version": "v0.1.0",
                    "viewport": VIEWPORT,
                    "trim_start_seconds": trim_start_seconds,
                    "raw_duration_seconds": raw_duration,
                    "clean_duration_seconds": clean_duration,
                    "chapter_count": len(chapters),
                    "event_count": len(events),
                }
                (OUT / "recording_meta.json").write_text(
                    json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
                )
                print(
                    f"Recorded clean master: {target} "
                    f"(raw={raw_duration}s, trim_start={trim_start_seconds}s, clean={clean_duration}s)"
                )
        finally:
            proc.terminate()
            proc.wait(timeout=10)


if __name__ == "__main__":
    main()
