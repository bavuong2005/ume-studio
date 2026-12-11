"""Audit typography across workspaces, including Sakuga shadow DOM and offline use."""
from pathlib import Path
import os, socket, subprocess, sys, time, json
import httpx
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
os.environ['PLAYWRIGHT_BROWSERS_PATH']=str(ROOT/'.tools/browsers')
out=ROOT/'artifacts/typography';out.mkdir(parents=True,exist_ok=True)
with socket.socket() as s:
 s.bind(('127.0.0.1',0));port=s.getsockname()[1]
url=f'http://127.0.0.1:{port}'
audit="""() => {
 const rows=[];
 function walk(root){for(const e of root.querySelectorAll('*')){
   if(e.shadowRoot)walk(e.shadowRoot);
   if(!e.getClientRects().length||getComputedStyle(e).visibility==='hidden'||e.matches('script,style,option'))continue;
   const text=[...e.childNodes].filter(n=>n.nodeType===3).map(n=>n.textContent).join('').trim();
   if(text){const c=getComputedStyle(e);rows.push({text,font:c.fontFamily,weight:c.fontWeight,tag:e.tagName});}
 }}walk(document);return rows;
}"""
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
   browser=p.chromium.launch();page=browser.new_page(viewport={'width':1440,'height':1000})
   page.on('pageerror',lambda e:errors.append(str(e)))
   # Deliberately offline for Google Fonts: all roles must retain valid fallbacks.
   page.route('https://fonts.googleapis.com/**',lambda r:r.abort())
   page.route('https://fonts.gstatic.com/**',lambda r:r.abort())
   page.goto(url);page.wait_for_function('window.appReady && SakugaUI.radio')
   assert page.title()=='Ume Studio'
   assert page.locator('header strong').inner_text()=='UME STUDIO'
   assert page.locator('.hero .os-titlebar').inner_text().startswith('UME STUDIO')
   assert 'Chakra+Petch' in page.locator('link[href*="fonts.googleapis.com"]').get_attribute('href')
   def theme(name):
    page.evaluate('(theme)=>ThemeManager.set(theme)',name);page.wait_for_timeout(400)
    assert page.locator('#pastel-google-fonts').get_attribute('media')==('all' if name=='pastel-os' else 'not all')
   def workspace(name):
    page.evaluate('(name)=>document.querySelector(`[data-workspace="${name}"]`).click()',name);page.wait_for_timeout(400)
   for name in ['chatbot','virtual-audience','twitch-v1']:
    workspace(name);theme('hacker')
    before=page.evaluate(audit)
    page.evaluate('document.querySelector("link[href*=typography-pastel]").disabled=true')
    assert page.evaluate(audit)==before, name
    page.evaluate('document.querySelector("link[href*=typography-pastel]").disabled=false')
    theme('pastel-os')
    for e in page.locator('details').all():
     if e.is_visible():e.evaluate('(e)=>e.open=true')
    page.wait_for_timeout(100)
    rows=page.evaluate(audit)
    bad=[r for r in rows if any(ord(c)>127 and c.isalpha() for c in r['text']) and 'Silkscreen' in r['font']]
    assert not bad,(name,bad)
    assert page.locator('body').evaluate('(e)=>getComputedStyle(e).fontFamily').startswith('Nunito')
    assert page.locator('body').evaluate('(e)=>getComputedStyle(e).fontWeight')=='700'
    assert page.locator('header strong').evaluate('(e)=>getComputedStyle(e).fontFamily').startswith('Silkscreen')
    for title in page.locator('main h1').all():
     if title.is_visible():
      assert title.evaluate('(e)=>getComputedStyle(e).fontFamily').startswith('"Chakra Petch"')
      assert title.evaluate('(e)=>getComputedStyle(e).fontWeight')=='700'
    (out/f'{name}-audit.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf8')
    page.screenshot(path=str(out/f'{name}.png'))
    checks.append(f'{name}: Vietnamese has no pixel font; offline fallbacks valid; Hacker computed fonts identical with stylesheet enabled/disabled')
   workspace('chatbot')
   page.evaluate('Chatbot.message(document.querySelector("#messages"),"assistant","Nội dung **nhấn mạnh tiếng Việt** và `const x = 1`\\n```js\\nconst result = true;\\n```")')
   strong=page.locator('.message strong').last
   assert page.locator('.message>b').last.inner_text()=='Vivi'
   assert strong.evaluate('(e)=>getComputedStyle(e).fontWeight')=='800'
   assert strong.evaluate('(e)=>getComputedStyle(e).backgroundColor')=='rgb(239, 230, 255)'
   for code in page.locator('.message code').all():
    assert code.evaluate('(e)=>getComputedStyle(e).fontFamily').startswith('"JetBrains Mono"')
    assert code.evaluate('(e)=>getComputedStyle(e).fontWeight')=='500'
   for tab in ['accounts','personas','cost']:
    workspace('virtual-audience')
    page.evaluate('(tab)=>document.querySelector(`[data-va-tab="${tab}"]`).click()',tab);page.wait_for_timeout(100)
    assert not [r for r in page.evaluate(audit) if any(ord(c)>127 and c.isalpha() for c in r['text']) and 'Silkscreen' in r['font']]
   assert not errors,errors
   checks.append('Markdown emphasis 800 + lavender highlight; inline/fenced code JetBrains Mono 500; all VA subtabs audited; no JS exceptions')
   (out/'results.json').write_text(json.dumps(checks,ensure_ascii=False,indent=2),encoding='utf8')
   print('\n'.join(checks));browser.close()
 finally:
  proc.terminate();proc.wait(timeout=10)
