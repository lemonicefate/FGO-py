const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const test = require('node:test');

const html = fs.readFileSync(path.join(__dirname, '../FGO-py/fgoHeadless.html'), 'utf8');

function browser() {
  const elements = new Map(), timers = new Map(), listeners = new Map(), events = [], delays = new Map();
  async function delay(url) {const gate=delays.get(url);if(gate){delays.delete(url);await gate;}}
  let id = 0, connected = false, captureCount = 0, running = false, paused = false, screenshotFailure = false;
  let settings={mode:'manual',teamIndex:0,repeat:1,appleKind:0,appleTotal:0};
  let taskResult=null, takeover=false, queue=[], queueWait=true, activeAction=null;
  let advanced={autoFormation:false,stopOnDefeated:true,stopOnKizunaReisou:true,specialDrop:0};
  let unlockMode=false, pinReady=true;
  const gestures = [];
  const status = () => ({device: connected ? 'fixture-1' : null, deviceAvailable: connected, manualReady: connected&&(!running||takeover), unlockMode, running, taskId:'fixture-task', settings, taskResult, queue, queueWait, advanced, activeAction, logs:['fixture log'], state: connected ? (running?(takeover?'manual_takeover':paused?'paused':'running'):'idle') : 'disconnected'});
  const element = name => {
    if (!elements.has(name)) elements.set(name, {
      value: '', checked: false, hidden: false, disabled: false,
      replaceChildren(...options) { this.value = options[0]?.value || ''; },
      removeAttribute(name) { delete this[name]; },
      setAttribute(name, value) { this[name] = value; },
      addEventListener(event, fn) { this[event] = fn; },
      getBoundingClientRect() { return {left: 20, top: 10, width: 640, height: 400}; },
      setPointerCapture() {},
    });
    return elements.get(name);
  };
  const document = {hidden: false, getElementById: element, addEventListener(event, fn) {listeners.set(event, fn)}};
  const sandbox = {
    document, window: {confirm:()=>true,addEventListener(event, fn) {listeners.set(event, fn)}},
    Option: function(text, value) {this.text = text; this.value = value},
    URL: {createObjectURL: () => 'blob:fixture', revokeObjectURL() {}},
    setTimeout(fn, ms) {assert.equal(ms, 2000); timers.set(++id, fn); return id},
    clearTimeout(n) {timers.delete(n)},
    fetch: async (url, opts) => {
      events.push(url);
      assert.equal(opts.headers['X-FGO-Console'], '1');
      assert.equal(opts.headers.Authorization, undefined);
      if (url.endsWith('/screenshot')) {
        assert.equal(opts.headers.Accept, 'image/jpeg');
        captureCount++;
        if (screenshotFailure) {screenshotFailure=false;return {ok:false,status:502,json:async()=>{throw new SyntaxError('not JSON')}};}
        const headers = {'X-Frame-Id': String(captureCount), 'X-Frame-Width': '1280', 'X-Frame-Height': '720',
          'X-Frame-Source': 'live', 'X-Frame-Time': '1700000000'};
        await delay(url);
        return {ok: true, headers: {get: k => headers[k]}, blob: async () => ({})};
      }
      if (url.endsWith('/unlock-mode')) unlockMode=JSON.parse(opts.body).enabled;
      if (url.endsWith('/unlock-keepalive')) return {ok:true,json:async()=>({pinReady})};
      if (url.endsWith('/gesture')) {gestures.push(JSON.parse(opts.body)); return {ok: true, json: async () => ({accepted: true})};}
      if (url.endsWith('/quests')) return {ok:true,json:async()=>({quests:[{id:'1-2-3-0',label:'Fixture A'},{id:'1-2-4-0',label:'Fixture B'}]})};
      if (url.endsWith('/queue')) {const b=JSON.parse(opts.body);queue=b.items;queueWait=b.wait;}
      if (url.endsWith('/task/settings')) settings=JSON.parse(opts.body);
      if (url.endsWith('/advanced')&&opts.method==='GET')return {ok:true,json:async()=>({settings:advanced,presets:['DEFAULT','Fixture'],keys:['A','B']})};
      if (url.endsWith('/advanced')&&opts.method==='POST')advanced=JSON.parse(opts.body);
      if (url.endsWith('/task/start')) {running=true;paused=false;taskResult=null;activeAction=JSON.parse(opts.body).action||'main';}
      if (url.endsWith('/task/pause')) paused=true;
      if (url.endsWith('/task/takeover')) {assert.equal(JSON.parse(opts.body).task_id,'fixture-task');takeover=true;paused=true;}
      if (url.endsWith('/task/release')) {takeover=false;paused=false;}
      if (url.endsWith('/task/resume')) paused=false;
      if (url.endsWith('/task/stop')) {running=false;paused=false;taskResult={outcome:'stopped'};}
      if (url.endsWith('/connect')) connected = true;
      if (url.endsWith('/disconnect')) {connected = false;unlockMode=false;}
      const data = url.endsWith('/devices') ? {devices: ['fixture-1']} : status();
      await delay(url);
      return {ok: true, json: async () => data};
    },
  };
  vm.runInNewContext(html.match(/<script>([\s\S]*?)<\/script>/)[1], sandbox);
  return {element, timers, listeners, document, events, gestures, get count() {return captureCount},
    failNextScreenshot() {screenshotFailure=true;},
    deferNext(url) {let resolve;const gate=new Promise(r=>{resolve=r});delays.set(url,gate);return resolve;},
    async fireTimer(index=0) {const entry = Array.from(timers.entries())[index]; assert.ok(entry); timers.delete(entry[0]); await entry[1]()},
    async login() {await listeners.get('DOMContentLoaded')(); await element('connect').onclick()},
  };
}

