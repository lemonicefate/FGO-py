"""Private web controls that share the existing FGO-py GUI process.

This is deliberately separate from the upstream fgoWebServer: no arbitrary
eval/exec, no device reconnection, and no second independent battle worker.
"""
import hmac
import os
import time
from collections import deque
from pathlib import Path
from queue import Empty, Full, Queue
from secrets import token_urlsafe
from threading import Lock, Thread

import cv2
from flask import Flask, Response, jsonify, request
from PySide6.QtCore import QTimer

import fgoDevice
import fgoKernel
from fgoLogging import getLogger

logger = getLogger('RemoteWeb')
HOST = '127.0.0.1'
PORT = 15000
ACTIONS = {'pause', 'resume', 'stop', 'battle', 'main', 'takeover', 'release'}
SCREEN_WIDTH, SCREEN_HEIGHT = 1280, 720


def validate_gesture(body):
    if not isinstance(body, dict) or body.get('type') not in ('tap', 'swipe'):
        raise ValueError('Gesture type must be tap or swipe')
    kind = body['type']
    def point(value):
        if not isinstance(value, list) or len(value) != 2 or any(type(v) not in (int, float) for v in value):
            raise ValueError('Coordinate must be a two-number array')
        x, y = value
        if not 0 <= x < SCREEN_WIDTH or not 0 <= y < SCREEN_HEIGHT:
            raise ValueError('Coordinate out of bounds')
        return (round(x), round(y))
    start = point(body.get('start'))
    end = point(body.get('end')) if kind == 'swipe' else None
    if kind == 'swipe' and start == end:
        raise ValueError('Swipe endpoints must differ')
    return {'type': kind, 'start': start, 'end': end}

HTML = """<!doctype html><html lang="zh-Hant"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>FGO-py Remote</title><style>
body{max-width:900px;margin:1rem auto;padding:0 1rem;font:16px system-ui,sans-serif}
button{margin:.25rem;padding:.65rem 1rem;font:inherit}
pre{white-space:pre-wrap;background:#eee;padding:1rem;border-radius:8px}
img{display:block;width:100%;height:auto;margin-top:1rem;touch-action:none;user-select:none;border:1px solid #999;cursor:crosshair}
#screen:not(.enabled){opacity:.55;cursor:not-allowed}
#tip{color:#555}
</style></head><body><h1>FGO-py Remote</h1>
<p>此介面控制同一個 FGO-py GUI，不會啟動第二個模擬器連線。</p>
<p><button onclick="login()">輸入存取金鑰</button>
<button onclick="refresh()">更新狀態</button>
<button onclick="shot()">最近截圖</button></p>
<p><button onclick="action('main')">執行主線／任務</button>
<button onclick="action('battle')">完成目前戰鬥</button>
<button onclick="action('pause')">暫停</button>
<button onclick="action('resume')">繼續</button>
<button onclick="action('stop')">停止</button></p>
<p><button onclick="action('takeover')">接管（自動暫停）</button><button onclick="action('release')">交還控制並繼續</button>
<button onclick="shot()">重新截圖</button></p>
<p id="tip">請先接管，等待狀態顯示 manualReady=true，再在截圖上點一下或按住拖曳。</p>
<pre id="status">尚未登入</pre><img id="screen" alt="最近一次遊戲畫面">
<script>
let token = '', manualReady = false, pointerStart = null;
function point(e){
 const r=document.getElementById('screen').getBoundingClientRect();
 return [Math.min(1279,Math.max(0,Math.round((e.clientX-r.left)/r.width*1280))),
         Math.min(719,Math.max(0,Math.round((e.clientY-r.top)/r.height*720)))];
}
function login(){ token = prompt('請輸入伺服器本機儲存的存取金鑰') || ''; refresh(); }
async function api(path,options={}){
  const response = await fetch(path,{
    ...options,
    headers:{Authorization:'Bearer '+token,...(options.headers||{})},
    cache:'no-store'
  });
  if(!response.ok) throw new Error('HTTP '+response.status+' '+(await response.text()).slice(0,100));
  return response;
}
async function refresh(){
  try { const r=await api('/api/status');const state=await r.json();manualReady=!!state.manualReady;
    document.getElementById('screen').classList.toggle('enabled',manualReady);
    document.getElementById('status').textContent=JSON.stringify(state,null,2); }
  catch(e){ manualReady=false;document.getElementById('status').textContent=String(e); }
}
async function action(name){
  if(!token){login();return}
  if(['stop','main','battle'].includes(name) && !confirm('確定送出 '+name+' 指令？')) return;
  try{
    const r=await api('/api/action',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({action:name})});
    document.getElementById('status').textContent=JSON.stringify(await r.json(),null,2);
  }catch(e){document.getElementById('status').textContent=String(e);}
  setTimeout(refresh,700);
}
async function shot(){
 try{
   const r=await api('/api/screenshot');const blob=await r.blob();
   const img=document.getElementById('screen');
   if(img.dataset.objectUrl) URL.revokeObjectURL(img.dataset.objectUrl);
   img.src=URL.createObjectURL(blob);img.dataset.objectUrl=img.src;
 }catch(e){document.getElementById('status').textContent=String(e);}
}
const screen=document.getElementById('screen');
screen.addEventListener('pointerdown', e=>{
 if(!manualReady || !screen.src || e.button!==0)return;
 pointerStart=point(e);screen.setPointerCapture(e.pointerId);e.preventDefault();
});
screen.addEventListener('pointerup',async e=>{
 if(!pointerStart)return;
 const start=pointerStart,end=point(e);pointerStart=null;
 if(!manualReady)return;
 const type=Math.hypot(end[0]-start[0],end[1]-start[1])>14?'swipe':'tap';
 try{
  await api('/api/gesture',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({type,start,end})});
  document.getElementById('tip').textContent='已送出 '+type+'，正在重新擷取畫面';
  setTimeout(shot,900);
 }catch(err){document.getElementById('tip').textContent=String(err);}
});
screen.addEventListener('pointercancel',()=>{pointerStart=null});
setInterval(()=>{if(token)refresh()},3000);
</script></body></html>"""


