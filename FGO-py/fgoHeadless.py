"""Local-only, single-device Web console, independent of Qt."""
import argparse
import logging
import os
import time
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4
from threading import RLock, Thread
from fgoSchedule import ScriptStop

from flask import Flask, jsonify, request, Response
from fgoLease import acquire


class ConsoleError(Exception):
    def __init__(self, code, status=409):
        super().__init__(code)
        self.code, self.status = code, status


@dataclass(frozen=True)
class Frame:
    data: bytes
    width: int
    height: int
    captured_at: float
    identity: str
    source: str
    geometry: object = None
    expires_at: float = 0
    owner: object = None
    small_preview: bool = False


class RecentLog(logging.Handler):
    def __init__(self):
        super().__init__(logging.INFO)
        self.entries = deque(maxlen=80)
        self.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(message)s'))

    def append(self, message):
        with self.lock:
            self.entries.append(str(message)[:400])

    def emit(self, record):
        self.append(self.format(record))

    def snapshot(self):
        with self.lock:
            return list(self.entries)


TASK_ACTIONS=('main','battle','classic','fp','lottery','mail','synthesis','history','bench','weekly')


class Controller:
    def __init__(self, adapter, config=None):
        self.adapter = adapter
        self.lock = RLock()
        self.serial = None
        self.unlock_mode = False
        self.worker = None
        self.frame = None
        self.config = config
        self.queue = []
        self.queue_wait = True
        self.advanced = {'autoFormation':False, 'stopOnDefeated':True, 'stopOnKizunaReisou':True, 'specialDrop':0}
        if config is not None:
            for key in ('stopOnDefeated','stopOnKizunaReisou'):
                self.advanced[key]=config.get(key,True)
        self.active_action = None
        self.settings = {'mode':'manual','teamIndex':0,'repeat':1,'appleKind':0,'appleTotal':0}
        if config is not None:
            saved = config.get('headless', {})
            self.settings.update({k:saved[k] for k in ('repeat','appleKind','appleTotal') if k in saved})
            self.settings['teamIndex'] = config.get('teamIndex', 0)
            self.settings = self.validate_settings(self.settings)
        self.pause_requested = False
        self.stop_requested = False
        self.task_result = None
        self.task_id = None
        self.takeover_requested = self.manual_dirty = False
        self.failure_reason = None
        self.error_frame = None
        self.recent = RecentLog()

    @property
    def running(self):
        # Finalization publishes task_result under the lock, before the thread exits.
        return self.worker is not None and self.worker.is_alive() and self.task_result is None

    def status(self):
        with self.lock:
            try:
                available = self.serial is not None and self.adapter.available
            except Exception:
                available = False
            running = self.running
            if running:
                if not available and not self.stop_requested:
                    self.failure_reason = 'device_disconnected'
                    self.request_stop()
                state = ('stopping' if self.stop_requested else
                         ('manual_takeover' if self.takeover_requested else 'paused')
                         if self.pause_requested and self.adapter.paused else
                         'pause_requested' if self.pause_requested else 'running')
            else:
                state = ('error_stopped' if self.task_result and self.task_result['outcome']=='error'
                         else 'idle') if available else 'disconnected'
            return {'mode': 'headless', 'state': state,
                    'device': self.serial, 'deviceAvailable': bool(available), 'running': running,
                    'unlockMode': self.unlock_mode,
                    'manualReady': bool(available and (not running or state=='manual_takeover')),
                    'settings': dict(self.settings), 'taskId': self.task_id,
                    'queue': [dict(item) for item in self.queue], 'queueWait':self.queue_wait,
                    'advanced':dict(self.advanced), 'activeAction':self.active_action,
                    'manualDirty': self.manual_dirty, 'taskResult': self.task_result,
                    'logs': self.recent.snapshot()}

    def devices(self):
        with self.lock:
            try:
                return list(self.adapter.devices())
            except Exception:
                raise ConsoleError('device_enumeration_failed', 503) from None

    def connect(self, serial):
        with self.lock:
            if not isinstance(serial, str) or not serial or len(serial) > 256:
                raise ConsoleError('invalid_serial', 400)
            if self.serial is not None:
                raise ConsoleError('disconnect_first')
            if serial not in self.devices():
                raise ConsoleError('device_not_authorized', 400)
            try:
                self.adapter.connect(serial)
                if not self.adapter.available:
                    raise RuntimeError('Unavailable')
            except Exception:
                try:
                    self.adapter.disconnect()
                except Exception:
                    self.serial = serial  # retain ownership until explicit cleanup
                    raise ConsoleError('device_cleanup_failed', 503) from None
                raise ConsoleError('device_connection_failed', 503) from None
            self.serial = serial
            self.frame = self.error_frame = self.task_result = None
            return self.status()

    def disconnect(self):
        with self.lock:
            if self.running:
                raise ConsoleError('worker_running')
            self.frame = None
            if self.serial is not None:
                try:
                    self.adapter.disconnect()
                except Exception:
                    raise ConsoleError('device_cleanup_failed', 503) from None
                self.serial = None
                self.unlock_mode = False
            return self.status()


    def validate_settings(self, values):
        if not isinstance(values, dict) or set(values) - set(self.settings):
            raise ConsoleError('invalid_settings', 400)
        settings = self.settings | values
        if settings['mode'] not in ('manual','navigation'):
            raise ConsoleError('invalid_task_mode', 400)
        for key, maximum in (('teamIndex',15),('repeat',1919810),('appleKind',4),('appleTotal',114514)):
            if type(settings[key]) is not int or not 0 <= settings[key] <= maximum:
                raise ConsoleError('invalid_' + key, 400)
        return settings

    def configure(self, values):
        with self.lock:
            if self.running:
                raise ConsoleError('worker_running')
            settings = self.validate_settings(values)
            if self.config is not None:
                old_team = self.config['teamIndex']
                old_settings = dict(self.config['headless'])
                self.config['teamIndex'] = settings['teamIndex']
                for key in ('repeat','appleKind','appleTotal'):
                    self.config['headless'][key] = settings[key]
                try:
                    self.config.save()
                except Exception:
                    self.config['teamIndex'] = old_team
                    for key, value in old_settings.items():
                        self.config['headless'][key] = value
                    raise ConsoleError('config_save_failed', 503) from None
            self.settings = settings
            return self.status()

    def quests(self):
        with self.lock:
            return self.adapter.quests()

    def configure_queue(self, body):
        with self.lock:
            if self.running:
                raise ConsoleError('worker_running')
            if (not isinstance(body,dict) or set(body)!= {'items','wait'} or
                    type(body['wait']) is not bool or not isinstance(body['items'],list) or len(body['items'])>100):
                raise ConsoleError('invalid_queue',400)
            allowed={q['id'] for q in self.quests()}
            for item in body['items']:
                if (not isinstance(item,dict) or set(item)!= {'quest','times'} or
                        not isinstance(item['quest'],str) or item['quest'] not in allowed or
                        type(item['times']) is not int or not 0<=item['times']<=1919810):
                    raise ConsoleError('invalid_quest',400)
            self.queue=[dict(item) for item in body['items']]
            self.queue_wait=body['wait']
            return self.status()

    def configure_advanced(self, body):
        with self.lock:
            if self.running:
                raise ConsoleError('worker_running')
            if not isinstance(body,dict) or set(body)-set(self.advanced):
                raise ConsoleError('invalid_advanced',400)
            for key,value in body.items():
                if key=='specialDrop':
                    if type(value) is not int or not 0<=value<=1919810:
                        raise ConsoleError('invalid_specialDrop',400)
                elif type(value) is not bool:
                    raise ConsoleError('invalid_'+key,400)
            updated=self.advanced|body
            if self.config is not None:
                previous={k:self.config.get(k,True) for k in ('stopOnDefeated','stopOnKizunaReisou')}
                try:
                    for k in previous:self.config[k]=updated[k]
                    self.config.save()
                except Exception:
                    for k,v in previous.items():self.config[k]=v
                    raise ConsoleError('config_save_failed',503) from None
            self.advanced=updated
            return self.status()

    def ratio(self, body):
        with self.lock:
            if self.running:
                raise ConsoleError('worker_running')
            if not self.status()['deviceAvailable']:
                raise ConsoleError('device_unavailable',503)
            if not isinstance(body,dict) or body.get('action') not in ('force','reset'):
                raise ConsoleError('invalid_ratio',400)
            self.frame=None
            try:
                self.adapter.ratio(body['action'])
            except Exception:
                raise ConsoleError('ratio_failed',503) from None
            return self.status()

    def stop_after(self,body):
        with self.lock:
            if not isinstance(body,dict) or type(body.get('count')) is not int or not 0<=body['count']<=1919810:
                raise ConsoleError('invalid_count',400)
            if not self.running or body.get('task_id')!=self.task_id or self.active_action not in ('main','classic'):
                raise ConsoleError('stale_task')
            if self.stop_requested or self.takeover_requested:
                raise ConsoleError('worker_busy')
            self.adapter.stop_after(body['count'])
            return self.status()

    def set_unlock_mode(self, body):
        with self.lock:
            if not isinstance(body, dict) or type(body.get('enabled')) is not bool:
                raise ConsoleError('invalid_unlock_mode', 400)
            if self.running:
                raise ConsoleError('worker_running')
            if not self.status()['deviceAvailable']:
                raise ConsoleError('device_unavailable', 503)
            self.frame = None
            try:
                self.adapter.set_unlock_mode(body['enabled'])
            except Exception:
                raise ConsoleError('unlock_mode_failed', 503) from None
            self.unlock_mode = body['enabled']
            return self.status()

    def unlock_keepalive(self):
        with self.lock:
            if not self.unlock_mode or self.running:
                raise ConsoleError('unlock_mode_inactive')
            if not self.status()['deviceAvailable']:
                raise ConsoleError('device_unavailable', 503)
            try:
                return {'pinReady': self.adapter.keep_unlock_awake()}
            except Exception:
                raise ConsoleError('unlock_keepalive_failed', 503) from None

    def start(self, body=None):
        if not self.lock.acquire(blocking=False):
            raise ConsoleError('controller_busy')
        try:
            if self.running:
                raise ConsoleError('worker_running')
            if not self.status()['deviceAvailable']:
                raise ConsoleError('device_unavailable', 503)
            if self.unlock_mode:
                raise ConsoleError('unlock_mode_active')
            if body is None:body={}
            if not isinstance(body,dict) or set(body)-{'action','preset'}:
                raise ConsoleError('invalid_task',400)
            action=body.get('action','main')
            if action not in TASK_ACTIONS:
                raise ConsoleError('invalid_task_action',400)
            preset=body.get('preset','DEFAULT')
            if action=='classic' and (not isinstance(preset,str) or preset not in self.adapter.presets()):
                raise ConsoleError('invalid_preset',400)
            self.frame = None
            try:
                settings=dict(self.settings)
                settings.update(action=action,advanced=dict(self.advanced),preset=preset)
                if settings['mode']=='navigation' and action in ('main','classic'):
                    if not self.queue:
                        raise ConsoleError('queue_empty',400)
                    settings.update(queue=[dict(item) for item in self.queue],wait=self.queue_wait)
                self.adapter.prepare_task(settings, self.config)
            except ConsoleError:
                raise
            except Exception:
                raise ConsoleError('task_prepare_failed', 503) from None
            self.task_result = self.error_frame = self.failure_reason = None
            self.task_id = uuid4().hex
            self.active_action=action
            self.takeover_requested = self.manual_dirty = False
            self.pause_requested = self.stop_requested = False
            self.recent.append('Task started')
            self.worker = Thread(target=self._run_task, name='FGO-Web-Worker')
            self.worker.start()
            return self.status()
        finally:
            self.lock.release()

    def _run_task(self):
        outcome, reason, result = 'completed', None, None
        logger = logging.getLogger('fgo')
        logger.addHandler(self.recent)
        try:
            self.adapter.run_task()
        except ScriptStop as exc:
            reason = str(exc)
            outcome = ('stopped' if self.stop_requested else
                       'completed' if reason == 'Script Stopped: Stop Appointment Effected' else 'error')
        except Exception as exc:
            outcome, reason = 'error', str(exc)[:400]
        finally:
            logger.removeHandler(self.recent)
            try:
                result = self.adapter.task_result()
            except Exception:
                pass
            with self.lock:
                try:
                    self.adapter.finish_task()
                except Exception:
                    outcome, reason = 'error', 'task_cleanup_failed'
                if self.failure_reason:
                    outcome, reason = 'error', self.failure_reason
                elif self.manual_dirty:
                    outcome, reason = 'stopped', 'manual_restart_required'
                elif self.stop_requested and outcome == 'completed':
                    outcome, reason = 'stopped', 'stop_requested'
                if outcome == 'error':
                    try:
                        cached = self.adapter.cached_screenshot()
                        if cached:
                            self.error_frame = Frame(*cached, uuid4().hex, 'error-cached')
                    except Exception:
                        self.error_frame = None
                if self.active_action=='weekly' and outcome=='completed' and isinstance(result,dict):
                    try:
                        self._validate_weekly(result.get('queue'))
                    except Exception:
                        outcome,reason='error','invalid_weekly_queue'
                self.frame = None
                restart = self.manual_dirty or outcome == 'error'
                self.pause_requested = self.stop_requested = False
                self.takeover_requested = self.manual_dirty = False
                self.task_result = {'outcome':outcome, 'reason':reason, 'time':time.time(), 'result':result,
                                    'restartRequired':restart, 'errorScreenshotAvailable':self.error_frame is not None,
                                    'errorScreenshotTime':self.error_frame.captured_at if self.error_frame else None}
                self.recent.append('Task ' + outcome + (': ' + reason if reason else ''))

    def _validate_weekly(self,items):
        allowed={q['id'] for q in self.quests()}
        if not isinstance(items,list) or len(self.queue)+len(items)>100 or any(
                not isinstance(i,dict) or i.get('quest') not in allowed or
                type(i.get('times')) is not int or not 0<=i['times']<=1919810 for i in items):
            raise ValueError('Unsupported weekly queue')
        self.queue.extend(dict(i) for i in items)

    def request_stop(self):
        self.stop_requested = True
        self.frame = None
        self.adapter.stop_task()
        self.recent.append('Stop requested')

    def task_action(self, action, task_id=None):
        with self.lock:
            if not self.running or task_id != self.task_id:
                raise ConsoleError('stale_task')
            self.status()
            if action == 'stop':
                if not self.stop_requested:
                    self.request_stop()
            elif self.stop_requested:
                raise ConsoleError('worker_stopping')
            elif action in ('pause','takeover'):
                if not self.pause_requested:
                    self.adapter.pause_task()
                    self.pause_requested = True
                    self.recent.append('Pause requested')
                if action == 'takeover':
                    self.takeover_requested = True
            elif action in ('resume','release'):
                if not self.pause_requested or not self.adapter.paused:
                    raise ConsoleError('pause_not_acknowledged')
                if self.takeover_requested != (action == 'release'):
                    raise ConsoleError('use_matching_resume_action')
                if self.manual_dirty:
                    self.request_stop()
                else:
                    self.adapter.pause_task()
                    self.pause_requested = self.takeover_requested = False
                    self.recent.append('Task resumed')
            else:
                raise ConsoleError('invalid_task_action', 400)
            self.frame = None
            return self.status()

    def frame_owner(self):
        return (self.serial, self.task_id if self.running else None, self.takeover_requested)

    def capture_error(self):
        with self.lock:
            if self.error_frame is None:
                raise ConsoleError('error_screenshot_unavailable', 503)
            return self.error_frame

    def shutdown(self):
        if self.running:
            self.task_action('stop', self.task_id)
            self.worker.join()
        self.disconnect()

    def capture(self):
        with self.lock:
            if not self.status()['deviceAvailable']:
                self.frame = None
                raise ConsoleError('device_unavailable', 503)
            try:
                if self.running and not self.status()['manualReady']:
                    cached = self.adapter.cached_screenshot()
                    if cached is not None:
                        data, width, height, captured_at = cached
                        return Frame(data, width, height, captured_at, uuid4().hex, 'cached')
                    if self.frame is not None:
                        f = self.frame
                        return Frame(f.data, f.width, f.height, f.captured_at, f.identity, 'cached')
                    raise ConsoleError('screenshot_unavailable', 503)
                geometry = self.adapter.frame_geometry()
                data, width, height = self.adapter.screenshot()
                if geometry != self.adapter.frame_geometry():
                    self.frame = None
                    raise ConsoleError('geometry_changed', 409)
                self.frame = Frame(data, width, height, time.time(), uuid4().hex, 'live',
                                   geometry, time.monotonic() + 30, self.frame_owner(),
                                   small_preview=self.unlock_mode)
                return self.frame
            except ConsoleError:
                raise
            except Exception:
                self.frame = None
                raise ConsoleError('screenshot_unavailable', 503) from None


    def gesture(self, body, mapped=False):
        with self.lock:
            if mapped and self.unlock_mode:
                raise ConsoleError('unlock_mode_active')
            state = self.status()
            if not state['deviceAvailable']:
                self.frame = None
                raise ConsoleError('device_unavailable', 503)
            if not state['manualReady']:
                raise ConsoleError('worker_running')
            if not isinstance(body, dict) or body.get('type') not in ('tap', 'swipe'):
                raise ConsoleError('invalid_gesture', 400)
            f = self.frame
            if (f is None or body.get('frame_id') != f.identity or
                    time.monotonic() >= f.expires_at or f.owner != self.frame_owner()):
                raise ConsoleError('stale_frame')
            def point(value):
                if (not isinstance(value, list) or len(value) != 2 or
                        any(type(v) is not int for v in value) or
                        not (0 <= value[0] < f.width and 0 <= value[1] < f.height)):
                    raise ConsoleError('invalid_coordinates', 400)
                return tuple(value)
            start = point(body.get('start'))
            end = point(body.get('end')) if body['type'] == 'swipe' else None
            if end == start:
                raise ConsoleError('invalid_coordinates', 400)
            # Single-use frame, including failures; the client must refresh.
            self.frame = None
            try:
                if self.adapter.frame_geometry() != f.geometry:
                    raise ConsoleError('geometry_changed')
                if self.running:
                    self.manual_dirty = True
                if end is None:
                    self.adapter.tap(start)
                else:
                    self.adapter.swipe(start, end)
            except ConsoleError:
                raise
            except Exception:
                raise ConsoleError('gesture_failed', 503) from None
            return {'accepted': True}