test('unlock keepalive runs while preview is pending and stops when leaving mode', async () => {
  const b=browser();await b.login();
  const release=b.deferNext('/api/screenshot');
  const opening=b.element('unlockMode').onclick();
  while(!b.events.includes('/api/screenshot')) await Promise.resolve();
  assert.equal(b.timers.size,1);
  await b.fireTimer();
  assert.ok(b.events.includes('/api/unlock-keepalive'));
  release();await opening;
  b.document.hidden=true;b.listeners.get('visibilitychange')();
  assert.equal(b.timers.size,0);
  b.document.hidden=false;b.listeners.get('visibilitychange')();
  assert.equal(b.timers.size,1);
  await b.element('unlockMode').onclick();
  assert.equal(b.timers.size,0);
});

test('non-JSON screenshot error invalidates previous live frame', async () => {
  const b=browser();await b.login();await b.element('shot').onclick();
  assert.equal(b.element('screen').hidden,false);
  b.failNextScreenshot();await b.element('shot').onclick();
  assert.equal(b.element('screen').hidden,true);
  assert.match(b.element('message').textContent,/502/);
});

test('blank stop-after does not cancel existing stop condition', async () => {
  const b=browser();await b.login();await b.element('start').onclick();
  b.element('stopAfterCount').value='';await b.element('stopAfter').onclick();
  assert.ok(!b.events.includes('/api/advanced/stop-after'));
  b.element('stopAfterCount').value='0';await b.element('stopAfter').onclick();
  assert.ok(b.events.includes('/api/advanced/stop-after')); // explicit zero still cancels
});

test('manual default, one request per explicit refresh, auto poll pauses when hidden or closed', async () => {
  assert.doesNotMatch(html.match(/<input id="auto"[^>]*>/)[0], /checked/);
  const b = browser();
  await b.login();
  assert.equal(b.count, 0);
  assert.equal(b.timers.size, 0);
  await b.element('shot').onclick();
  assert.equal(b.count, 1);
  assert.equal(b.timers.size, 0);
  assert.equal(b.element('screen').hidden, false);
  b.element('auto').checked = true;
  b.element('auto').onchange();
  assert.equal(b.timers.size, 1);
  await b.fireTimer();
  assert.equal(b.count, 2);
  assert.equal(b.timers.size, 1);
  b.document.hidden = true;
  b.listeners.get('visibilitychange')();
  assert.equal(b.timers.size, 0);
  b.document.hidden = false;
  b.listeners.get('visibilitychange')();
  assert.equal(b.timers.size, 1);
  b.listeners.get('pagehide')();
  assert.equal(b.timers.size, 0);
  b.listeners.get('pageshow')();
  assert.equal(b.timers.size, 1);
  b.element('auto').checked = false;
  b.element('auto').onchange();
  assert.equal(b.timers.size, 0);
  await b.element('disconnect').onclick();
  assert.equal(b.element('screen').hidden, true);
});

test('idle pointer taps and swipes map contained image coordinates and refresh', async () => {
  const b = browser(); await b.login(); await b.element('shot').onclick();
  const s = b.element('screen');
  const e = (x,y) => ({clientX:x, clientY:y, pointerId:1, isPrimary:true, button:0, preventDefault(){}});
  s.pointerdown(e(340,210)); await s.pointerup(e(340,210));
  assert.deepEqual(b.gestures[0], {type:'tap',frame_id:'1',start:[640,360]});
  assert.equal(b.count,2);
  s.pointerdown(e(20,30)); await s.pointerup(e(519,280));
  assert.deepEqual(b.gestures[1], {type:'swipe',frame_id:'2',start:[0,0],end:[998,500]});
  assert.equal(b.count,3);
  s.pointerdown(e(25,15)); await s.pointerup(e(25,15));
  assert.equal(b.gestures.length,2); // outside the letterboxed content
  s.pointerdown(e(340,210)); s.pointercancel(e(340,210)); await s.pointerup(e(340,210));
  assert.equal(b.gestures.length,2);
});