def token_file():
    return Path(os.environ.get('LOCALAPPDATA', str(Path.home()))) / 'FGO-py' / 'remote-web.token'


def load_or_create_token(path=None):
    path = Path(path) if path is not None else token_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open('x', encoding='utf-8') as file:
            file.write(token_urlsafe(32) + '\n')
    except FileExistsError:
        pass
    secret = path.read_text(encoding='utf-8').strip()
    if len(secret) < 32:
        raise ValueError(f'Invalid short remote-web secret: {path}')
    return secret


class GuiBridge:
    """The timer and command executor always run on the Qt GUI thread."""

    def __init__(self, window):
        self.window = window
        self.commands = Queue(maxsize=12)
        self.manual = False
        self.events = deque(maxlen=40)
        self.device_lock = Lock()
        self.state_lock = Lock()
        self._state = {'mode':'gui','running':False,'paused':False,'device':None,'deviceAvailable':False}
        self.timer = QTimer(window)
        self.timer.timeout.connect(self.tick)
        self.timer.start(200)
        self.tick()

    def status(self):
        with self.state_lock:
            return dict(self._state)

    def send(self, action):
        if action not in ACTIONS:
            raise ValueError('Invalid remote command')
        try:
            self.commands.put_nowait(('action', action))
        except Full:
            raise RuntimeError('Remote command queue is full')

    def gesture(self, gesture):
        # The GUI timer independently rechecks the pause checkpoint before input.
        with self.state_lock:
            if not self._state.get('manualReady'):
                raise RuntimeError('Manual takeover has not reached a safe checkpoint')
            try:
                self.commands.put_nowait(('gesture', gesture))
            except Full:
                raise RuntimeError('Remote command queue is full')

    def history(self):
        return list(self.events)

    def screenshot(self):
        # Live frames are captured only during manual takeover; otherwise reuse the
        # existing worker's cache without competing for the Android connection.
        if self.status().get('manualReady') and fgoDevice.device.available:
            with self.device_lock:
                frame = fgoDevice.device.screenshot()
        else:
            frame = getattr(fgoKernel.Detect.cache, 'im', None)
            if frame is None:
                frame = getattr(fgoKernel.XDetect.cache, 'im', None)
        if frame is None:
            return None
        ok, encoded = cv2.imencode('.png', frame.copy())
        return encoded.tobytes() if ok else None

    def tick(self):
        try:
            running = self.window.worker.is_alive()
            paused = running and self.window.BTN_PAUSE.isChecked()
            ready = self.manual and (not running or (paused and fgoKernel.schedule.paused_at_checkpoint))
            with self.state_lock:
                self._state = {
                    'mode': 'gui', 'running': running, 'paused': paused,
                    'manual': self.manual, 'manualReady': ready,
                    'device': fgoDevice.device.name,
                    'deviceAvailable': bool(fgoDevice.device.available),
                }
            try:
                kind, payload = self.commands.get_nowait()
            except Empty:
                return
            if kind == 'gesture':
                if not ready or not fgoDevice.device.available:
                    self.events.append({'time': time.time(), 'result': 'rejected', 'gesture': payload})
                    return
                try:
                    with self.device_lock:
                        if payload['type'] == 'tap':
                            fgoDevice.device.touch(payload['start'])
                        else:
                            fgoDevice.device.swipe(payload['start'], payload['end'])
                    self.events.append({'time': time.time(), 'result': 'sent', 'gesture': payload})
                except Exception as error:
                    self.events.append({'time': time.time(), 'result': 'failed', 'error': type(error).__name__})
                    raise
                return
            action = payload
            logger.info(f'Remote action: {action}')
            if action == 'takeover':
                self.manual = True
                if running and not paused:
                    self.window.BTN_PAUSE.setChecked(True)
            elif action == 'release':
                self.manual = False
                if running and paused:
                    self.window.BTN_PAUSE.setChecked(False)
            elif action == 'pause' and running and not paused:
                self.window.BTN_PAUSE.setChecked(True)
            elif action == 'resume' and running and paused and not self.manual:
                self.window.BTN_PAUSE.setChecked(False)
            elif action == 'stop' and running:
                self.manual = False
                self.window.stop()
            elif action == 'battle' and not running and not self.manual and fgoDevice.device.available:
                self.window.runBattle()
            elif action == 'main' and not running and not self.manual and fgoDevice.device.available:
                self.window.runMain()
            else:
                logger.warning(f'Remote action ignored in current GUI state: {action}')
            self.events.append({'time': time.time(), 'action': action})
        except Exception as exc:
            logger.exception(exc)


