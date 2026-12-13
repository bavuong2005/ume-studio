'use strict';
/* Presentation only: application feature and API handlers remain untouched. */
document.addEventListener('DOMContentLoaded',()=>{
 const reduce=matchMedia('(prefers-reduced-motion: reduce)');let idle,feature,content=[];
 const art=()=>document.querySelector('.pastel-hero');
 const targets=()=>[...document.querySelectorAll('.hero h1,.hero>p,#presets,.hero>small')];
 function playAll(){const allowed=!document.hidden&&!reduce.matches&&AppState.workspace==='chatbot'&&!AppState.chat.heroPaused;for(const animation of [idle,feature,...content])if(animation){if(allowed){if(animation.playState==='paused')animation.play()}else if(animation.playState==='running')animation.pause()}}
 function start(){if(idle||!art())return;idle=art().animate([{transform:'translateY(0) rotate(0)'},{transform:'translateY(-9px) rotate(-1.8deg)'},{transform:'translateY(0) rotate(0)'}],{duration:4800,iterations:Infinity,easing:'ease-in-out'});playAll()}
 const observer=new MutationObserver(()=>{start();observer.disconnect()});observer.observe(document.querySelector('.hero'),{childList:true});start();
 function replay(){for(const animation of content)animation.cancel();content=[];const nodes=targets();if(reduce.matches||document.hidden)return;const exits=nodes.map((el,i)=>el.animate([{opacity:1,transform:'translateX(0)'},{opacity:0,transform:'translateX(-18px)'}],{duration:140,delay:i*25,easing:'ease-in',fill:'forwards'}));content.push(...exits);Promise.all(exits.map(a=>a.finished.catch(()=>null))).then(()=>{if(document.hidden||reduce.matches)return;for(const a of exits)a.cancel();content=[];const enters=nodes.map((el,i)=>el.animate([{opacity:0,transform:'translate(40px,10px)'},{opacity:1,transform:'translate(0,0)'}],{duration:550,delay:i*90,easing:'cubic-bezier(.2,1.5,.4,1)',fill:'backwards'}));content.push(...enters);Promise.all(enters.map(a=>a.finished.catch(()=>null))).then(()=>{if(content===enters||content.every(a=>a.playState==='finished'))content=[]})})}
 document.addEventListener('heroreplay',replay);
 document.addEventListener('herofeaturechange',()=>{feature?.cancel();const el=document.querySelector('#hero-preview');if(!reduce.matches)feature=el.animate([{opacity:.5,transform:'translateY(6px)'},{opacity:1,transform:'translateY(0)'}],{duration:260,easing:'ease-out',fill:'both'});playAll()});
 document.addEventListener('themechange',playAll);document.addEventListener('workspacechange',playAll);document.addEventListener('heromotionchange',playAll);document.addEventListener('visibilitychange',playAll);reduce.addEventListener('change',playAll);
});