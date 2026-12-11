"""Chromium QA against a mock-only Streamlit process; no Modal calls."""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
from urllib.request import urlopen
from playwright.sync_api import sync_playwright
ROOT = Path(__file__).resolve().parents[1]
os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(ROOT / ".tools/browsers")
shots = ROOT / "artifacts/screenshots"
shots.mkdir(parents=True, exist_ok=True)
with socket.socket() as sock:
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
url = f"http://127.0.0.1:{port}"
log_path = ROOT / "artifacts/logs/UI_BROWSER_SERVER.log"
log_path.parent.mkdir(parents=True, exist_ok=True)
errors = []
requests = []
checks = {}
with log_path.open("w", encoding="utf-8") as log:
    proc = subprocess.Popen([sys.executable, "-m", "streamlit", "run", "tests/browser_app.py", "--server.address=127.0.0.1", f"--server.port={port}", "--server.headless=true", "--browser.gatherUsageStats=false"], cwd=ROOT, stdout=log, stderr=log)
    try:
        for _ in range(60):
            try:
                if urlopen(url + "/_stcore/health", timeout=1).status == 200:
                    break
            except OSError:
                time.sleep(.25)
        else:
            raise AssertionError("Local test server did not start")
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page(viewport={"width":1440,"height":1000}, device_scale_factor=1)
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("request", lambda r: requests.append(r.url))
            page.goto(url)
            page.get_by_text("Bắt đầu từ một câu hỏi.", exact=False).wait_for()
            frame = page.frame_locator('iframe[title="Gemma Terminal Studio"]')
            frame.locator('html[data-motion="animated"]').wait_for()
            page.wait_for_timeout(1800)
            assert frame.locator("h1").inner_text().startswith("Ý tưởng")
            assert frame.locator("h1").evaluate("e => getComputedStyle(e).opacity") == "1"
            assert not page.get_by_test_id("stException").count()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            brand=page.locator('.brand').bounding_box()
            collapse=page.get_by_test_id('stSidebarCollapseButton').bounding_box()
            assert abs((brand['y']+brand['height']/2)-(collapse['y']+collapse['height']/2)) <= 4
            assert page.locator('iframe[title="Gemma Terminal Studio"]').bounding_box()['y'] <= 24
            assert not page.get_by_test_id('stAppDeployButton').is_visible()
            checks['compact_top_and_sidebar_brand_alignment'] = True
            rain=frame.locator('.rain')
            before=rain.evaluate('e=>getComputedStyle(e).transform')
            page.wait_for_timeout(200)
            assert before != rain.evaluate('e=>getComputedStyle(e).transform')
            assert 'data:image/svg+xml' in rain.evaluate('e=>getComputedStyle(e).backgroundImage')
            checks['matrix_rain_animated_locally'] = True
            page.get_by_role('button', name='Collapse sidebar', exact=True).click()
            page.wait_for_timeout(350)
            expand=page.get_by_role('button', name='Expand sidebar', exact=True)
            expand.wait_for(state='visible')
            expand.click()
            page.wait_for_timeout(350)
            checks['sidebar_collapse_and_reopen'] = True
            # Use computed foreground/background, not theme-token assumptions.
            def contrast(locator, pseudo=None):
                return locator.evaluate("""(el,pseudo)=>{
                    const rgb=s=>(s.match(/[\\d.]+/g)||[]).map(Number);
                    let fg=rgb(getComputedStyle(el,pseudo).color), bg=[10,14,16];
                    let stack=[],node=el;
                    while(node){stack.unshift(rgb(getComputedStyle(node).backgroundColor));node=node.parentElement;}
                    for(const c of stack){let a=c.length>3?c[3]:1;if(c.length>=3)bg=bg.map((v,i)=>c[i]*a+v*(1-a));}
                    let alpha=fg.length>3?fg[3]:1;node=el;
                    while(node){alpha*=Number(getComputedStyle(node).opacity);node=node.parentElement;}
                    fg=fg.slice(0,3).map((v,i)=>v*alpha+bg[i]*(1-alpha));
                    const lum=c=>c.slice(0,3).map(v=>{v/=255;return v<=.04045?v/12.92:((v+.055)/1.055)**2.4}).reduce((s,v,i)=>s+v*[.2126,.7152,.0722][i],0);
                    let a=lum(fg),b=lum(bg);return (Math.max(a,b)+.05)/(Math.min(a,b)+.05);
                }""", pseudo)
            samples = [page.locator("p.intro"), page.get_by_test_id("stCaptionContainer").first.locator("p"),
                       page.get_by_test_id("stExpander").first.locator("summary p")]
            ratios = [contrast(el) for el in samples]
            ratios.extend(contrast(el) for el in page.locator('[data-testid="stCaptionContainer"] p').all() if el.is_visible())
            ratios.append(contrast(page.get_by_test_id("stChatInput").locator("textarea"), "::placeholder"))
            assert min(ratios) >= 4.5, ratios
            checks["body_caption_expander_placeholder_contrast_4_5"] = True
            page.get_by_text("Tham số suy luận", exact=True).click()
            assert contrast(page.get_by_test_id("stSlider").first.locator("label p")) >= 4.5
            page.get_by_text("Tham số suy luận", exact=True).click()
            checks["slider_label_contrast_4_5"] = True
            frame.get_by_role("button", name="Tạm dừng hiệu ứng", exact=True).click()
            a = frame.locator(".inner").evaluate("e=>getComputedStyle(e).transform")
            page.wait_for_timeout(250)
            assert a == frame.locator(".inner").evaluate("e=>getComputedStyle(e).transform")
            frozen=rain.evaluate('e=>getComputedStyle(e).transform')
            page.wait_for_timeout(150)
            assert frozen == rain.evaluate('e=>getComputedStyle(e).transform')
            frame.get_by_role("button", name="Tiếp tục hiệu ứng", exact=True).click()
            page.wait_for_timeout(150)
            assert a != frame.locator(".inner").evaluate("e=>getComputedStyle(e).transform")
            checks["animation_pause_resume"] = True
            frame.get_by_role("button", name="◇ Phân tích", exact=True).click()
            frame.locator("#mode-copy").filter(has_text="Phân tích. Kết nối. Làm rõ.").wait_for()
            assert frame.get_by_role("button", name="◇ Phân tích", exact=True).get_attribute("aria-pressed") == "true"
            page.wait_for_timeout(450)
            checks["interactive_mode_transition"] = True
            page.screenshot(path=str(shots / "desktop.png"), full_page=True)
            checks["desktop_gsap_and_layout"] = True
            page.get_by_role("button", name="Viết & review code", exact=False).click()
            page.get_by_label("Soạn từ gợi ý").wait_for()
            page.get_by_role("button", name="Gửi tin nhắn", exact=True).click()
            page.get_by_test_id("stChatMessage").filter(has_text="giả lập").wait_for()
            page.wait_for_timeout(500)
            assert contrast(page.get_by_test_id("stChatMessage").filter(has_text="giả lập").locator("p").first) >= 4.5
            checks["chat_text_contrast_4_5"] = True
            page.screenshot(path=str(shots / "desktop-chat.png"), full_page=True)
            checks["browser_mock_chat"] = True
            page.get_by_role("button", name="Kiểm tra / Đánh thức GPU").click()
            page.get_by_text("Endpoint mock: HTTP 404.", exact=False).wait_for()
            checks["browser_mock_health_error"] = True
            page.get_by_text('Mưa mã Matrix',exact=True).click()
            assert not page.get_by_role('switch',name='Mưa mã Matrix').is_checked()
            frame.locator('.hero[data-rain="false"]').wait_for()
            assert frame.locator('.rain').evaluate('e=>getComputedStyle(e).display') == 'none'
            assert page.locator('.stApp').evaluate('e=>getComputedStyle(e,"::before").animationPlayState') == 'paused'
            checks['matrix_toggle_disables_both_layers'] = True
            mobile = browser.new_context(viewport={"width":390,"height":844}, is_mobile=True, has_touch=True, reduced_motion="reduce")
            m = mobile.new_page()
            m.on("pageerror", lambda e: errors.append(str(e)))
            m.on("request", lambda r: requests.append(r.url))
            m.goto(url)
            m.get_by_text("Bắt đầu từ một câu hỏi.", exact=False).wait_for()
            mf = m.frame_locator('iframe[title="Gemma Terminal Studio"]')
            mf.locator('html[data-motion="reduced"]').wait_for()
            # Collapse the initially expanded sidebar if it overlays the workspace.
            close = m.get_by_test_id("stSidebarCollapseButton").get_by_role("button")
            if close.count() and close.is_visible():
                close.click()
                m.wait_for_timeout(350)
            m.evaluate("() => { window.scrollTo(0,0); document.querySelectorAll(\".stMain, [data-testid=stAppViewContainer]\").forEach(e=>e.scrollTop=0); }")
            m.wait_for_timeout(100)
            assert m.evaluate("document.documentElement.scrollWidth <= innerWidth")
            assert mf.locator("body").evaluate("e => e.scrollWidth <= innerWidth")
            assert mf.locator("h1").evaluate("e => getComputedStyle(e).opacity") == "1"
            assert 45 <= m.locator('iframe[title="Gemma Terminal Studio"]').bounding_box()['y'] <= 80
            mobile_expand=m.get_by_role('button', name='Expand sidebar', exact=True)
            assert mobile_expand.is_visible()
            bounds=mobile_expand.bounding_box()
            assert 8 <= bounds['y'] <= 20 and bounds['y']+bounds['height'] <= 48
            mobile_expand.click()
            m.wait_for_timeout(350)
            m.get_by_role('button',name='Collapse sidebar',exact=True).click()
            m.wait_for_timeout(350)
            checks['mobile_expand_button_not_clipped_and_clickable'] = True
            assert m.locator('.stApp').evaluate('e=>getComputedStyle(e,"::before").display') == 'none'
            assert mf.locator('.rain').evaluate('e=>getComputedStyle(e).display') == 'none' 
            assert mf.get_by_role("button", name="Hiệu ứng đã tắt theo cài đặt giảm chuyển động").is_disabled()
            mf.get_by_role("button", name="✳ Sáng tạo", exact=True).click()
            assert mf.locator("#mobile-mode").inner_text() == "Khám phá. Viết. Tạo khác biệt."
            assert mf.locator(".inner").evaluate("e=>gsap.getTweensOf(e).length") == 0
            assert mf.locator(".hero").evaluate("e=>e.scrollHeight <= e.clientHeight")
            assert contrast(m.locator("p.intro")) >= 4.5
            checks["reduced_motion_no_loops_and_mode_usable"] = True
            m.screenshot(path=str(shots / "mobile-reduced-motion.png"), full_page=True)
            checks["mobile_390_no_overflow_and_reduced_motion"] = True
            page.get_by_text('Twitch Bot',exact=True).click()
            page.get_by_role('heading',name='Trợ lý trên kênh Twitch',exact=True).wait_for()
            page.get_by_text('3 / Thử luồng gọi bot offline',exact=True).click()
            page.get_by_role('button',name='Xem preview offline',exact=True).click()
            page.get_by_text('[DRY-RUN] Đã nhận câu hỏi:',exact=False).wait_for()
            assert not page.get_by_test_id('stException').count()
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            page.locator('.stMain').evaluate('e=>e.scrollTop=0')
            page.screenshot(path=str(shots/'twitch-desktop.png'),full_page=True)
            page.get_by_role('button',name='Bắt đầu bot',exact=True).scroll_into_view_if_needed()
            page.screenshot(path=str(shots/'twitch-controls.png'),full_page=True)
            checks['twitch_panel_preview_and_layout']=True
            m.get_by_role('button', name='Expand sidebar', exact=True).click()
            m.get_by_text('Twitch Bot',exact=True).click()
            m.get_by_role('heading',name='Trợ lý trên kênh Twitch',exact=True).wait_for()
            mobile_close=m.get_by_role('button',name='Collapse sidebar',exact=True)
            if mobile_close.is_visible():
                mobile_close.click()
            m.get_by_text('3 / Thử luồng gọi bot offline',exact=True).click()
            m.get_by_role('button',name='Xem preview offline',exact=True).click()
            m.get_by_text('[DRY-RUN] Đã nhận câu hỏi:',exact=False).wait_for()
            assert not m.get_by_test_id('stException').count()
            assert m.evaluate('document.documentElement.scrollWidth <= innerWidth')
            m.locator('.stMain').evaluate('e=>e.scrollTop=0')
            m.screenshot(path=str(shots/'twitch-mobile.png'),full_page=True)
            checks['twitch_mobile_390_preview_without_overflow']=True
            browser.close()
        assert not errors, errors
        assert not [r for r in requests if "modal.run" in r or "cdn.jsdelivr.net" in r]
        checks["no_browser_errors_or_modal_cdn_requests"] = True
        target = ROOT / "artifacts/checks/UI_BROWSER_CHECKS.json"
        target.write_text(json.dumps({"mode":"offline_mock", "checks": checks, "errors": errors, "contrast_ratios": [round(r,2) for r in ratios]}, indent=2), encoding="utf-8")
        print(json.dumps(checks))
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
