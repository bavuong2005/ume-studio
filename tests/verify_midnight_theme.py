"""Browser regression for the single Sakuga light/dark interface."""
from pathlib import Path
import os, socket, subprocess, sys, time
import httpx
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
os.environ['PLAYWRIGHT_BROWSERS_PATH']=str(ROOT/'.tools/browsers')
OUT=ROOT/'artifacts/midnight-theme';OUT.mkdir(parents=True,exist_ok=True)
with socket.socket() as sock:
    sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
url=f'http://127.0.0.1:{port}'
errors=[]
with (OUT/'server.log').open('w') as log:
    proc=subprocess.Popen([sys.executable,'-m','uvicorn','migration_browser_app:app','--app-dir','tests','--host','127.0.0.1','--port',str(port)],cwd=ROOT,stdout=log,stderr=log,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    try:
        for _ in range(100):
            try:
                if httpx.get(url+'/api/gpu/status',trust_env=False).status_code==200:break
            except httpx.TransportError:pass
            time.sleep(.1)
        with sync_playwright() as p:
            browser=p.chromium.launch()
            page=browser.new_page(viewport={'width':1440,'height':1000})
            page.on('pageerror',lambda e:errors.append(str(e)))
            page.add_init_script("localStorage.setItem('ui_theme','hacker')")
            page.goto(url);page.wait_for_function('window.appReady && window.SakugaUI?.radio && window.SakugaFX')
            assert page.locator('html').get_attribute('data-theme')=='light'
            assert page.evaluate("localStorage.getItem('ui_theme')")=='light'
            assert page.locator('#theme-switch').inner_text().replace('\n',' ').strip().startswith('SÁNG')
            assert page.locator('#theme-switch').inner_text().replace('\n',' ').strip().endswith('TỐI')
            assert page.locator('.app-brand').evaluate('(e)=>getComputedStyle(e).fontSize')=='18px'
            assert page.locator('.app-icon').evaluate('(e)=>getComputedStyle(e).width')=='28px'
            assert page.evaluate("typeof window.gsap")=='undefined'
            assert page.locator('#matrix-canvas').count()==0
            assert page.locator('#pastel-bg-canvas').count()==1
            assert page.locator('#theme-toggle').count()==1
            assert page.locator('#pastel-bg-toggle').count()==1
            assert page.locator('sakuga-radio').count()==1 and page.locator('sakuga-tabs').count()==1
            assert page.locator('#chat-draft').count()==1
            assert page.locator('[data-bind="chat.system_prompt"]').count()==1
            assert page.locator('sakuga-slider').count()>=4
            assert page.locator('link[src*="gsap"],script[src*="gsap"],script[src*="motion-hacker"]').count()==0

            def set_theme(theme):
                page.evaluate('(theme)=>ThemeManager.set(theme)',theme)
                assert page.locator('html').get_attribute('data-theme')==theme
                assert page.evaluate("localStorage.getItem('ui_theme')")==theme
            def workspace(name):
                page.evaluate('(name)=>document.querySelector(`[data-workspace="${name}"]`).click()',name)
                assert page.locator('#'+name).is_visible()

            for theme in ['light','dark']:
                set_theme(theme)
                if theme=='dark':
                    assert page.locator('html').evaluate('(e)=>getComputedStyle(e).getPropertyValue("--bg-window").trim()')=='#2A2044'
                    assert page.locator('html').evaluate('(e)=>getComputedStyle(e).getPropertyValue("--ink-border").trim()')=='#E2D4FF'
                    assert page.locator('.hero').evaluate('(e)=>getComputedStyle(e).backgroundColor')=='rgb(42, 32, 68)'
                    assert page.locator('.hero h1').evaluate('(e)=>getComputedStyle(e).color')=='rgb(250, 246, 235)'
                    assert page.locator('.os-titlebar').first.evaluate('(e)=>getComputedStyle(e).backgroundColor')=='rgb(199, 168, 255)'
                    assert page.locator('summary').first.evaluate('(e)=>getComputedStyle(e).backgroundColor')=='rgb(199, 168, 255)'
                    assert page.locator('.hero').evaluate('(e)=>getComputedStyle(e).boxShadow')=='rgb(120, 89, 184) 5px 5px 0px 0px'
                for name in ['chatbot','virtual-audience','twitch-v1']:
                    workspace(name)
                    assert page.locator('.control-source:visible').count()==0
                    assert page.locator('sakuga-button:visible').count()>0
                    assert page.evaluate('SakugaFX.paused') is False
                    page.locator('sakuga-button').first.evaluate('(e)=>e.shadowRoot.querySelector(".btn").click()')
                    page.wait_for_timeout(100)
                    page.screenshot(path=str(OUT/f'{theme}-{name}.png'))
                workspace('chatbot')
                canvas=page.locator('#pastel-bg-canvas')
                before=int(canvas.get_attribute('data-frames') or 0)
                set_theme('dark' if theme=='light' else 'light')
                page.wait_for_timeout(120)
                after=int(canvas.get_attribute('data-frames') or 0)
                assert after>before+2, 'skyline animation paused during a theme change'
                canvas.locator('..')
                page.locator('#pastel-bg-toggle').evaluate('(e)=>e.shadowRoot.querySelector(".tog").click()')
                assert page.evaluate("localStorage.getItem('pastel_skyline_enabled')")=='false'
                stopped=int(canvas.get_attribute('data-frames') or 0);page.wait_for_timeout(100)
                assert int(canvas.get_attribute('data-frames') or 0)==stopped
                page.locator('#pastel-bg-toggle').evaluate('(e)=>e.shadowRoot.querySelector(".tog").click()')
                page.wait_for_timeout(100)
                assert int(canvas.get_attribute('data-frames') or 0)>stopped
            assert not errors,errors
            print('PASS: migration from old theme, light/dark toggle tokens, brand sizing, single Sakuga controls, three workspaces, skyline continuity and saved power toggle; no browser exceptions.')
            browser.close()
    finally:
        proc.terminate();proc.wait(timeout=10)