def create_app(controller):
    app = Flask(__name__, static_folder=None)
    app.config['MAX_CONTENT_LENGTH'] = 16384

    @app.before_request
    def local_console_only():
        # No user-entered credential. This service must remain loopback-only.
        # Reject rebinding, cross-site requests and simple form submissions.
        host = request.host.lower().split(':', 1)[0]
        if request.remote_addr != '127.0.0.1' or host not in ('127.0.0.1', 'localhost'):
            return jsonify(error='local_only'), 403
        origin = request.headers.get('Origin')
        if origin is not None and origin != request.host_url.rstrip('/'):
            return jsonify(error='cross_origin'), 403
        if request.path != '/' and request.headers.get('X-FGO-Console') != '1':
            return jsonify(error='console_header_required'), 403

    @app.after_request
    def security_headers(response):
        response.headers['Cache-Control'] = 'no-store'
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['X-Frame-Options'] = 'DENY'
        response.headers['Referrer-Policy'] = 'no-referrer'
        response.headers['Content-Security-Policy'] = "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; img-src blob: data:"
        return response

    @app.errorhandler(ConsoleError)
    def handle_error(error):
        return jsonify(error=error.code), error.status

    @app.get('/')
    def index():
        return Response(Path(__file__).with_name('fgoHeadless.html').read_text(encoding='utf-8'),
                        mimetype='text/html')

    @app.get('/api/status')
    def status():
        return jsonify(controller.status())

    @app.get('/api/devices')
    def devices():
        return jsonify(devices=controller.devices())

    @app.get('/api/quests')
    def quests():
        return jsonify(quests=controller.quests())

    @app.post('/api/queue')
    def queue():
        return jsonify(controller.configure_queue(request.get_json(silent=True)))

    @app.get('/api/screenshot')
    def screenshot():
        return image_response(controller.capture(), jpeg=request.headers.get('Accept') == 'image/jpeg')

    @app.get('/api/error-screenshot')
    def error_screenshot():
        return image_response(controller.capture_error())

    def image_response(frame, jpeg=False):
        data, mimetype = frame.data, 'image/png'
        if jpeg:
            # Browser preview only: leave the lossless frame and OCR untouched.
            import cv2
            import numpy as np
            decoded = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)
            if decoded is not None:
                if frame.small_preview:
                    scale = min(1, 960 / max(decoded.shape[:2]))
                    if scale < 1:
                        decoded = cv2.resize(decoded, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
                ok, encoded = cv2.imencode('.jpg', decoded, [cv2.IMWRITE_JPEG_QUALITY, 75 if frame.small_preview else 90])
                if ok:
                    data, mimetype = encoded.tobytes(), 'image/jpeg'
        return Response(data, mimetype=mimetype, headers={
            'X-Frame-Id': frame.identity,
            'X-Frame-Width': str(frame.width),
            'X-Frame-Height': str(frame.height),
            'X-Frame-Time': str(frame.captured_at),
            'X-Frame-Source': frame.source,
        })

    @app.post('/api/gesture')
    def gesture():
        return jsonify(controller.gesture(request.get_json(silent=True)))

    @app.post('/api/task/settings')
    def settings():
        return jsonify(controller.configure(request.get_json(silent=True)))

    @app.get('/api/advanced')
    def advanced():
        with controller.lock:
            from fgoConst import KEYMAP
            return jsonify(settings=dict(controller.advanced),presets=controller.adapter.presets(),keys=list(KEYMAP))

    @app.post('/api/advanced')
    def advanced_settings():
        return jsonify(controller.configure_advanced(request.get_json(silent=True)))

    @app.get('/api/advanced/preset')
    def read_teamup():
        from fgoWebTeamup import read_preset
        with controller.lock:
            try:
                return jsonify(data=read_preset(request.args.get('name','DEFAULT')))
            except Exception:
                raise ConsoleError('invalid_preset',400) from None

    @app.post('/api/advanced/preset')
    def write_teamup():
        from fgoWebTeamup import save_preset
        with controller.lock:
            if controller.running:
                raise ConsoleError('worker_running')
            body=request.get_json(silent=True)
            if not isinstance(body,dict) or set(body)!={'name','data'}:
                raise ConsoleError('invalid_preset',400)
            try:
                return jsonify(name=save_preset(body['name'],body['data']))
            except ValueError:
                raise ConsoleError('invalid_preset',400) from None
            except Exception:
                raise ConsoleError('preset_save_failed',503) from None

    @app.post('/api/advanced/key')
    def mapped_key():
        from fgoConst import KEYMAP
        body=request.get_json(silent=True)
        if not isinstance(body,dict) or not isinstance(body.get('key'),str) or body['key'] not in KEYMAP:
            raise ConsoleError('invalid_key',400)
        return jsonify(controller.gesture({'type':'tap','frame_id':body.get('frame_id'),'start':list(KEYMAP[body['key']])}, mapped=True))

    @app.post('/api/advanced/ratio')
    def ratio():
        return jsonify(controller.ratio(request.get_json(silent=True)))

    @app.post('/api/advanced/stop-after')
    def stop_after():
        return jsonify(controller.stop_after(request.get_json(silent=True)))

    @app.post('/api/task/<action>')
    def task(action):
        if action not in ('start', 'pause', 'resume', 'stop', 'takeover', 'release'):
            raise ConsoleError('invalid_task_action', 400)
        body = request.get_json(silent=True)
        if action=='start':
            if not isinstance(body,dict):
                raise ConsoleError('invalid_task',400)
            return jsonify(controller.start(body))
        return jsonify(controller.task_action(action, body.get('task_id') if isinstance(body, dict) else None))

    @app.post('/api/unlock-mode')
    def unlock_mode():
        return jsonify(controller.set_unlock_mode(request.get_json(silent=True)))

    @app.post('/api/unlock-keepalive')
    def unlock_keepalive():
        return jsonify(controller.unlock_keepalive())

    @app.post('/api/connect')
    def connect():
        body = request.get_json(silent=True)
        return jsonify(controller.connect(body.get('serial') if isinstance(body, dict) else None))

    @app.post('/api/disconnect')
    def disconnect():
        return jsonify(controller.disconnect())

    return app


class AndroidAdapter:
    """Load the existing Android/core adapter lazily; no ADB at server startup."""
    def __init__(self):
        self.device = None
        self._enumerator = None
        self.unlock_mode = False

    def devices(self):
        # Reuse only the ADB client; query the device list afresh every time.
        from fgoAndroid import ADB
        try:
            if self._enumerator is None:
                self._enumerator = ADB()
            return [serial for serial, _ in self._enumerator.devices('device')]
        except Exception:
            self._enumerator = None
            raise

    def connect(self, serial):
        import fgoDevice
        self.unlock_mode = False
        self.device = fgoDevice.Device(serial)
        fgoDevice.device = self.device
        from fgoDetect import Detect, XDetect
        Detect.cache = XDetect.cache = None

    @property
    def available(self):
        if self.device is None:
            return False
        # Airtest initializes its touch server on first touch. Do not send a
        # gesture just to check connection; use the authorized ADB device list.
        return bool(self.device.name and self.device.name in self.devices())

    @staticmethod
    def encode(frame):
        import cv2
        height, width = frame.shape[:2]
        ok, encoded = cv2.imencode('.png', frame.copy())
        if not ok:
            raise RuntimeError('PNG encoding failed')
        return encoded.tobytes(), width, height

    def unlock_adb(self, *args):
        import subprocess
        return subprocess.check_output(['adb', '-s', self.device.name, *args], timeout=15, stderr=subprocess.DEVNULL)

    def set_unlock_mode(self, enabled):
        if enabled:
            self.unlock_adb('shell', 'input', 'keyevent', 'KEYCODE_WAKEUP')
            time.sleep(1)
            policy = self.unlock_adb('shell', 'dumpsys', 'window', 'policy')
            if b'showing=true' in policy:
                if not self.pin_ready():
                    self.unlock_adb('shell', 'input', 'keyevent', 'KEYCODE_MENU')
                    time.sleep(1)
        self.unlock_mode = enabled

    def pin_ready(self):
        return b'bouncerShowing: true' in self.unlock_adb('shell', 'dumpsys', 'activity', 'service', 'com.android.systemui')

    def keep_unlock_awake(self):
        if not self.unlock_mode or not self.pin_ready():
            return False
        self.unlock_adb('shell', 'input', 'keyevent', 'KEYCODE_SHIFT_LEFT')
        return True

    def screenshot(self):
        if self.unlock_mode:
            import struct
            data = self.unlock_adb('exec-out', 'screencap', '-p')
            if not data.startswith(b'\x89PNG\r\n\x1a\n'):
                raise RuntimeError('Invalid PNG')
            width, height = struct.unpack('>II', data[16:24])
            return data, width, height
        return self.encode(self.device.screenshot())

    def quests(self):
        from fgoMetadata import quest
        from xml.etree import ElementTree
        root=ElementTree.parse(Path(__file__).with_name('fgoI18n.zh.ts')).getroot()
        labels={m.findtext('source'):m.findtext('translation') for c in root.findall('context')
                if c.findtext('name')=='quest' for m in c.findall('message')}
        result=[]
        for q in quest:
            key='-'.join(map(str,q))
            chapter='-'.join(map(str,q[:2]))
            result.append({'id':key,'label':(labels.get(chapter) or chapter)+' / '+(labels.get(key) or key)})
        return result

    def prepare_task(self, settings, config):
        import fgoKernel as kernel
        self.kernel = kernel
        kernel.schedule.reset()
        kernel.fuse.reset()
        from fgoDetect import Detect, XDetect
        Detect.cache = XDetect.cache = None
        action=settings.get('action','main')
        advanced=settings.get('advanced',{})
        kernel.schedule.stopLater(settings['repeat'] if settings['mode']=='manual' and action in ('main','classic') else 0)
        kernel.schedule.stopOnDefeated(advanced.get('stopOnDefeated',True))
        kernel.schedule.stopOnKizunaReisou(advanced.get('stopOnKizunaReisou',True))
        kernel.schedule.stopOnSpecialDrop(advanced.get('specialDrop',0))
        self.action=action
        self.returned=None
        if action in ('main','classic'):
            queue=[(tuple(map(int,item['quest'].split('-'))),item['times']) for item in settings.get('queue',[])]
            self.operation = kernel.Operation(queue,wait=settings.get('wait',True),appleTotal=settings['appleTotal'], appleKind=settings['appleKind'])
            self.operation.teamIndex = settings['teamIndex']
            self.operation.autoFormation=advanced.get('autoFormation',False)
            if action=='classic':
                from fgoWebTeamup import read_preset
                for key,value in read_preset(settings['preset']).items():
                    setattr(kernel.ClassicTurn,key,value)
                self.operation.battleClass=lambda:kernel.Battle(kernel.ClassicTurn)
        elif action=='battle':
            self.operation=kernel.Battle()
        else:
            self.operation={'fp':kernel.fpSummon,'lottery':kernel.lottery,'mail':kernel.mail,
                'synthesis':kernel.synthesis,'history':kernel.summonHistory,'bench':kernel.bench,
                'weekly':kernel.weeklyMission}[action]

    def run_task(self):
        self.returned=self.operation()

    def task_result(self):
        if self.action=='weekly' and self.returned is not None:
            return {'queue':[{'quest':'-'.join(map(str,q)),'times':n} for q,n in self.returned]}
        result=getattr(self.operation,'result',None)
        return result if result is not None else self.returned

    def stop_after(self,count):
        self.kernel.schedule.stopLater(count)

    def ratio(self,action):
        if action=='force':
            self.device.invoke169()
        else:
            self.device.revoke169()
            self.device.I.adjustOffset()

    def presets(self):
        from fgoWebTeamup import preset_names
        return preset_names()

    def finish_task(self):
        self.kernel.fuse.reset()
        self.kernel.schedule.reset()

    def pause_task(self):
        self.kernel.schedule.pause()

    @property
    def paused(self):
        return self.kernel.schedule.paused_at_checkpoint

    def stop_task(self):
        self.kernel.schedule.stop('Web Stop')

    def frame_geometry(self):
        android = self.device.I
        if self.unlock_mode:
            return ('unlock', android.adb.get_display_info()['orientation'], android.adb.shell('wm size'))
        return (tuple(android.render), tuple(android.border), android.scale,
                android.rotation_watcher.current_orientation)

    def tap(self, point):
        if self.unlock_mode:
            self.unlock_adb('shell', 'input', 'tap', *map(str, point))
            return
        self.device.I.touch(point)

    def swipe(self, start, end):
        if self.unlock_mode:
            self.unlock_adb('shell', 'input', 'swipe', *map(str, start + end), '300')
            return
        self.device.I.swipe(start, end)

    def cached_screenshot(self):
        # Only consult already captured worker frames, never the live adapter.
        import sys
        detect = sys.modules.get('fgoDetect')
        if detect is None:
            return None
        cache = detect.Detect.cache
        if cache is None:
            return None
        return (*self.encode(cache.im), cache.time)

    def disconnect(self):
        if self.device is not None:
            import fgoDevice
            # Release host-side Airtest resources, not the Android app or ADB server.
            self.device.I.disconnect()
            fgoDevice.device = fgoDevice.Device()
            self.device = None


def main():
    parser = argparse.ArgumentParser(description='Private FGO-py headless console')
    parser.add_argument('--port', type=int, default=15000)
    args = parser.parse_args()
    os.chdir(Path(__file__).resolve().parent)
    os.environ.setdefault('MPLBACKEND', 'Agg')
    os.environ['FGO_HEADLESS'] = '1'
    Path('fgoLog').mkdir(exist_ok=True)
    with acquire():
        from fgoConfig import Config
        controller = Controller(AndroidAdapter(), Config())
        app = create_app(controller)
        print('Local-only console (no access key)', flush=True)
        try:
            app.run(host='127.0.0.1', port=args.port, use_reloader=False, debug=False, threaded=True)
        finally:
            controller.shutdown()


if __name__ == '__main__':
    main()
