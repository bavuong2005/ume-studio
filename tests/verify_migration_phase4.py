"""Phase 4: real Chromium pointer/touch/keyboard, isolated FastAPI fixture."""
from pathlib import Path
import json,os,socket,subprocess,sys,time
import httpx
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
os.environ['PLAYWRIGHT_BROWSERS_PATH']=str(ROOT/'.tools/browsers')
with socket.socket() as sock:sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
url=f'http://127.0.0.1:{port}'
out=ROOT/'artifacts/migration-phase4';out.mkdir(parents=True,exist_ok=True)
errors=[];checks=[]
def go(page,workspace):
    if page.locator('html').get_attribute('data-theme')=='hacker':
        page.locator(f'[data-workspace="{workspace}"]').click()
    else:
        page.locator('#pastel-workspace').locator('label').filter(has=page.locator(f'input[value="{workspace}"]')).click()
def sk(page,id):return page.locator(f'sakuga-button[data-for="{id}"]')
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
            page=browser.new_page(viewport={'width':1440,'height':1000},has_touch=True)
            page.on('pageerror',lambda e:errors.append(str(e)))
            page.on('console',lambda m:errors.append(m.text) if m.type=='error' else None)
            page.goto(url);page.wait_for_function('window.appReady && SakugaUI.radio')
            page.locator('#chat-draft').fill('Draft retained')
            page.locator('#theme-toggle').click()
            assert page.locator('[data-bind="chat.draft"]').input_value()=='Draft retained'
            assert page.evaluate('HackerMotion.matrixFrame===null && SakugaFX.paused===false')
            assert page.locator('sakuga-slider').count()==4
            assert page.locator('sakuga-progress[demo]').count()==0
            # Mouse drag through actual input hit area.
            page.locator('#chat-controls details').first.locator('summary').click()
            slider=page.locator('sakuga-slider[data-bind="chat.params.temperature"]')
            box=slider.locator('input').bounding_box()
            page.mouse.move(box['x']+box['width']*.3,box['y']+box['height']/2)
            page.mouse.down();page.mouse.move(box['x']+box['width']*.6,box['y']+box['height']/2,steps=9);page.mouse.up()
            val=page.evaluate('AppState.chat.params.temperature')
            assert val!=.7
            slider.locator('input').focus();page.keyboard.press('ArrowRight')
            assert page.evaluate('AppState.chat.params.temperature')>val
            # Tab navigation reaches native focusable in the shadow root.
            page.keyboard.press('Tab')
            assert page.evaluate('document.activeElement.tagName.startsWith("SAKUGA")')
            page.locator('#theme-toggle').click()
            assert float(page.locator('[data-path="chat.params.temperature"]').input_value())==page.evaluate('AppState.chat.params.temperature')
            assert page.locator('#chat-draft').input_value()=='Draft retained'
            page.locator('#theme-toggle').click()
            checks.append('dual slider pointer/keyboard and state retained through theme')
            # Successful API action calls done; failed action never calls done.
            page.evaluate('window.doneCalls=0;const p=customElements.get("sakuga-button").prototype;const old=p.done;p.done=function(...a){window.doneCalls++;return old.apply(this,a)}')
            sk(page,'chat-send').click()
            page.wait_for_function('AppState.chat.messages.length===2')
            assert page.evaluate('doneCalls')>=1
            checks.append('pastel chat SSE success/done')
            page.locator('[data-bind="chat.draft"]').fill('Theme while streaming')
            sk(page,'chat-send').click();page.wait_for_function('AppState.chat.streaming')
            page.locator('#theme-toggle').click();page.wait_for_function('AppState.chat.messages.length===4')
            assert page.evaluate('SakugaFX.paused');page.wait_for_function('HackerMotion.matrixFrame!==null')
            assert page.locator('canvas.sakuga-fx').is_hidden()
            assert page.evaluate('[...document.querySelectorAll("[class*=ctrl-pastel]")].every(e=>getComputedStyle(e).display==="none"||!e.getClientRects().length)')
            page.locator('#theme-toggle').click()
            # Radio group selection via real label click.
            page.locator('#pastel-workspace').locator('label').nth(1).click()
            page.wait_for_function('AppState.workspace==="virtual-audience"')
            tabs=page.locator('#pastel-va-tabs')
            tabs.locator('button').nth(1).click()
            page.locator('sakuga-input[data-bind="va.config.game_name"]').locator('input').fill('Pastel Draft')
            tabs.locator('button').nth(2).click()
            toggle=page.locator('sakuga-toggle[data-bind="va.listen"]')
            toggle.locator('button').click()
            assert page.evaluate('AppState.va.listen') is True
            toggle.locator('button').click()
            assert page.evaluate('AppState.va.listen') is False
            checks.append('radio/tabs/input/toggle real pointer and AppState')
            sk(page,'va-save').click();page.wait_for_function('!VirtualAudience.busy')
            assert httpx.get(url+'/api/va/state',trust_env=False).json()['config']['game_name']=='Pastel Draft'
            # FormData from actual value controls (inside real form).
            page.locator('#pastel-workspace').locator('label').nth(2).click()
            channel=page.locator('sakuga-input[data-bind="twitch.config.channel"]')
            channel.locator('input').fill('pastelchannel')
            cb=page.locator('sakuga-checkbox[data-bind="twitch.config.allow_mention"]')
            initial=page.evaluate('AppState.twitch.config.allow_mention')
            cb.locator('.box').click()
            assert page.evaluate('AppState.twitch.config.allow_mention')!=initial
            assert page.evaluate('Object.fromEntries(new FormData(document.querySelector("#tw-config")))["twitch.config.channel"]')=='pastelchannel'
            checks.append('checkbox state and form-associated FormData')
            sk(page,'tw-save').click()
            page.wait_for_function('document.querySelector("#notice").textContent.includes("Twitch")')
            # Real touch dispatched via CDP.
            page.locator('summary').filter(has_text='3 /').click()
            target=sk(page,'tw-preview');target.scroll_into_view_if_needed();b=target.bounding_box()
            cdp=page.context.new_cdp_session(page)
            cdp.send('Input.dispatchTouchEvent',{'type':'touchStart','touchPoints':[{'x':b['x']+b['width']/2,'y':b['y']+b['height']/2}]})
            cdp.send('Input.dispatchTouchEvent',{'type':'touchEnd','touchPoints':[]})
            page.wait_for_function('AppState.twitch.preview.includes("DRY-RUN")')
            checks.append('CDP touch triggers preview API')
            # A semantically failed wake must not receive a success check.
            page.locator('#pastel-workspace').locator('label').nth(0).click()
            wake=sk(page,'gpu-wake')
            page.route('**/api/gpu/wake',lambda route:route.fulfill(json={'ok':False,'message':'fixture unavailable'}))
            before=page.evaluate('doneCalls')
            wake.click();page.wait_for_function('document.querySelector("#gpu-status").textContent.includes("fixture unavailable")')
            assert page.evaluate('doneCalls')==before
            page.unroute('**/api/gpu/wake')
            wake.click();page.wait_for_function('document.querySelector("#gpu-status").textContent.includes("ready")')
            assert page.evaluate('doneCalls')>before
            checks.append('button.done only on successful API; GPU progress result')
            page.wait_for_function('document.querySelector("#task-progress").hidden')
            # Step the vendor public clock for deterministic inspection sheets.
            page.evaluate('SakugaFX.paused=true')
            wake.scroll_into_view_if_needed();b=wake.bounding_box()
            page.mouse.move(b['x']+b['width']/2,b['y']+b['height']/2)
            page.mouse.down()
            page.screenshot(path=str(out/'reaction-press.png'))
            page.mouse.up()
            for t in [0.05,0.12,0.25,0.45,0.8]:
                page.evaluate('(dt)=>SakugaFX.advance(dt)',t)
                page.screenshot(path=str(out/f'reaction-{t}.png'))
            page.evaluate('SakugaFX.paused=false')
            # return to Twitch for the existing checkbox reduced-motion check
            page.locator('#pastel-workspace').locator('label').nth(2).click()

            # Reduced-motion still changes state without VFX canvas.
            page.emulate_media(reduced_motion='reduce')
            page.wait_for_function('document.documentElement.dataset.reduced==="true"')
            cb.scroll_into_view_if_needed();cb.locator('.box').click()
            assert page.locator('canvas.sakuga-fx').is_hidden()
            page.emulate_media(reduced_motion='no-preference')
            checks.append('reduced-motion retains functionality and hides VFX')
            for width in [1440,390]:
                page.set_viewport_size({'width':width,'height':1000})
                for i,workspace in enumerate(['chatbot','virtual-audience','twitch-v1']):
                    page.locator('#pastel-workspace').locator('label').nth(i).click()
                    page.wait_for_timeout(1800)
                    if not page.evaluate('document.documentElement.scrollWidth<=innerWidth'):
                        page.screenshot(path=str(out/'overflow.png'),full_page=True)
                        print(page.evaluate("[...document.querySelectorAll('body *')].filter(e=>e.getBoundingClientRect().right>innerWidth+1 && getComputedStyle(e).display!=='none').map(e=>[e.tagName,e.id,e.className,e.getBoundingClientRect().right]).slice(0,25)"))
                    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),(width,workspace)
                    page.screenshot(path=str(out/f'{workspace}-{width}.png'),full_page=True)
                    if workspace=='virtual-audience':
                        for tab in range(3):
                            page.locator('#pastel-va-tabs').locator('button').nth(tab).click()
                            page.wait_for_timeout(1300)
                            page.screenshot(path=str(out/f'va-deck-{tab}-{width}.png'),full_page=True)
                    bad=page.evaluate(r"""() => [...document.querySelectorAll('main article, .metric, #tw-status, #va-status, textarea')].filter(e=>e.getClientRects().length).filter(e=>{const c=getComputedStyle(e).backgroundColor.match(/\d+/g);return c&&Number(c[0])<48&&Number(c[1])<48&&Number(c[2])<48}).map(e=>e.id||e.tagName)""")
                    assert not bad,bad

            assert not errors,errors
            browser.close()
    finally:
        process.terminate();process.wait(timeout=10)
(out/'results.json').write_text(json.dumps({'checks':checks,'errors':errors},ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'checks':checks,'errors':errors},ensure_ascii=False,indent=2))

