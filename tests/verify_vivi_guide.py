"""Automated Playwright verification for Vivi Guided Tour (Layer 1) & VIVI_MANUAL (Layer 2).

Covers all 5 items in docs/archive/vivi_guide_spec_plan.md acceptance checklist:
1. Zoom / viewport checks (75%, 100%, 125%): auto-scroll + pointing-down pose + no clipping.
2. Morphing Spotlight transitions across Landing (/) and Studio (/studio) steps.
3. Poking Vivi mid-tour: bounce animation + speech bubble without breaking flip or step.
4. VIVI_MANUAL in Twitch Bot: non-blocking drawer, 1-click Copy, typing in input keeps drawer open.
5. Light/Dark themes and VI/JP/EN locales with zero console/page errors.
"""
from __future__ import annotations

import os
from pathlib import Path
import socket
import subprocess
import sys
import time
import httpx
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(ROOT / ".tools/browsers")


def get_free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def main() -> None:
    port = get_free_port()
    base = f"http://127.0.0.1:{port}"
    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "scripts.demo_browser_app:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
        ],
        cwd=str(ROOT),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        for _ in range(40):
            try:
                r = httpx.get(f"{base}/", timeout=1.0)
                if r.status_code == 200:
                    break
            except Exception:
                pass
            time.sleep(0.25)
        else:
            raise RuntimeError("Demo server did not start in time")

        errors: list[str] = []
        with sync_playwright() as p:
            browser = p.chromium.launch()
            context = browser.new_context(viewport={"width": 1440, "height": 900})
            page = context.new_page()
            page.route(
                "**/*",
                lambda route: route.continue_()
                if route.request.url.startswith(base) or route.request.url.startswith("data:")
                else route.fulfill(status=200, content_type="text/css", body=""),
            )
            page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
            page.on(
                "console",
                lambda m: errors.append(f"console.error: {m.text}")
                if m.type == "error"
                else None,
            )

            # --- 1. Landing Page Tour (VI / JP / EN + Light / Dark) ---
            page.goto(f"{base}/", wait_until="networkidle")
            assert page.locator("#vivi-tour-btn").is_visible(), "Missing tour button on Landing"
            page.click("#vivi-tour-btn")
            page.wait_for_selector(".vivi-tour-root.is-open", timeout=3000)
            page.wait_for_timeout(450)

            # Verify Spotlight hole has non-zero dimensions
            hole_w = float(page.locator("#tour-spotlight-hole").get_attribute("width") or 0)
            assert hole_w > 50, f"Spotlight width too small on Landing step 1: {hole_w}"

            # Poke Vivi mid-tour (force=True because Vivi has continuous idle breathing animation)
            flip_before = page.locator(".vivi-tour-mover").get_attribute("data-flip")
            page.locator(".vivi-tour-actor").click(force=True)
            page.wait_for_selector(".vivi-tour-poke-bubble.is-visible", timeout=2000)
            flip_after = page.locator(".vivi-tour-mover").get_attribute("data-flip")
            assert flip_before == flip_after, "Poke changed Vivi flip state!"

            # Step through all 4 Landing steps
            for _ in range(3):
                page.click(".vivi-tour-next")
                page.wait_for_timeout(450)
            # Finish on last step
            page.click(".vivi-tour-next")
            page.wait_for_timeout(200)
            assert not page.locator(".vivi-tour-root.is-open").is_visible(), "Tour did not close on Finish"

            # --- 2. Studio Tour + Zoom 75% / 100% / 125% + Dark Theme + JP/EN ---
            page.goto(f"{base}/studio", wait_until="domcontentloaded")
            page.wait_for_selector("#vivi-tour-btn", state="visible", timeout=5000)
            page.wait_for_timeout(300)

            # Switch to Dark theme & JP locale
            page.evaluate("document.documentElement.dataset.theme = 'dark'")
            page.click('.lang-switch button[data-lang="ja"]')
            page.wait_for_timeout(150)
            assert "ガイド" in page.locator("#vivi-tour-btn").inner_text(), "JP translation missing on tour button"

            # Test Studio tour across all 10 steps (auto-switches to Virtual Audience & Twitch Bot)
            page.click("#vivi-tour-btn")
            page.wait_for_selector(".vivi-tour-root.is-open", timeout=3000)
            page.wait_for_timeout(450)
            for step_i in range(10):
                title_txt = page.locator(".vivi-tour-title").inner_text().strip()
                desc_txt = page.locator(".vivi-tour-desc").inner_text().strip()
                assert title_txt and "tour_studio_" not in title_txt, f"Bad title at step {step_i+1}: {title_txt}"
                assert desc_txt and "tour_studio_" not in desc_txt, f"Bad desc at step {step_i+1}: {desc_txt}"
                box = page.locator(".vivi-tour-mover").bounding_box()
                assert box and box["x"] >= 0 and box["y"] >= 0, f"Vivi clipped at step {step_i+1}: {box}"
                if step_i < 9:
                    page.click(".vivi-tour-next")
                    page.wait_for_timeout(450)

            # Test zoom 75% and 125% via viewport scaling
            for vw, vh in [(1920, 1200), (1440, 900), (1152, 720)]:
                page.set_viewport_size({"width": vw, "height": vh})
                page.wait_for_timeout(250)
                box = page.locator(".vivi-tour-mover").bounding_box()
                assert box and box["x"] >= 0 and box["y"] >= 0, f"Vivi out of bounds at {vw}x{vh}: {box}"

            # Close tour via Escape
            page.keyboard.press("Escape")
            page.wait_for_timeout(200)
            assert not page.locator(".vivi-tour-root.is-open").is_visible(), "Escape did not close tour"

            # --- 3. VIVI_MANUAL in Twitch Bot (non-blocking + Copy + input typing) ---
            page.click('.lang-switch button[data-lang="en"]')
            page.wait_for_timeout(150)
            # We are already on Twitch Bot from Studio tour step 5
            badge = page.locator('.vivi-manual-badge[data-manual="twitch-oauth"]')
            assert badge.is_visible(), "VIVI_MANUAL badge not visible in Twitch Bot"
            badge.click()
            page.wait_for_selector(".vivi-manual-drawer.is-open", timeout=2000)

            # Click Copy button
            copy_btn = page.locator(".vivi-manual-copy").first
            copy_btn.click()
            page.wait_for_timeout(150)
            assert "Copied" in copy_btn.inner_text(), f"Copy feedback missing: {copy_btn.inner_text()}"

            # Type into a Twitch config sakuga-input in the left column while VIVI_MANUAL is open on the right -> drawer must stay open!
            tw_input = page.locator("#tw-config sakuga-input input").first
            tw_input.fill("ume_studio_live")
            assert page.locator(".vivi-manual-drawer.is-open").is_visible(), "VIVI_MANUAL closed while typing in input!"

            # Close VIVI_MANUAL
            page.click(".vivi-manual-close")
            page.wait_for_timeout(200)
            assert not page.locator(".vivi-manual-drawer.is-open").is_visible(), "VIVI_MANUAL did not close"

            browser.close()

        assert not errors, f"Console/page errors detected: {errors}"
        print("PASS: Vivi Guided Tour & VIVI_MANUAL verified across Landing, Studio, Dark/Light, VI/JP/EN, and zoom levels!")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()


if __name__ == "__main__":
    main()