test('navigation selects supported quests and edits queue', async()=>{
 const b=browser();await b.login();assert.equal(b.element('mode').value,'manual');
 b.element('mode').value='navigation';b.element('mode').onchange();
 assert.equal(b.element('navPanel').hidden,false);
 await b.element('loadQuests').onclick();b.element('quest').value='1-2-3-0';b.element('times').value='2';await b.element('addQuest').onclick();
 b.element('quest').value='1-2-4-0';b.element('times').value='3';await b.element('addQuest').onclick();
 b.element('queueList').value='1';await b.element('queueUp').onclick();
 await b.element('queueRemove').onclick();await b.element('queueClear').onclick();
 assert.equal(b.events.filter(e=>e==='/api/queue').length,5);
 await b.element('save').onclick();assert.equal(b.element('mode').value,'navigation');
});
test('advanced controls are idle-only; launch uses the same task worker', async()=>{
 const b=browser();await b.login();await b.element('loadAdvanced').onclick();
 assert.equal(b.element('preset').value,'DEFAULT');
 b.element('autoFormation').checked=true;b.element('specialDrop').value='2';
 await b.element('saveAdvanced').onclick();
 b.element('advancedAction').value='classic';b.element('preset').value='Fixture';
 await b.element('runAdvanced').onclick();
 assert.equal(b.element('runAdvanced').disabled,true);assert.equal(b.element('forceRatio').disabled,true);
 assert.equal(b.element('stopAfter').disabled,false);
 b.element('stopAfterCount').value='1';await b.element('stopAfter').onclick();
 assert.ok(b.events.includes('/api/advanced/stop-after'));
 await b.element('stop').onclick();assert.equal(b.element('runAdvanced').disabled,false);
});
test('manual task controls and status polling do not request screenshots', async()=>{
  const b=browser();await b.login();
  b.element('teamIndex').value='3';b.element('repeat').value='4';
  await b.element('start').onclick();
  assert.ok(b.events.includes('/api/task/settings'));assert.ok(b.events.includes('/api/task/start'));
  assert.equal(b.element('start').disabled,true);assert.equal(b.element('pause').disabled,false);
  assert.equal(b.timers.size,1);await b.fireTimer();assert.equal(b.count,0);
  await b.element('pause').onclick();assert.equal(b.element('resume').disabled,false);
  await b.element('resume').onclick();await b.element('takeover').onclick();assert.equal(b.element('release').disabled,false);assert.equal(b.element('resume').disabled,true);await b.element('release').onclick();await b.element('stop').onclick();
  assert.equal(b.element('start').disabled,false);assert.equal(b.timers.size,0);
  assert.match(b.element('taskResult').textContent,/stopped/);assert.match(b.element('logs').textContent,/fixture log/);
});

test('slow automatic status does not block takeover or overwrite newer task state', async()=>{
  const b=browser();await b.login();await b.element('start').onclick();
  const release=b.deferNext('/api/status');
  const poll=b.fireTimer();
  assert.equal(b.element('pause').disabled,false);
  assert.equal(b.element('stop').disabled,false);
  assert.equal(b.element('takeover').disabled,false);
  await b.element('takeover').onclick();
  assert.ok(b.events.includes('/api/task/takeover'));
  assert.equal(b.element('release').disabled,false);
  release();await poll;
  assert.equal(b.element('release').disabled,false);
  assert.equal(b.element('takeover').disabled,true);
  assert.match(b.element('status').textContent,/manual_takeover/);
  await b.element('release').onclick();await b.element('stop').onclick();
  assert.equal(b.timers.size,0);
});

test('slow automatic screenshot does not lock task controls or revive an invalidated frame', async()=>{
  const b=browser();await b.login();await b.element('start').onclick();
  b.element('auto').checked=true;b.element('auto').onchange();
  const release=b.deferNext('/api/screenshot');
  const poll=b.fireTimer(1);
  assert.equal(b.count,1);
  assert.equal(b.element('pause').disabled,false);
  assert.equal(b.element('stop').disabled,false);
  assert.equal(b.element('takeover').disabled,false);
  await b.element('takeover').onclick();
  assert.equal(b.element('release').disabled,false);
  release();await poll;
  assert.equal(b.element('screen').hidden,true);
  assert.match(b.element('status').textContent,/manual_takeover/);
  await b.element('shot').onclick();
  assert.equal(b.count,2);
  assert.equal(b.element('screen').hidden,false);
  b.element('auto').checked=false;b.element('auto').onchange();
  await b.element('release').onclick();await b.element('stop').onclick();
});
