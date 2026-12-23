// Exercise the embedded web controls against a local fake transport.
const fs = require('node:fs'), vm = require('node:vm'), assert = require('node:assert/strict');
const script=fs.readFileSync('include/drive_page.h','utf8').split('<script>')[1].split('</script>')[0];
const nodes={}, events={}, timers=[], calls=[];
const node=id=>nodes[id]??={style:{},replaceChildren(){},getBoundingClientRect:()=>({left:0,top:0,width:200,height:200}),setPointerCapture(){}};
const sandbox=vm.createContext({
  document:{getElementById:node,createElement:()=>({})},
  navigator:{}, window:{addEventListener:(name,fn)=>events[name]=fn},
  URLSearchParams,AbortController,setTimeout,clearTimeout,setInterval:fn=>timers.push(fn),
  fetch:async (url,opts)=>{
    calls.push(Object.fromEntries(opts.body||[]));
    return {ok:true,json:async()=>({order:['FL','FR','RL','RR'],mode:opts.body?'preview':'off'})}
  }
});
const flush=()=>new Promise(resolve=>setImmediate(resolve));
(async()=>{
  vm.runInContext(script,sandbox);
  await flush();
  node('preview').onclick();
  await flush();
  node('pad').onpointerdown({pointerId:1,clientX:100,clientY:22});
  timers[0]();await flush();
  assert.equal(+calls.at(-1).forward,1);
  node('pad').onpointermove({pointerId:1,clientX:178,clientY:100});
  timers[0]();await flush();
  assert.equal(+calls.at(-1).turn,-1);
  node('strafe').checked=true;
  timers[0]();await flush();
  assert.equal(+calls.at(-1).left,-1);
  node('pad').onpointerup({pointerId:1});
  timers[0]();await flush();
  assert.equal(+calls.at(-1).left,0);
  events.keydown({key:'w'});
  timers[0]();await flush();
  assert.equal(+calls.at(-1).forward,1);
  events.blur();await flush();
  assert.equal(calls.at(-1).mode,'stop');
  console.log('Web joystick, keyboard, release and focus-loss checks passed');
})().catch(err=>{console.error(err);process.exitCode=1});
