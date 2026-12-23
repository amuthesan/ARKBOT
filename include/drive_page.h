#pragma once
const char DRIVE_PAGE[] PROGMEM=R"DRIVE(<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>ARKBOT · Joystick</title>
<style>
*{box-sizing:border-box}body{margin:0 auto;padding:22px;max-width:670px;color:#e9f1fb;background:#0b1421;font:16px system-ui}
nav,section{display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap}
strong,a{color:#ffbf58} h1{font-size:25px;margin:.7em 0}p,small{color:#b1c5dc}
button{border:1px solid #385371;color:inherit;background:#20324a;padding:12px;border-radius:8px;font:inherit;cursor:pointer}
#stop{background:#ffb353;color:#152030;font-weight:bold}
#pad{position:relative;margin:22px auto;width:min(64vw,265px);aspect-ratio:1;border:2px solid #42607e;border-radius:50%;touch-action:none;user-select:none;
background:linear-gradient(90deg,transparent 49.8%,#405673 50%,transparent 50.3%),linear-gradient(transparent 49.8%,#405673 50%,transparent 50.3%),#132335}
#knob{position:absolute;top:50%;left:50%;width:22%;aspect-ratio:1;transform:translate(-50%,-50%);border-radius:50%;background:#ffb353;border:3px solid #ffdaa1}
#state{color:#57e9bf;font-weight:bold} #note{min-height:26px;color:#ffbd91}
#feet{display:grid;grid-template-columns:repeat(4,1fr);gap:8px} #feet span{text-align:center;background:#172638;padding:10px 0;border-radius:7px}
</style>
<nav><strong>ARKBOT · 2027</strong><a href="/">Commander</a></nav>
<h1>Joystick drive</h1>
<section><span id="state">Connecting…</span><label><input id="padMode" type="checkbox"> Gamepad</label><label><input id="strafe" type="checkbox"> Strafe mode</label></section>
<div id="pad"><div id="knob"></div></div>
<section><button id="preview">Preview</button><button id="stop">Stop</button><button id="exit">Exit drive</button></section>
<p id="note" role="status"></p>
<div id="feet"></div><p id="pose"></p>
<small>Preview uses no motor output. Live mode requires local arming. Drag or hold W/A/S/D to drive. Q/E move sideways. Space stops. Release to settle. Exit releases live outputs.</small>
<script>
const $=id=>document.getElementById(id), keys=new Set(), pad=$('pad');
let x=0,y=0,pointer=null,mode='off',busy=false,sequence=0,armed=false;
let padReady=false;
function centre(){padReady=false;keys.clear();pointer=null;x=0;y=0;draw()}
function draw(){ $('knob').style.left=(50+39*x)+'%';$('knob').style.top=(50-39*y)+'%' }
function move(e){
 if(pointer!==e.pointerId)return;
 const b=pad.getBoundingClientRect();
 x=(e.clientX-b.left-b.width/2)/(.39*b.width);y=(b.top+b.height/2-e.clientY)/(.39*b.height);
 const r=Math.hypot(x,y),d=r<.08?0:Math.min(1,(r-.08)/.92)/r;x*=d;y*=d;draw()
}
pad.onpointerdown=e=>{if(!armed)return;pointer=e.pointerId;pad.setPointerCapture(pointer);move(e)};
pad.onpointermove=move;
pad.onlostpointercapture=pad.onpointerup=pad.onpointercancel=e=>{if(pointer===e.pointerId)centre()};
function render(d){
 mode=d.mode;$('state').textContent=mode.toUpperCase()+(d.fault?' · FAULT':'');
 $('feet').replaceChildren(...d.order.map((leg,i)=>{const el=document.createElement('span');
 el.textContent=leg+' '+(d.closed==null?'—':d.closed&(1<<i)?'closed':'open');return el}));
 $('pose').textContent='X '+d.x_mm+' mm   ·   Y '+d.y_mm+' mm   ·   '+d.heading_deg+'°';
 if(d.expired||d.fault||mode==='off'){armed=false;centre()}
 $('note').textContent=d.fault||(mode==='off'?'Release legacy servos, then select Preview.':d.expired?'Stopped. Select Resume to continue.':armed?'Ready for input.':'Select Resume to take control.');
 $('preview').textContent=mode==='off'?'Preview':'Resume';
}
async function send(op){
 const seq=++sequence;
 let dx=x+keys.has('d')-keys.has('a'),dy=y+keys.has('w')-keys.has('s');
 if(op==='stick' && $('padMode').checked && navigator.getGamepads){
   const gp=Array.from(navigator.getGamepads()).find(g=>g&&g.connected&&g.axes.length>=2);
   if(gp){
     const [a,b]=gp.axes,r=Math.hypot(a,b);
     if(r<=.16)padReady=true;
     if(padReady&&r>.16&&!dx&&!dy){
       const gain=Math.min(1,(r-.16)/.84)/r;dx=gain*a;dy=-gain*b;
     }
   }else padReady=false;
 }
 const axis=v=>Math.min(1,Math.max(-1,v)).toFixed(4);
 const data=new URLSearchParams({mode:op,forward:axis(dy),left:axis(keys.has('q')-keys.has('e')-($('strafe').checked?dx:0)),turn:axis($('strafe').checked?0:-dx)});
 busy=true;
 const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),500);
 try{
  const r=await fetch('/api/drive',{method:op?'POST':'GET',body:op?data:undefined,signal:controller.signal,cache:'no-store'});
  const d=await r.json();if(seq!==sequence)return;
  if(!r.ok){armed=false;centre()}
  render(d);
  if(!r.ok)$('note').textContent=d.fault||'Request refused. Check mode and release legacy servos.';
 }catch(e){if(seq===sequence){armed=false;centre();$('note').textContent='Link lost. Reconnect and resume.'}}
 finally{clearTimeout(timer);if(seq===sequence)busy=false}
}
function halt(op='stop'){centre();armed=false;send(op)}
$('preview').onclick=()=>{centre();armed=true;send(mode==='off'?'preview':'stick')};
$('exit').onclick=()=>halt('exit');$('stop').onclick=()=>halt();
window.addEventListener('keydown',e=>{if(e.code==='Space'){e.preventDefault();if(!e.repeat)halt()}
else if(armed&&!e.repeat)keys.add(e.key.toLowerCase())});
window.addEventListener('keyup',e=>keys.delete(e.key.toLowerCase()));
$('padMode').onchange=()=>{padReady=false};
window.addEventListener('gamepaddisconnected',()=>{if(armed&&$('padMode').checked)halt()});
window.addEventListener('blur',()=>{if(armed)halt()});
window.addEventListener('pagehide',()=>{if(armed)navigator.sendBeacon('/api/drive',new URLSearchParams({mode:'stop'}))});
setInterval(()=>{if(!busy&&armed&&!document.hidden)send('stick')},80);
setInterval(()=>{if(!busy&&!armed)send('')},1000);send('');
</script></html>)DRIVE";