def create_app(bridge, secret):
    app = Flask(__name__)
    app.config['MAX_CONTENT_LENGTH'] = 16384

    @app.after_request
    def security_headers(response):
        response.headers['Cache-Control'] = 'no-store'
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['X-Frame-Options'] = 'DENY'
        response.headers['Referrer-Policy'] = 'no-referrer'
        response.headers['Content-Security-Policy'] = "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; img-src blob:"
        return response

    @app.before_request
    def retired_gui_bridge():
        # The optional legacy bridge is not released until its device races are fixed.
        return jsonify(error='legacy_gui_bridge_disabled', replacement='headless'), 410

    @app.before_request
    def require_auth():
        if request.path == '/':
            return None
        supplied = request.headers.get('Authorization', '')
        if not hmac.compare_digest(supplied, 'Bearer ' + secret):
            return jsonify(error='Unauthorized'), 401

    @app.get('/')
    def index():
        return Response(HTML, mimetype='text/html')

    @app.get('/api/status')
    def status():
        return jsonify(bridge.status())

    @app.get('/api/screenshot')
    def screenshot():
        data = bridge.screenshot()
        return Response(data, mimetype='image/png') if data else (jsonify(error='No screenshot captured yet'), 503)

    @app.get('/api/history')
    def history():
        return jsonify(bridge.history())

    @app.post('/api/gesture')
    def gesture():
        try:
            payload = validate_gesture(request.get_json(silent=True))
        except ValueError as error:
            return jsonify(error=str(error)), 400
        try:
            bridge.gesture(payload)
        except RuntimeError as error:
            return jsonify(error=str(error)), 409
        return jsonify(queued=payload['type']), 202

    @app.post('/api/action')
    def action():
        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            return jsonify(error='Invalid JSON object'), 400
        name = body.get('action')
        if not isinstance(name, str) or name not in ACTIONS:
            return jsonify(error='Unsupported action'), 400
        try:
            bridge.send(name)
        except RuntimeError as error:
            return jsonify(error=str(error)), 409
        return jsonify(queued=name), 202

    return app


def start(window):
    raise RuntimeError('Legacy GUI Web bridge is disabled; use the Headless console instead')
    secret = load_or_create_token()
    bridge = GuiBridge(window)
    window.remoteWebBridge = bridge
    app = create_app(bridge, secret)
    thread = Thread(
        target=lambda: app.run(host=HOST, port=PORT, use_reloader=False, threaded=True),
        name='FGO-Remote-Web', daemon=True,
    )
    thread.start()
    window.remoteWebThread = thread
    logger.warning(f'Private GUI Web listening on http://{HOST}:{PORT}; token file: {token_file()}')
    return bridge
