"""Record a reproducible, fully offline UI archive video.
All LLM, GPU, Twitch and worker actions are mocked by tests/migration_browser_app.py.
"""
from __future__ import annotations
from datetime import date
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
STAMP = date.today().isoformat()
OUT = ROOT / "artifacts" / "ui-archive" / STAMP
VIDEO_NAME = f"ume-studio-ui-{STAMP}.webm"
os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(ROOT / ".tools" / "browsers")
OUT.mkdir(parents=True, exist_ok=True)
with socket.socket() as sock:
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
url = f"http://127.0.0.1:{port}"
chapters: list[dict[str, str | float]] = []

with (OUT / "fixture-server.log").open("w", encoding="utf-8") as log:
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "migration_browser_app:app", "--app-dir", "tests",
         "--host", "127.0.0.1", "--port", str(port)],
        cwd=ROOT, stdout=log, stderr=log,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    try:
        for _ in range(150):
            try:
                if httpx.get(url + "/api/gpu/status", trust_env=False, timeout=1).status_code == 200:
                    break
            except httpx.TransportError:
                time.sleep(.1)
        else:
            raise RuntimeError(f"Offline fixture did not start; see {OUT / 'fixture-server.log'}")

        with sync_playwright() as p:
            browser = p.chromium.launch()
            context = browser.new_context(
                viewport={"width": 1440, "height": 1000},
                record_video_dir=str(OUT),
                record_video_size={"width": 1440, "height": 1000},
                locale="vi-VN",
            )
            page = context.new_page()
            start_time = time.monotonic()

            def install_overlay() -> None:
                page.evaluate("""() => {
              const style=document.createElement('style');
              style.textContent="#archive-cursor{position:fixed;z-index:2147483647;left:0;top:0;width:22px;height:22px;border:2px solid #ff4e9b;border-radius:50%;background:#ff4e9b44;pointer-events:none;transform:translate(-50%,-50%);transition:width .12s,height .12s,background .12s}#archive-cursor.down{width:34px;height:34px;background:#b892ff77}#archive-caption{position:fixed;z-index:2147483646;left:50%;bottom:24px;transform:translateX(-50%);max-width:88vw;padding:12px 22px;border:2px solid #3b235a;border-radius:4px;background:#faf6ebee;color:#3b235a;font:700 20px/1.35 sans-serif;text-align:center;box-shadow:4px 4px 0 #3b235a;pointer-events:none}#archive-badge{position:fixed;z-index:2147483646;top:12px;right:18px;padding:7px 12px;border:1px solid #3b235a;background:#faf6ebee;color:#3b235a;font:700 12px sans-serif;letter-spacing:.06em;pointer-events:none}";
              document.head.append(style);
              const c=document.createElement('div');c.id='archive-cursor';document.body.append(c);
              const cap=document.createElement('div');cap.id='archive-caption';document.body.append(cap);
              const badge=document.createElement('div');badge.id='archive-badge';badge.textContent='BẢN QUAY OFFLINE · BACKEND GIẢ LẬP';document.body.append(badge);
              addEventListener('pointermove',e=>{c.style.left=e.clientX+'px';c.style.top=e.clientY+'px'});
              addEventListener('pointerdown',()=>c.classList.add('down'));
              addEventListener('pointerup',()=>c.classList.remove('down'));
            }""")

            def caption(text: str, hold: float = 1.5) -> None:
                chapters.append({"time_seconds": round(time.monotonic() - start_time, 2), "title": text})
                page.locator("#archive-caption").evaluate("(e,t)=>e.textContent=t", text)
                page.wait_for_timeout(round(hold * 1000))

            def tap(selector: str, pause: float = .7) -> None:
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
                x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
                page.mouse.move(x, y, steps=12)
                page.wait_for_timeout(180)
                page.mouse.click(x, y)
                page.wait_for_timeout(round(pause * 1000))

            page.goto(url + "/", wait_until="networkidle")
            page.wait_for_function('document.querySelector("#theme-toggle") && document.querySelector("#try-vivi")')
            install_overlay()
            caption(f"Landing page · Ume Studio {STAMP}", 2)
            caption("Landing · Pastel sáng / Light", 1.2)
            tap("#try-vivi", 1.2)
            tap("#try-vivi", 1.2)
            caption("Landing · thử gọi Vivi để đổi mẫu hội thoại", 1)
            tap("#theme-toggle", 1)
            caption("Landing · Midnight tối / Dark", 1)
            tap("#theme-toggle", .8)
            caption("Landing · mở Studio", 1)
            tap("#nav-open-studio", .4)
            try:
                page.wait_for_url("**/studio", timeout=4000)
            except Exception:
                page.goto(url + "/studio", wait_until="networkidle")
            page.wait_for_function('window.appReady && document.querySelector("#theme-toggle") && window.SakugaFX')
            install_overlay()
            page.evaluate("ThemeManager.set('light')")
            page.wait_for_timeout(500)

            caption(f"Ume Studio · giao diện lưu trữ {STAMP}", 2)
            caption("AI Chatbot · Pastel sáng / Light", 1.3)
            caption("Chạm Vivi · bong bóng phản hồi", 1)
            avatar = page.locator(".vivi-companion-av").first
            box = avatar.bounding_box()
            if not box:
                raise RuntimeError("Vivi companion avatar is not visible")
            cx, cy = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
            for _ in range(3):
                page.mouse.click(cx, cy)
                page.wait_for_timeout(450)
            caption("Kéo Vivi ngang · lật avatar và hiện pop chat", 1)
            box = avatar.bounding_box()
            sx, sy = box["x"] + box["width"] * .78, box["y"] + box["height"] / 2
            ex = box["x"] + box["width"] * .12
            page.mouse.move(sx, sy, steps=8)
            page.mouse.down()
            page.mouse.move(ex, sy, steps=18)
            page.mouse.up()
            page.wait_for_timeout(1300)
            tap("#hero-replay", .4)
            tap("#hero-stop", .5)
            tap("#hero-replay", .5)
            tap("#theme-toggle", 1)
            caption("Chuyển sang Midnight tối / Dark", 1)
            tap("#theme-toggle", 1)
            caption("Đổi ngôn ngữ giao diện · EN rồi trở về VI", 1)
            tap('.lang-switch button[data-lang="en"]', .8)
            tap('.lang-switch button[data-lang="vi"]', .8)
            caption("Tham số suy luận và system prompt", 1)
            tap("#chat-controls details:first-of-type > summary", .6)
            slider = page.locator('sakuga-slider[data-bind="chat.params.temperature"]')
            box = slider.bounding_box()
            if box:
                page.mouse.move(box["x"] + box["width"] * .62, box["y"] + box["height"] / 2, steps=14)
                page.mouse.click(box["x"] + box["width"] * .62, box["y"] + box["height"] / 2)
            tap("#chat-controls details:nth-of-type(2) > summary", .6)
            page.locator("#chat-draft").fill("Giới thiệu ngắn về Ume Studio nhé.")
            caption("Gửi tin nhắn · xem phản hồi streaming minh họa", 1)
            tap("#chat-send", .2)
            page.wait_for_function("AppState.chat.streaming === false", timeout=15000)
            page.wait_for_timeout(1200)

            caption("Virtual Audience · điều khiển phiên dry-run", 1.4)
            tap("#sidebar-advanced > summary", .3)
            tap('[data-workspace="virtual-audience"]', 1.2)
            tap('[data-va-tab="personas"]', .5)
            tap('[data-va-tab="cost"]', .5)
            tap('[data-va-tab="accounts"]', .5)
            tap("#va-start", 1.1)
            page.locator('sakuga-input[data-bind="va.cue"] input').fill("Demo offline: chuyển cảnh và thử nút điều khiển.")
            tap("#cue-send", .7)
            tap("#va-pause", .7)
            tap("#va-pause", .7)
            tap("#va-stop", 1)

            caption("Twitch Bot · cấu hình và offline preview", 1.4)
            tap('[data-workspace="twitch-v1"]', 1.2)
            tap("#tw-preview", 1.4)
            tap("#tw-refresh", 1)
            caption("Lưu lại trạng thái giao diện hiện hành", 2)

            video = page.video
            temp_video = Path(video.path())
            context.close()
            browser.close()
            target = OUT / VIDEO_NAME
            if target.exists():
                target.unlink()
            temp_video.replace(target)
            duration = round(time.monotonic() - start_time, 2)
            (OUT / "chapters.json").write_text(json.dumps(chapters, ensure_ascii=False, indent=2), encoding="utf-8")
            (OUT / "README.md").write_text(
                f"# Ume Studio UI archive — {STAMP}\n\n"
                f"Video: [{VIDEO_NAME}]({VIDEO_NAME}) ({duration} giây, 1440×1000, WebM).\n\n"
                "Được ghi từ tests/migration_browser_app.py, không kết nối dịch vụ thật. "
                "LLM trả lời, GPU health, Twitch preview và worker là fixture/mock; "
                "không có OAuth, chat công khai, GPU hay dữ liệu tài khoản thật.\n\n"
                "Video minh họa landing page, Light/Dark ở landing và Studio, Vivi preview, "
                "avatar click/flip và pop chat, ngôn ngữ, hero, tham số và system prompt, "
                "chat streaming giả lập, Virtual Audience dry-run, Twitch offline preview.\n\n"
                "Mốc thời gian nằm trong chapters.json. Có thể tạo lại bằng "
                ".venv-fastapi/Scripts/python.exe scripts/record_ui_archive.py.\n",
                encoding="utf-8",
            )
            for stale_capture in OUT.glob("page@*.webm"):
                stale_capture.unlink()
            print(f"Recorded {target} ({duration}s)")
    finally:
        proc.terminate()
        proc.wait(timeout=10)







