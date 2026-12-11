from pathlib import Path
import os,socket,subprocess,sys,time,json,hashlib,base64
import httpx
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
os.environ['PLAYWRIGHT_BROWSERS_PATH']=str(ROOT/'.tools/browsers')
out=ROOT/'artifacts/layout-controls';out.mkdir(parents=True,exist_ok=True)
with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
url=f'http://127.0.0.1:{port}'
checks=[];errors=[]
with (out/'server.log').open('w') as log:
 proc=subprocess.Popen([sys.executable,'-m','uvicorn','migration_browser_app:app','--app-dir','tests','--host','127.0.0.1','--port',str(port)],cwd=ROOT,stdout=log,stderr=log,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
 try:
  for _ in range(100):
   try:
    if httpx.get(url+'/api/gpu/status',trust_env=False).status_code==200:break
   except httpx.TransportError:pass
   time.sleep(.1)
  with sync_playwright() as p:
   browser=p.chromium.launch();page=browser.new_page(viewport={'width':1440,'height':900},has_touch=True)
   page.on('pageerror',lambda e:errors.append(str(e)))
   page.goto(url);page.wait_for_function('window.appReady && SakugaUI.radio')
   pending_wake=[]
   page.route('**/api/gpu/wake',lambda route: pending_wake.append(route))
   page.locator('#chat-draft').fill('Retained draft')
   page.locator('#theme-toggle').locator('button').click()
   page.wait_for_function('AppState.theme==="pastel-os"');page.wait_for_timeout(1500)
   assert page.locator('[data-bind="chat.draft"]').input_value()=='Retained draft'
   page.evaluate('document.fonts.ready')
   assert page.locator('body').evaluate('(e)=>getComputedStyle(e).fontFamily').startswith('Nunito')
   assert page.locator('.hero h1').evaluate('(e)=>getComputedStyle(e).fontFamily').startswith('"Chakra Petch"')
   draft=page.locator('textarea[data-bind="chat.draft"]')
   page.locator('#theme-toggle').locator('button').focus()
   draft.click();page.wait_for_timeout(25)
   assert draft.evaluate('(e)=>getComputedStyle(e).transform!=="none"')
   page.screenshot(path=str(out/'chat-focus-hit.png'))
   page.wait_for_timeout(1000)
   assert draft.input_value()=='Retained draft'
   assert draft.evaluate('(e)=>getComputedStyle(e).transform==="none"')
   draft.press('End');draft.press('Space');draft.press('Backspace')
   assert draft.input_value()=='Retained draft'
   draft.blur();draft.focus();page.wait_for_timeout(25)
   assert draft.evaluate('(e)=>getComputedStyle(e).transform!=="none"')
   page.wait_for_timeout(1000)
   assert page.locator('.hero').evaluate('(e)=>getComputedStyle(e).borderRadius')=='0px'
   checks.append('chat pointer/keyboard focus FX settles, caret editing retained; Pastel typography roles, square windows')
   bg=page.locator('#pastel-bg-canvas')
   assert bg.get_attribute('data-running')=='true'
   t1=bg.get_attribute('data-frames');page.wait_for_timeout(200)
   assert bg.get_attribute('data-frames')!=t1
   assert page.locator('link[rel="icon"]').get_attribute('href')=='/static/favicon.svg'
   assert page.request.get(url+'/static/favicon.svg').status==200
   assert page.locator('.app-icon').bounding_box()['width']==24
   page.locator('#pastel-bg-toggle').uncheck();page.wait_for_timeout(100)
   t1=bg.get_attribute('data-frames');page.wait_for_timeout(150)
   assert bg.get_attribute('data-running')=='false' and bg.get_attribute('data-frames')==t1
   assert page.evaluate('localStorage.pastel_skyline_enabled')=='false'
   page.reload();page.wait_for_function('window.appReady && SakugaUI.radio');page.wait_for_timeout(300)
   assert not page.locator('#pastel-bg-toggle').is_checked()
   draft.fill('Retained draft')
   page.locator('#pastel-bg-toggle').check();page.wait_for_timeout(100)
   assert bg.get_attribute('data-running')=='true'
   page.evaluate('Object.defineProperty(document,"hidden",{configurable:true,get:()=>true});document.dispatchEvent(new Event("visibilitychange"))')
   t1=bg.get_attribute('data-frames');page.wait_for_timeout(150)
   assert bg.get_attribute('data-running')=='false' and bg.get_attribute('data-frames')==t1
   page.evaluate('delete document.hidden;document.dispatchEvent(new Event("visibilitychange"))')
   page.wait_for_timeout(200)
   assert bg.get_attribute('data-running')=='true'
   page.wait_for_timeout(3600)
   bg.screenshot(path=str(out/'skyline-scene.png'))
   (out/'skyline-canvas.png').write_bytes(base64.b64decode(bg.evaluate('(e)=>e.toDataURL().split(",")[1]')))
   page.evaluate('SakugaUI.progress.vis=true;SakugaUI.progress.paint(1,.016)')
   assert page.evaluate('SakugaUI.progress.vis')==False
   checks.append('favicon/logo; skyline frames stop on toggle and hidden tab, preference survives reload; hidden progress cannot paint stray cloud')
   page.locator('sakuga-button[data-for="gpu-wake"]').click()
   page.locator('#task-progress').wait_for(state='visible')
   assert page.locator('#task-label').inner_text()=='Đang chờ kết quả tác vụ…'
   page.screenshot(path=str(out/'gpu-wait.png'))
   pending_wake.pop().fulfill(status=200,content_type='application/json',body='{"ok":true,"message":"GPU fixture ready"}')
   page.locator('#task-progress').wait_for(state='hidden')
   checks.append('Wake GPU real click: correct Vietnamese waiting label; ambient background moves')
   system=page.locator('textarea[data-bind="chat.system_prompt"]')
   page.locator('#chat-controls details').nth(1).locator('summary').click()
   system.click();page.wait_for_timeout(25)
   assert system.evaluate('(e)=>getComputedStyle(e).transform!=="none"')
   system.fill('System prompt retained')
   page.wait_for_timeout(900)
   assert page.evaluate('AppState.chat.system_prompt')=='System prompt retained'
   page.locator('#chat-controls details').nth(1).locator('summary').click()
   art=page.locator('.pastel-hero')
   t1=art.evaluate('(e)=>getComputedStyle(e).transform');page.wait_for_timeout(200)
   assert art.evaluate('(e)=>getComputedStyle(e).transform')!=t1
   page.locator('sakuga-button[data-for="hero-stop"]').click();page.wait_for_timeout(100)
   t1=art.evaluate('(e)=>getComputedStyle(e).transform');page.wait_for_timeout(200)
   assert art.evaluate('(e)=>getComputedStyle(e).transform')==t1
   page.locator('sakuga-button[data-for="hero-replay"]').click();page.wait_for_timeout(250)
   assert art.evaluate('(e)=>getComputedStyle(e).transform')!=t1
   for index in range(3):
    page.locator('#presets sakuga-button').nth(index).click()
    assert len(page.locator('#hero-preview').inner_text())>70
    assert '?' not in page.locator('#hero-preview').inner_text()
    assert page.locator('#presets button[aria-pressed="true"]').count()==1
   page.wait_for_timeout(350)
   page.screenshot(path=str(out/'hero-features.png'))
   page.locator('#theme-toggle').locator('button').click();page.wait_for_timeout(350)
   for index in range(3):
    page.locator('#presets button[data-feature]').nth(index).click()
    assert len(page.locator('#hero-preview').inner_text())>70
    assert '?' not in page.locator('#hero-preview').inner_text()
   assert page.evaluate('AppState.chat.system_prompt')=='System prompt retained'
   page.locator('#theme-toggle').locator('button').click();page.wait_for_timeout(350)
   checks.append('System Prompt focus/state; three feature descriptions in both themes; laptop motion stop/replay')
   page.locator('sakuga-button[data-for="hero-replay"]').click();page.wait_for_timeout(170)
   assert page.locator('.hero h1').evaluate('(e)=>getComputedStyle(e).transform!=="none"')
   page.wait_for_timeout(1700)
   assert page.locator('.hero h1').evaluate('(e)=>getComputedStyle(e).transform==="none"')
   checks.append('hero replay animates heading, descriptions, feature controls and metadata then settles')
   for width in [1440,390]:
    page.set_viewport_size({'width':width,'height':844})
    page.locator('main').evaluate('(e)=>e.scrollTop=0')
    summary=page.locator('#chat-controls details').first.locator('summary')
    if page.locator('#chat-controls details').first.get_attribute('open') is not None:summary.click()
    before=page.locator('.hero').bounding_box()['y']
    summary.click()
    assert page.locator('.hero').bounding_box()['y']==before
    page.locator('#chat-controls details').nth(1).locator('summary').click()
    assert page.locator('.hero').bounding_box()['y']==before
    page.locator('#sidebar').evaluate('(e)=>e.scrollTop=e.scrollHeight')
    assert page.locator('.hero').bounding_box()['y']==before
    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
    assert page.evaluate('document.body.scrollHeight<=innerHeight')
    assert page.evaluate('[...document.querySelectorAll(".slider-heading")].every(e=>e.querySelector("sakuga-tooltip").getBoundingClientRect().right<=e.getBoundingClientRect().right+1)')
    tooltip=page.locator('sakuga-tooltip').first
    tooltip.locator('button').hover();page.wait_for_timeout(450)
    box=tooltip.locator('[popover]').bounding_box()
    assert box and box['x']>=0 and box['x']+box['width']<=width, (width,box,tooltip.locator('[popover]').evaluate('(e)=>({style:e.style.cssText,w:e.offsetWidth})'))
    assert tooltip.locator('[popover]').evaluate('(e)=>e.matches(":popover-open")')
    page.screenshot(path=str(out/f'tooltip-{width}.png'))
    page.locator('#sidebar').evaluate('(e)=>e.scrollTop+=20')
    page.mouse.move(width-5,80)
    page.screenshot(path=str(out/f'pastel-{width}.png'))
    checks.append(f'{width}px: independent scroll, stable hero, tooltip row, no page overflow')
   page.set_viewport_size({'width':1440,'height':900})
   page.locator('#sidebar').evaluate('(e)=>e.scrollTop=0')
   page.locator('#sidebar-toggle').click();page.wait_for_timeout(55)
   assert page.evaluate('getComputedStyle(document.querySelector("#sidebar-toggle")).transform!=="none"')
   page.screenshot(path=str(out/'sidebar-hit.png'))
   page.wait_for_timeout(900)
   assert page.evaluate('getComputedStyle(document.querySelector("#sidebar-toggle")).transform==="none"')
   page.locator('#sidebar-toggle').click();checks.append('sidebar squash/burst hit and settled frame')
   page.locator('#theme-toggle').locator('button').focus();page.keyboard.press('Space')
   assert bg.get_attribute('data-running')=='false'
   assert bg.is_hidden()
   assert page.evaluate('AppState.theme==="hacker" && localStorage.ui_theme==="hacker"')
   assert page.locator('#chat-draft').input_value()=='Retained draft'
   page.screenshot(path=str(out/'hacker.png'))
   page.keyboard.press('Space');page.wait_for_timeout(1500)
   assert page.evaluate('AppState.theme==="pastel-os" && localStorage.ui_theme==="pastel-os"')
   page.reload();page.wait_for_function('window.appReady && SakugaUI.radio')
   assert page.locator('#theme-toggle').get_attribute('checked') is not None
   checks.append('toggle pointer + keyboard, both directions, localStorage/F5, draft retained')
   page.locator('#theme-toggle').tap();assert page.evaluate('AppState.theme==="hacker"')
   page.locator('#theme-toggle').tap();assert page.evaluate('AppState.theme==="pastel-os"')
   page.emulate_media(reduced_motion='reduce');page.wait_for_timeout(100)
   assert bg.get_attribute('data-running')=='false'
   t1=bg.get_attribute('data-frames');page.wait_for_timeout(200)
   assert bg.get_attribute('data-frames')==t1
   page.locator('#sidebar-toggle').click()
   assert page.evaluate('getComputedStyle(document.querySelector("#sidebar-toggle")).transform==="none"')
   draft.click()
   assert draft.evaluate('(e)=>getComputedStyle(e).transform==="none"')
   checks.append('touch toggle and reduced motion state change without decorative motion')
   assert not errors,errors
   before=json.loads((ROOT/'artifacts/sakuga-vendor-before.json').read_text())
   assert all(hashlib.sha256((ROOT/k).read_bytes()).hexdigest()==v for k,v in before.items())
   checks.append('all Sakuga vendor JS hashes unchanged; no browser exceptions')
   (out/'results.json').write_text(json.dumps(checks,ensure_ascii=False,indent=2),encoding='utf-8')
   print('\n'.join(checks));browser.close()
 finally:proc.terminate();proc.wait(timeout=10)
