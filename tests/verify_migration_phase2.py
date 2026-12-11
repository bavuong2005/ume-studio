"""Real Chromium + FastAPI with fake external services, no GPU/Twitch calls."""
from pathlib import Path
import json,os,socket,subprocess,sys,time
import httpx
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
os.environ['PLAYWRIGHT_BROWSERS_PATH']=str(ROOT/'.tools/browsers')
with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
url=f'http://127.0.0.1:{port}'
errors=[];checks=[]
out=ROOT/'artifacts/migration-phase2';out.mkdir(parents=True,exist_ok=True)
with (out/'server.log').open('w',encoding='utf-8') as log:
    process=subprocess.Popen([sys.executable,'-m','uvicorn','migration_browser_app:app','--app-dir','tests','--host','127.0.0.1','--port',str(port)],cwd=ROOT,stdout=log,stderr=log,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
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
            page.on('console',lambda m:errors.append(m.text) if m.type=='error' else None)
            page.goto(url);page.wait_for_function('window.appReady===true')
            assert page.locator('#notice').inner_text()==''
            page.locator('#chat-draft').fill('bản nháp chat')
            page.locator('[data-workspace="virtual-audience"]').click()
            page.locator('[data-va-tab="personas"]').click()
            page.locator('[data-path="va.config.game_name"]').fill('Draft Game')
            page.locator('[data-workspace="twitch-v1"]').click()
            page.locator('[data-path="twitch.config.persona"]').fill('Draft persona')
            page.locator('#theme-toggle').click()
            assert page.locator('html').get_attribute('data-theme')=='pastel-os'
            page.locator('[data-workspace="virtual-audience"]').click()
            assert page.locator('[data-path="va.config.game_name"]').input_value()=='Draft Game'
            assert page.locator('#va-personas').is_visible()
            page.locator('[data-workspace="chatbot"]').click()
            assert page.locator('#chat-draft').input_value()=='bản nháp chat'
            checks.append('workspace/theme retain draft and active VA tab')
            page.locator('#chat-send').click();page.wait_for_function('AppState.chat.streaming')
            page.locator('#theme-toggle').click()
            page.wait_for_function('AppState.chat.messages.length===2')
            assert page.locator('#messages code').inner_text().strip()=='print("hello")'
            assert page.locator('#messages strong').inner_text()=='Hoàn tất'
            checks.append('real SSE through fake LLM, markdown/code, theme during stream')
            page.locator('#chat-draft').fill('cancel this');page.locator('#chat-send').click()
            page.wait_for_function('AppState.chat.streaming')
            page.locator('#chat-stop').click();page.wait_for_function('!AppState.chat.streaming')
            assert page.evaluate('AppState.chat.messages.length')==2
            checks.append('stop does not commit partial response')
            page.locator('[data-workspace="virtual-audience"]').click()
            page.wait_for_function('document.querySelector("#va-feed").innerText.includes("Test Viewer")')
            assert page.locator('#va-feed script').count()==0
            page.locator('#va-save').click();page.wait_for_function('!VirtualAudience.busy')
            assert httpx.get(url+'/api/va/state',trust_env=False).json()['config']['game_name']=='Draft Game'
            page.locator('#va-start').click();page.wait_for_function('AppState.va.worker.running')
            page.locator('#va-cue').fill('Boss defeated');page.locator('#cue-send').click();page.wait_for_function('!VirtualAudience.busy')
            assert page.locator('#va-cue').input_value()==''
            page.locator('#va-pause').click();page.wait_for_function('AppState.va.worker.state==="paused"')
            assert page.locator('#va-pause').inner_text()=='Resume'
            page.locator('#va-pause').click();page.wait_for_function('AppState.va.worker.state==="running"')
            page.locator('#va-stop').click();page.wait_for_function('!AppState.va.worker.running')
            checks.append('VA feed escapes HTML; save/start/cue/pause/resume/stop')
            page.locator('[data-workspace="twitch-v1"]').click()
            assert page.locator('[data-path="twitch.config.persona"]').input_value()=='Draft persona'
            page.locator('#tw-save').click();page.wait_for_function('document.querySelector("#notice").textContent.includes("Đã lưu cấu hình Twitch")')
            assert httpx.get(url+'/api/twitch/state',trust_env=False).json()['config']['persona']=='Draft persona'
            page.locator('summary').filter(has_text='3 /').click()
            page.locator('#tw-preview').click();page.wait_for_function('document.querySelector("#tw-preview-output").textContent.includes("DRY-RUN")')
            checks.append('Twitch config save and offline preview through real API')
            page.locator('#theme-toggle').click()
            theme=page.locator('html').get_attribute('data-theme');page.reload();page.wait_for_function('window.appReady')
            assert page.locator('html').get_attribute('data-theme')==theme
            checks.append('theme survives F5')
            for width in [1440,390]:
                page.set_viewport_size({'width':width,'height':1000})
                for workspace in ['chatbot','virtual-audience','twitch-v1']:
                    page.locator('[data-workspace="'+workspace+'"]').click()
                    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),(width,workspace)
                page.screenshot(path=str(out/f'width-{width}.png'),full_page=True)
            page.locator('#sidebar-toggle').click();assert not page.locator('#sidebar').is_visible()
            page.locator('#sidebar-toggle').click();assert page.locator('#sidebar').is_visible()
            checks.append('sidebar toggle; 1440px and 390px without horizontal overflow')
            assert not errors,errors
            browser.close()
    finally:
        process.terminate();process.wait(timeout=10)
(out/'results.json').write_text(json.dumps({'checks':checks,'errors':errors},ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'checks':checks,'errors':errors},ensure_ascii=False,indent=2))
