'use strict';
/* App adapter only. Vendor files are byte-for-byte upstream originals. */
window.SakugaUI = {
  pairs: new Map(), currentAction: null,
  init() {
    this.toast = document.createElement('sakuga-toast');
    this.toast.id = 'global-toast';
    document.body.append(this.toast);
    this.task = UI.el('aside',null,{id:'task-progress',hidden:''});
    this.task.append(UI.el('p','Đang chờ kết quả tác vụ…',{id:'task-label'}));
    this.progress = document.createElement('sakuga-progress');
    this.progress.setAttribute('label','Tiến trình tác vụ');
    this.progress.addEventListener('sakuga:done',()=>{document.querySelector('#task-label').textContent='Tác vụ hoàn tất.';setTimeout(()=>this.task.hidden=true,1200)});
    this.task.append(this.progress);document.body.append(this.task);
    // Upstream progress treats display:none's zero rect as visible; its persistent
    // cloud then paints at (0,0). Guard presentation in the adapter, not vendor JS.
    const visible=()=>!this.task.hidden&&this.progress.getClientRects().length>0;
    for(const method of ['frame','paint']){const original=this.progress[method].bind(this.progress);this.progress[method]=(...args)=>{if(!visible()){this.progress.vis=false;return;}return original(...args);};}
    this.chrome();this.scan();this.syncMotion();
    this.observer=new MutationObserver(()=>{this.scan();this.syncPairs()});
    this.observer.observe(document.querySelector('.layout'),{subtree:true,childList:true,attributes:true,attributeFilter:['disabled','hidden','aria-selected','aria-pressed']});
    document.addEventListener('themechange',()=>{this.syncPairs();this.syncMotion()});
    document.addEventListener('visibilitychange',()=>this.syncMotion());
    this.reduce=matchMedia('(prefers-reduced-motion: reduce)');
    this.reduce.addEventListener('change',()=>this.syncMotion());
    document.addEventListener('workspacechange',()=>this.syncGroups());
    document.addEventListener('statechange',()=>this.syncGroups());
    document.addEventListener('input',()=>this.settleReduced());
    document.addEventListener('change',()=>this.settleReduced());document.addEventListener('click',()=>queueMicrotask(()=>this.settleReduced()));
  },
  chrome() {
    for(const article of document.querySelectorAll('main article')) {
      article.classList.add('os-window');
      const heading=article.querySelector(':scope>h2');
      if(heading){heading.classList.add('os-titlebar');heading.append(UI.el('span','− □ ×',{'aria-hidden':'true'}))}
    }
    const hero=document.querySelector('.hero');
    const bar=UI.el('div',null,{class:'os-titlebar'});
    const minBtn=UI.el('button','−',{id:'hero-min',class:'hero-min-btn','data-dual':'skip','aria-expanded':'true',title:'Thu gọn / Mở rộng'});
    bar.append(UI.el('span','UME STUDIO'),minBtn);hero.prepend(bar);
    const setHeroCollapsed=(collapsed,animate=false)=>{
      const reduced=matchMedia('(prefers-reduced-motion: reduce)').matches;
      const fromH=animate&&!reduced?hero.getBoundingClientRect().height:0;
      hero.classList.toggle('is-collapsed',collapsed);
      minBtn.textContent=collapsed?'+':'−';
      minBtn.setAttribute('aria-expanded',String(!collapsed));
      try{localStorage.setItem('ume_hero_collapsed',collapsed?'1':'0')}catch{}
      if(animate&&!reduced&&fromH){
        const toH=hero.getBoundingClientRect().height;
        hero.style.overflow='hidden';
        const anim=hero.animate([{height:fromH+'px'},{height:toH+'px'}],{duration:280,easing:'cubic-bezier(.22,1,.36,1)'});
        anim.onfinish=()=>{hero.style.removeProperty('overflow')};
      }
    };
    try{if(localStorage.getItem('ume_hero_collapsed')==='1')setHeroCollapsed(true,false)}catch{}
    minBtn.addEventListener('click',()=>setHeroCollapsed(!hero.classList.contains('is-collapsed'),true));

    const LINES=[
      'Hôm nay mình code gì nào? (✿ ˶ˆ꒳ˆ˵ )',
      'Có bug cứ ném đây Vivi soi cho! (✿ ◡̀_◡́)ᕤ',
      'Bấm nữa đi, mình còn nhiều chuyện kể lắm! (✿ ˵ •̀ ᴗ - ˵ ) ✧',
      'Ume Studio sẵn sàng rồi, chiến thôi! ദ്ദി(✿ ˉ͈̀꒳ˉ͈́ )✧',
      'Đừng quên uống nước nha bạn ơi (✿ ˶ˆ꒳ˆ˵ )'
    ];
    let lineIdx=0;
    const comp=UI.el('div',null,{class:'vivi-companion'});
    const avBtn=UI.el('button',null,{type:'button',class:'vivi-companion-btn','data-dual':'skip','aria-label':'Chạm vào Vivi để trò chuyện'});
    const avBox=UI.el('span',null,{class:'vivi-avatar vivi-companion-av'});
    const avImg=UI.el('img',null,{src:'/static/assets/vivi-idle.webp',alt:'Vivi',width:'210',height:'210'});
    avBox.append(avImg);avBtn.append(avBox);
    const stack=UI.el('div',null,{class:'vivi-bubble-stack','aria-live':'polite'});
    const pushBubble=(text)=>{
      const reduced=matchMedia('(prefers-reduced-motion: reduce)').matches;
      const existing=[...stack.children].filter(el=>!el.dataset.leaving);
      const before=new Map(existing.map(el=>[el,el.getBoundingClientRect().top]));
      const b=UI.el('div',text,{class:'vivi-bubble'});
      stack.prepend(b);
      if(!reduced){
        b.animate([
          {opacity:0,transform:'translate(-18px,-8px) scale(.72)'},
          {opacity:1,transform:'translate(2px,0) scale(1.04)',offset:.68},
          {opacity:1,transform:'translate(0,0) scale(1)'}
        ],{duration:360,easing:'cubic-bezier(.22,1.28,.36,1)'});
        for(const el of existing){
          const dy=before.get(el)-el.getBoundingClientRect().top;
          if(dy)el.animate([{transform:`translateY(${dy}px)`},{transform:'translateY(0)'}],{duration:320,easing:'cubic-bezier(.22,1,.36,1)'});
        }
      }
      const stackBottom=stack.getBoundingClientRect().bottom;
      const live=[...stack.children].filter(el=>!el.dataset.leaving);
      live.forEach((el,i)=>{
        if(i>=4||(i>0&&el.getBoundingClientRect().top>stackBottom-26)){
          el.dataset.leaving='1';
          if(reduced){el.remove();return}
          el.animate([
            {opacity:1,transform:'translateY(0) scale(1)'},
            {opacity:0,transform:'translateY(18px) scale(.92)'}
          ],{duration:240,easing:'ease-in',fill:'forwards'}).onfinish=()=>el.remove();
        }
      });
    };
    window.ViviPushBubble=pushBubble;
    pushBubble(window.I18n?window.I18n.t('vivi_greet'):LINES[0]);
    document.addEventListener('langchange',()=>{if(stack.children.length===1)stack.firstElementChild.textContent=window.I18n.t('vivi_greet')});
    comp.append(avBtn,stack);hero.append(comp);
    document.addEventListener('chatstreaming',e=>{
      const on=!!e.detail;
      avImg.src=on?'/static/assets/vivi-thinking.webp':'/static/assets/vivi-idle.webp';
      avBox.classList.toggle('is-thinking',on);
      if(on)pushBubble('Vivi đang suy nghĩ nè… (✿ ˵ •̀ ᴗ •́˵)');
    });
    const chat=document.querySelector('#messages').closest('article');chat.classList.add('chat-window');
    chat.append(UI.el('div','♥ ♥ ♥ ♥ ♡',{class:'chat-hearts','aria-hidden':'true'}));
  },
  scan() {
    this.groups();
    for(const native of document.querySelectorAll('button,input,textarea,select')) {
      if(native.closest('sakuga-button,sakuga-radio,sakuga-tabs')||native.dataset.dual||native.closest('header')||native.hasAttribute('data-workspace')||native.hasAttribute('data-va-tab'))continue;
      native.dataset.dual='bound';
      if(native.tagName==='BUTTON')this.button(native);else this.field(native);
    }
    this.syncPairs();
    for(const control of document.querySelectorAll('sakuga-radio,sakuga-tabs,sakuga-tooltip,sakuga-toast,sakuga-progress'))this.styleShadow(control);
  },
  groups() {
    if(!this.tabs){
      this.tabs=document.createElement('sakuga-tabs');this.tabs.id='pastel-va-tabs';this.tabs.setAttribute('label','Control Deck');
      for(const b of document.querySelectorAll('[data-va-tab]')){this.tabs.append(UI.el('option',b.textContent,{value:b.dataset.vaTab}));b.classList.add('control-source')}
      document.querySelector('[data-va-tab]').parentElement.after(this.tabs);
      this.tabs.addEventListener('change',e=>document.querySelector(`[data-va-tab="${e.detail.value}"]`).click());
    }
    this.syncGroups();
  },
  syncGroups(){if(this.radio?.rows&&this.radio.value!==AppState.workspace)this.radio.value=AppState.workspace;if(this.tabs?.tabs){const i=['accounts','personas','cost'].indexOf(AppState.va.tab);if(this.tabs.selected!==i)this.tabs.selected=i}},
  field(native) {
    if(native.tagName==='TEXTAREA'||native.type==='color'){native.dataset.bind=native.dataset.path||({'chat-draft':'chat.draft'}[native.id]||'');return}
    let tag='input';
    if(native.type==='range')tag='sakuga-slider';
    else if(native.type==='checkbox')tag=native.dataset.path?.endsWith('dry_run')||native.dataset.path==='va.listen'?'sakuga-toggle':'sakuga-checkbox';
    else if(native.type==='text')tag='sakuga-input';
    else tag=native.tagName.toLowerCase();
    const pastel=document.createElement(tag);pastel.dataset.dual='skip';
    const path=native.dataset.path||({'va-cue':'va.cue','tw-question':'twitch.question','tw-live':'twitch.live_ack','chat-draft':'chat.draft'}[native.id]);
    const label=native.closest('label')?.firstChild?.textContent?.trim()||native.getAttribute('aria-label')||native.id;
    for(const attr of ['min','max','step','placeholder','maxlength','rows'])if(native.hasAttribute(attr))pastel.setAttribute(attr,native.getAttribute(attr));
    if(tag==='input')pastel.type=native.type;
    pastel.setAttribute('label',label);pastel.setAttribute('aria-label',label);
    if(path){pastel.dataset.bind=path;pastel.setAttribute('name',path)}
    if(tag==='sakuga-slider')pastel.setAttribute('unit','');
    native.classList.add('control-source');native.after(pastel);
    if(path)bindControl([pastel],path,{event:tag==='sakuga-checkbox'||tag==='sakuga-toggle'?'change':'input',read:e=>native.type==='checkbox'?e.checked:native.type==='range'||native.type==='number'?Number(e.value):Array.isArray(State.get(path))?e.value.split('\n').map(s=>s.trim()).filter(Boolean):e.value,write:(e,v)=>{if(native.type==='checkbox')e.checked=!!v;else e.value=Array.isArray(v)?v.join('\n'):v??''}});
    pastel.addEventListener('change',()=>{if(path&&tag==='sakuga-input')State.set(path,pastel.value);this.settleReduced()});
    if(native.maxLength>0&&pastel.inp)pastel.inp.maxLength=native.maxLength;
    this.pairs.set(native,pastel);
    if(native.type==='color'){const value=UI.el('span',pastel.value,{});pastel.after(value);pastel.addEventListener('input',()=>value.textContent=pastel.value);document.addEventListener('themechange',()=>value.textContent=pastel.value)}
    if(native.type==='range'){
      const tip=document.createElement('sakuga-tooltip');tip.setAttribute('label',label);tip.setAttribute('text',({'temperature':'Độ đa dạng của câu trả lời.','top_p':'Giới hạn nhóm token theo xác suất.','repeat_penalty':'Giảm lặp lại từ ngữ.','max_tokens':'Số token tối đa cho phản hồi.'})[path?.split('.').at(-1)]||label);const row=UI.el('span',null,{class:'slider-heading'});const title=native.closest('label').firstChild;const caption=UI.el("span",title.textContent);title.remove();row.append(caption,tip);native.before(row);this.tooltip(tip);
    }
  },
  button(native){
    const pastel=document.createElement('sakuga-button');pastel.dataset.for=native.id||'';
    if(/stop|pause|revoke|hero-|refresh/.test(native.id)||native.textContent.includes('Ngắt'))pastel.setAttribute('variant','secondary');
    pastel.textContent=native.textContent;native.classList.add('control-source');native.after(pastel);
    pastel.addEventListener('click',()=>this.invoke(native,pastel));this.pairs.set(native,pastel);
  },
  // Presses the visual Sakuga button exactly like a mouse click (squash, burst, done()).
  press(native){
    const pastel=this.pairs.get(native);
    if(!native||native.disabled)return;
    const inner=pastel?.root?.querySelector('button');
    if(!inner){this.invoke(native,pastel);return}
    inner.dispatchEvent(new PointerEvent('pointerdown',{bubbles:true,composed:true}));
    inner.click();
    inner.dispatchEvent(new PointerEvent('pointerup',{bubbles:true,composed:true}));
  },
  invoke(native,pastel){
    if(native.disabled)return;
    this.currentAction=pastel;
    try{native.click()}finally{this.currentAction=null;this.settleReduced()}
  },
  tooltip(el){
    const tip=el.shadowRoot.querySelector('.tip');tip.setAttribute('popover','manual');
    const style=document.createElement('style');
    style.textContent='.tip[popover]{position:fixed;inset:auto;margin:0;translate:none;box-sizing:border-box;width:max-content;max-width:min(230px,calc(100vw - 24px));min-width:0;white-space:normal;overflow-wrap:anywhere;font:500 12px/1.7 "Be Vietnam Pro",sans-serif;color:var(--sk-ink);overflow:visible;transform-origin:center center}.tip::before,.tip::after{display:none}';el.shadowRoot.append(style);
    const show=el.show.bind(el);
    const place=()=>{const b=el.getBoundingClientRect(),w=tip.offsetWidth,h=tip.offsetHeight;tip.style.left=Math.max(32,Math.min(innerWidth-w-32,b.right-w))+'px';tip.style.top=Math.max(24,Math.min(innerHeight-h-24,b.top>h+24?b.top-h-16:b.bottom+16))+'px';};
    el.show=(on=true)=>{if(on){if(!tip.matches(':popover-open'))tip.showPopover();place();}show(on);if(!on&&tip.matches(':popover-open'))tip.hidePopover();};
    const sidebar=document.querySelector('#sidebar');
    sidebar.addEventListener('scroll',()=>{if(!el.open)return;const b=el.getBoundingClientRect(),s=sidebar.getBoundingClientRect();if(b.bottom<s.top||b.top>s.bottom)el.show(false);else place();},{passive:true});
    document.addEventListener('themechange',()=>el.show(false));window.addEventListener('resize',()=>el.show(false));
  },
  styleShadow(el){if(!el.shadowRoot||el.shadowRoot.querySelector('[data-app-style]'))return;const style=document.createElement('style');style.dataset.appStyle='true';style.textContent=`canvas.back{position:fixed;left:0;top:0;width:100vw;height:100vh}
    :host-context(:is([data-theme="light"],[data-theme="dark"])){font-family:var(--font-body);font-weight:700}
    :host-context(:is([data-theme="light"],[data-theme="dark"])) :is(button,input,label,.tip,.pct,.toast,.msg){font-family:var(--font-body);font-weight:700;font-style:normal}`;el.shadowRoot.append(style);if(el.localName==='sakuga-input'){const f=document.createElement('style');f.dataset.appStyle='focus';f.textContent='input:focus-visible,input:focus{outline:none}input:focus{border-color:var(--sk-acc)}';el.shadowRoot.append(f)}if(el.localName==='sakuga-checkbox'){const cb=document.createElement('style');cb.dataset.appStyle='cb-center';cb.textContent='.box{box-sizing:border-box;display:flex;align-items:center;justify-content:center}.box svg{width:15px;height:15px;display:block;flex:none}';el.shadowRoot.append(cb)}},
  syncPairs(){
    for(const[n,p]of this.pairs){
      if(!n.isConnected){this.pairs.delete(n);continue}
      this.styleShadow(p);if(p.disabled!==n.disabled)p.disabled=n.disabled;
      if(n.tagName==='BUTTON'&&p.textContent!==n.textContent)p.textContent=n.textContent;
    }
    if(this.tabs&&this.tabs.shadowRoot){
      const src=[...document.querySelectorAll('[data-va-tab]')];
      const dst=[...this.tabs.shadowRoot.querySelectorAll('[role="tab"],button')];
      src.forEach((b,i)=>{if(dst[i]&&dst[i].textContent!==b.textContent)dst[i].textContent=b.textContent});
    }
    this.syncGroups();
  },
  beginTask(path){if(['/api/gpu/wake','/api/va/start','/api/twitch/start'].includes(path)){clearTimeout(this.taskTimer);this.task.hidden=false;this.progress.reset();document.querySelector('#task-label').textContent='Đang chờ kết quả tác vụ…';this.progress.set(0,true)}},
  endTask(path,ok){if(!['/api/gpu/wake','/api/va/start','/api/twitch/start'].includes(path))return;if(ok){this.progress.set(1,true);this.taskTimer=setTimeout(()=>this.task.hidden=true,2500)}else{this.task.hidden=true;this.progress.reset()}},
  success(action,path){
    if(!action)return;
    action.done();this.settleReduced();
  },
  notify(text,error){this.toast?.show(text);this.settleReduced()},
  syncMotion(){
    const fx=window.SakugaFX;if(!fx)return;
    const css=getComputedStyle(document.documentElement);
    const line=css.getPropertyValue('--sk-btn-line').trim(),fill=css.getPropertyValue('--sk-card').trim();Object.assign(fx.P,{fill,shade:css.getPropertyValue('--sk-soft').trim(),line,accent:css.getPropertyValue('--sk-acc').trim(),ink:css.getPropertyValue('--sk-ink').trim(),sfx:[line,fill]});
    fx.paused=document.hidden||matchMedia('(prefers-reduced-motion: reduce)').matches;
    if(document.hidden){
      // Expire pending decorative effects while hidden, preventing replay later.
      for(let i=0;i<8;i++)fx.advance(10);
      this.toast?.hide();
    }
    document.documentElement.dataset.reduced=matchMedia('(prefers-reduced-motion: reduce)').matches?'true':'false';
  },
  settleReduced(){if(matchMedia('(prefers-reduced-motion: reduce)').matches){for(let i=0;i<8;i++)SakugaFX.advance(.3)}}
};
