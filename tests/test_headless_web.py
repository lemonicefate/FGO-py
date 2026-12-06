import unittest

from fgoHeadless import Controller, create_app


class FakeAdapter:
    def __init__(self):
        self.serial = None
        self.online = True
        self.geometry = (1280, 720, 0)
        self.gestures = []
        from threading import Event
        from fgoSchedule import Schedule
        self.schedule = Schedule()
        self.finish = Event()
        self.prepared = []
        self.advanced_calls = []
        self.checkpoint = Event()
        self.checkpoint.set()
        self.fail = Event()

    def quests(self):
        return [{'id':'1-2-3-0','label':'Fixture A'}, {'id':'1-2-4-0','label':'Fixture B'}]

    def devices(self):
        return ['fixture-1']

    def connect(self, serial):
        self.serial = serial

    def disconnect(self):
        self.serial = None

    def screenshot(self):
        return b'fixture-png', 1280, 720

    def cached_screenshot(self):
        return b'cached-png', 1280, 720, 1234.0

    def prepare_task(self, settings, config):
        self.schedule.reset()
        self.finish.clear()
        self.fail.clear()
        self.prepared.append(dict(settings))

    def run_task(self):
        import time
        while not self.finish.is_set():
            if self.checkpoint.is_set():
                self.schedule.checkSuspend()
            self.schedule.checkStop()
            if self.fail.is_set():
                from fgoSchedule import ScriptStop
                raise ScriptStop('Fused')
            time.sleep(.005)

    def task_result(self):
        return {'battle': 2}

    def finish_task(self):
        self.schedule.reset()

    def pause_task(self):
        self.schedule.pause()

    @property
    def paused(self):
        return self.schedule.paused_at_checkpoint

    def stop_task(self):
        self.schedule.stop('Web Stop')

    def stop_after(self,count):
        self.schedule.stopLater(count)
        self.advanced_calls.append(('stop_after',count))

    def ratio(self,action):
        self.advanced_calls.append(('ratio',action))

    def presets(self):
        return ['DEFAULT','Fixture']

    def frame_geometry(self):
        return self.geometry

    def tap(self, point):
        self.gestures.append(('tap', point))

    def swipe(self, start, end):
        self.gestures.append(('swipe', start, end))

    @property
    def available(self):
        return self.serial is not None and self.online


class EnumerationTests(unittest.TestCase):
    def test_unlock_wakes_and_opens_lock_screen_without_screenshot(self):
        from unittest.mock import Mock, patch
        from fgoHeadless import AndroidAdapter
        adapter = AndroidAdapter()
        adapter.unlock_adb = Mock(side_effect=[b'', b'showing=true', b'bouncerShowing: false', b''])
        with patch('fgoHeadless.time.sleep'):
            adapter.set_unlock_mode(True)
        adapter.unlock_adb.assert_any_call('shell','input','keyevent','KEYCODE_MENU')
        self.assertTrue(adapter.unlock_mode)

    def test_keepalive_does_not_send_keys_after_unlock(self):
        from unittest.mock import Mock
        from fgoHeadless import AndroidAdapter
        adapter = AndroidAdapter()
        adapter.unlock_adb = Mock()
        self.assertFalse(adapter.keep_unlock_awake())
        adapter.unlock_adb.assert_not_called()
        adapter.unlock_mode = True
        adapter.unlock_adb.side_effect = [b'bouncerShowing: true', b'', b'bouncerShowing: false']
        self.assertTrue(adapter.keep_unlock_awake())
        self.assertFalse(adapter.keep_unlock_awake())
        self.assertEqual(adapter.unlock_adb.call_count, 3)
        adapter.unlock_adb.assert_any_call('shell','input','keyevent','KEYCODE_SHIFT_LEFT')

    def test_reuses_client_but_never_caches_device_list(self):
        from unittest.mock import Mock, patch
        from types import SimpleNamespace
        from fgoHeadless import AndroidAdapter
        first = Mock()
        first.devices.side_effect = [[('fixture-1', 'device')], [], OSError('ADB unavailable')]
        second = Mock()
        second.devices.return_value = [('fixture-1', 'device')]
        factory = Mock(side_effect=[first, second])
        with patch.dict('sys.modules', {'fgoAndroid': SimpleNamespace(ADB=factory)}):
            adapter = AndroidAdapter()
            adapter.device = SimpleNamespace(name='fixture-1')
            self.assertTrue(adapter.available)
            self.assertFalse(adapter.available)
            self.assertEqual(factory.call_count, 1)
            with self.assertRaises(OSError):
                adapter.devices()
            self.assertIsNone(adapter._enumerator)
            self.assertTrue(adapter.available)
            self.assertEqual(factory.call_count, 2)
            self.assertEqual(first.devices.call_count, 3)
            first.devices.assert_called_with('device')
            second.devices.assert_called_once_with('device')


class ConsoleTests(unittest.TestCase):
    def setUp(self):
        self.adapter = FakeAdapter()
        self.controller = Controller(self.adapter)
        self.client = create_app(self.controller).test_client()
        self.auth = {'X-FGO-Console': '1'}

    def test_completed_task_rejects_late_controls_while_worker_exits(self):
        from unittest.mock import Mock
        self.client.post('/api/connect', headers=self.auth, json={'serial': 'fixture-1'})
        self.controller.worker = Mock()
        self.controller.worker.is_alive.return_value = True
        self.controller.task_id = 'finished-task'
        self.controller.active_action = 'main'
        self.controller.task_result = {'outcome': 'completed'}
        self.adapter.pause_task = Mock()
        self.adapter.stop_task = Mock()
        self.adapter.stop_after = Mock()
        for action in ('pause', 'takeover', 'stop', 'resume', 'release'):
            reply = self.client.post('/api/task/' + action, headers=self.auth,
                                     json={'task_id': 'finished-task'})
            self.assertEqual(reply.status_code, 409, action)
            self.assertEqual(reply.json['error'], 'stale_task')
        reply = self.client.post('/api/advanced/stop-after', headers=self.auth,
                                 json={'task_id': 'finished-task', 'count': 1})
        self.assertEqual(reply.status_code, 409)
        self.assertEqual(reply.json['error'], 'stale_task')
        state = self.client.get('/api/status', headers=self.auth).json
        self.assertFalse(state['running'])
        self.assertEqual(state['state'], 'idle')
        self.adapter.pause_task.assert_not_called()
        self.adapter.stop_task.assert_not_called()
        self.adapter.stop_after.assert_not_called()

    def test_authorized_device_selection_and_disconnect(self):
        self.assertEqual(self.client.get('/').status_code, 200)
        self.assertEqual(self.client.get('/api/devices').status_code, 403)
        self.assertEqual(self.client.get('/api/devices', headers=self.auth).json,
                         {'devices': ['fixture-1']})
        self.assertEqual(self.client.get('/api/status', headers=self.auth).json['state'],
                         'disconnected')
        self.assertEqual(self.client.post('/api/connect', json={'serial': 'fixture-1'}).status_code, 403)
        reply = self.client.post('/api/connect', headers=self.auth, json={'serial': 'fixture-1'})
        self.assertEqual(reply.status_code, 200)
        self.assertEqual(reply.json['state'], 'idle')
        self.assertEqual(reply.json['device'], 'fixture-1')
        self.assertEqual(self.client.post('/api/disconnect', headers=self.auth).json['state'],
                         'disconnected')


    def test_local_only_and_cross_origin_guards(self):
        self.assertEqual(self.client.get('/api/status', headers=self.auth).status_code, 200)
        self.assertEqual(self.client.get('/api/status', headers=self.auth,
                            environ_overrides={'REMOTE_ADDR': '192.0.2.1'}).status_code, 403)
        self.assertEqual(self.client.get('/api/status', headers={**self.auth, 'Host': 'example.test'}).status_code, 403)
        for origin in ('https://example.test', 'null'):
            self.assertEqual(self.client.post('/api/connect', json={'serial': 'fixture-1'},
                                headers={**self.auth, 'Origin': origin}).status_code, 403)
        self.assertIsNone(self.adapter.serial)
        self.assertEqual(self.client.post('/api/connect', json={'serial': 'fixture-1'},
                            headers={**self.auth, 'Origin': 'http://localhost'}).status_code, 200)

    def test_duplicate_or_unavailable_device_cannot_replace_owned_device(self):
        url = '/api/connect'
        def connect(serial):
            return self.client.post(url, headers=self.auth, json={'serial': serial})
        self.assertEqual(connect('unlisted').status_code, 400)
        self.assertEqual(connect('fixture-1').status_code, 200)
        self.assertEqual(connect('fixture-1').status_code, 409)
        self.adapter.online = False
        self.assertEqual(self.client.get('/api/status', headers=self.auth).json['state'], 'disconnected')
        self.assertEqual(connect('fixture-1').status_code, 409)
        self.client.post('/api/disconnect', headers=self.auth)
        self.assertEqual(connect('fixture-1').status_code, 503)
        self.assertIsNone(self.client.get('/api/status', headers=self.auth).json['device'])

    def test_api_is_allowlisted_and_no_secret_in_page(self):
        self.assertNotIn(b'fixture-token', self.client.get('/').data)
        self.assertEqual(self.client.post('/api/run/main', headers=self.auth).status_code, 404)
        self.assertEqual(self.client.post('/api/exec', headers=self.auth).status_code, 404)
        self.assertEqual(self.client.get('/api/status', headers=self.auth).headers['Cache-Control'], 'no-store')

    def test_exclusive_process_lease(self):
        import tempfile
        from pathlib import Path
        from fgoLease import acquire
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'console.lock'
            with acquire(path):
                with self.assertRaises(RuntimeError):
                    acquire(path)
            with acquire(path):
                pass


    def test_on_demand_screenshot_has_current_frame_identity(self):
        url = '/api/screenshot'
        self.assertEqual(self.client.get(url).status_code, 403)
        self.assertEqual(self.client.get(url, headers=self.auth).status_code, 503)
        self.client.post('/api/connect', headers=self.auth, json={'serial': 'fixture-1'})
        first = self.client.get(url, headers=self.auth)
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.mimetype, 'image/png')
        self.assertEqual(first.data, b'fixture-png')
        self.assertEqual(first.headers['X-Frame-Width'], '1280')
        self.assertEqual(first.headers['X-Frame-Height'], '720')
        self.assertEqual(first.headers['X-Frame-Source'], 'live')
        self.assertGreater(float(first.headers['X-Frame-Time']), 0)
        second = self.client.get(url, headers=self.auth)
        self.assertNotEqual(first.headers['X-Frame-Id'], second.headers['X-Frame-Id'])
        self.client.post('/api/disconnect', headers=self.auth)
        self.assertEqual(self.client.get(url, headers=self.auth).status_code, 503)


    def test_jpeg_preview_preserves_dimensions_and_frame_identity(self):
        import cv2
        import numpy as np
        from unittest.mock import patch
        im = np.random.default_rng(1).integers(0, 256, (720, 1280, 3), dtype=np.uint8)
        ok, png = cv2.imencode('.png', im)
        self.assertTrue(ok)
        self.client.post('/api/connect', headers=self.auth, json={'serial':'fixture-1'})
        with patch.object(self.adapter, 'screenshot', return_value=(png.tobytes(), 1280, 720)):
            preview = self.client.get('/api/screenshot', headers={**self.auth, 'Accept':'image/jpeg'})
            self.assertEqual(preview.mimetype, 'image/jpeg')
            decoded = cv2.imdecode(np.frombuffer(preview.data, np.uint8), cv2.IMREAD_COLOR)
            self.assertEqual(decoded.shape, im.shape)
            self.assertLess(len(preview.data), len(png))
            self.assertEqual(preview.headers['X-Frame-Id'], self.controller.frame.identity)
            self.assertEqual(self.controller.frame.data, png.tobytes())
            self.assertEqual(preview.headers['X-Frame-Source'], 'live')
            body = {'type':'tap', 'frame_id':preview.headers['X-Frame-Id'], 'start':[100,100]}
            self.assertEqual(self.client.post('/api/gesture', headers=self.auth, json=body).status_code, 200)
            original = self.client.get('/api/screenshot', headers=self.auth)
            self.assertEqual(original.mimetype, 'image/png')
            self.assertEqual(original.data, png.tobytes())

    def test_unlock_preview_is_small_but_touch_coordinates_remain_native(self):
        import cv2
        import numpy as np
        from unittest.mock import Mock, patch
        im = np.zeros((2560, 1440, 3), dtype=np.uint8)
        ok, png = cv2.imencode('.png', im)
        self.assertTrue(ok)
        self.connect_and_capture()
        self.adapter.set_unlock_mode = Mock()
        self.client.post('/api/unlock-mode', headers=self.auth, json={'enabled':True})
        with patch.object(self.adapter, 'screenshot', return_value=(png.tobytes(), 1440, 2560)):
            preview = self.client.get('/api/screenshot', headers={**self.auth, 'Accept':'image/jpeg'})
            decoded = cv2.imdecode(np.frombuffer(preview.data, np.uint8), cv2.IMREAD_COLOR)
            self.assertEqual(decoded.shape[:2], (960, 540))
            self.assertEqual(preview.headers['X-Frame-Width'], '1440')
            self.assertEqual(preview.headers['X-Frame-Height'], '2560')
            body = {'type':'tap', 'frame_id':preview.headers['X-Frame-Id'], 'start':[1000,2000]}
            self.assertEqual(self.client.post('/api/gesture', headers=self.auth, json=body).status_code, 200)
            self.assertEqual(self.adapter.gestures[-1], ('tap', (1000,2000)))

    def test_jpeg_cached_preview_and_lossless_error_response(self):
        import cv2
        import numpy as np
        from unittest.mock import patch
        from fgoHeadless import Frame
        im = np.zeros((720, 1280, 3), dtype=np.uint8)
        ok, png = cv2.imencode('.png', im)
        self.assertTrue(ok)
        data = png.tobytes()
        headers = {**self.auth, 'Accept':'image/jpeg'}
        cached = Frame(data, 1280, 720, 1234., 'cached-id', 'cached')
        error = Frame(data, 1280, 720, 1234., 'error-id', 'error-cached')
        with patch.object(self.controller, 'capture', return_value=cached), patch.object(self.controller, 'capture_error', return_value=error):
            preview = self.client.get('/api/screenshot', headers=headers)
            self.assertEqual(preview.mimetype, 'image/jpeg')
            self.assertEqual(preview.headers['X-Frame-Source'], 'cached')
            self.assertEqual(preview.headers['X-Frame-Id'], 'cached-id')
            self.assertEqual(float(preview.headers['X-Frame-Time']), 1234.)
            failure = self.client.get('/api/error-screenshot', headers=headers)
            self.assertEqual(failure.mimetype, 'image/png')
            self.assertEqual(failure.data, data)
            self.assertEqual(failure.headers['X-Frame-Source'], 'error-cached')

    def connect_and_capture(self):
        self.client.post('/api/connect', headers=self.auth, json={'serial': 'fixture-1'})
        return self.client.get('/api/screenshot', headers=self.auth).headers['X-Frame-Id']

    def test_unlock_keepalive_is_only_available_in_unlock_mode(self):
        from unittest.mock import Mock
        self.connect_and_capture()
        self.adapter.set_unlock_mode = Mock()
        self.adapter.keep_unlock_awake = Mock(return_value=True)
        url = '/api/unlock-keepalive'
        self.assertEqual(self.client.post(url, headers=self.auth, json={}).status_code, 409)
        self.adapter.keep_unlock_awake.assert_not_called()
        self.client.post('/api/unlock-mode', headers=self.auth, json={'enabled': True})
        response = self.client.post(url, headers=self.auth, json={})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json['pinReady'])
        self.adapter.keep_unlock_awake.assert_called_once_with()
        self.client.post('/api/unlock-mode', headers=self.auth, json={'enabled': False})
        self.assertEqual(self.client.post(url, headers=self.auth, json={}).status_code, 409)

    def test_manual_unlock_roundtrip(self):
        from unittest.mock import Mock
        old = self.connect_and_capture()
        self.adapter.set_unlock_mode = Mock()
        reply = self.client.post('/api/unlock-mode', headers=self.auth, json={'enabled': True})
        self.assertEqual(reply.status_code, 200)
        self.assertTrue(reply.json['unlockMode'])
        self.adapter.set_unlock_mode.assert_called_once_with(True)
        self.assertEqual(self.client.post('/api/gesture', headers=self.auth, json={'type':'tap','frame_id':old,'start':[1,2]}).status_code, 409)
        self.adapter.screenshot = lambda: (b'portrait', 1440, 2560)
        frame = self.client.get('/api/screenshot', headers=self.auth)
        self.assertEqual(frame.headers['X-Frame-Height'], '2560')
        self.assertEqual(self.client.post('/api/gesture', headers=self.auth, json={'type':'tap','frame_id':frame.headers['X-Frame-Id'],'start':[100,2000]}).status_code, 200)
        self.assertEqual(self.adapter.gestures[-1], ('tap',(100,2000)))
        self.assertEqual(self.client.post('/api/task/start', headers=self.auth, json={}).status_code, 409)
        reply = self.client.post('/api/unlock-mode', headers=self.auth, json={'enabled':False})
        self.assertFalse(reply.json['unlockMode'])
        self.adapter.set_unlock_mode.assert_called_with(False)

    def test_idle_gestures_require_current_single_use_frame(self):
        frame = self.connect_and_capture()
        body = {'type': 'tap', 'frame_id': frame, 'start': [1279, 719]}
        self.assertEqual(self.client.post('/api/gesture', json=body).status_code, 403)
        self.assertEqual(self.client.post('/api/gesture', headers=self.auth, json=body).status_code, 200)
        self.assertEqual(self.adapter.gestures, [('tap', (1279, 719))])
        self.assertEqual(self.client.post('/api/gesture', headers=self.auth, json=body).status_code, 409)
        body = {'type': 'swipe', 'frame_id': self.client.get('/api/screenshot', headers=self.auth).headers['X-Frame-Id'],
                'start': [1, 2], 'end': [900, 500]}
        self.assertEqual(self.client.post('/api/gesture', headers=self.auth, json=body).status_code, 200)
        self.assertEqual(self.adapter.gestures[-1], ('swipe', (1, 2), (900, 500)))

    def test_gesture_rejects_malformed_and_stale_or_rotated_frame(self):
        frame = self.connect_and_capture()
        for point in ([1280, 0], [-1, 2], [True, 2], [1.5, 2], [1], '1,2'):
            body = {'type': 'tap', 'frame_id': frame, 'start': point}
            self.assertEqual(self.client.post('/api/gesture', headers=self.auth, json=body).status_code, 400)
        body = {'type': 'tap', 'frame_id': frame, 'start': [100, 100]}
        self.adapter.geometry = (720, 1280, 1)
        self.assertEqual(self.client.post('/api/gesture', headers=self.auth, json=body).status_code, 409)
        frame = self.client.get('/api/screenshot', headers=self.auth).headers['X-Frame-Id']
        body['frame_id'] = frame
        from unittest.mock import patch
        with patch('fgoHeadless.time.monotonic', return_value=self.controller.frame.expires_at + 1):
            self.assertEqual(self.client.post('/api/gesture', headers=self.auth, json=body).status_code, 409)
        self.assertEqual(self.adapter.gestures, [])

    def test_concurrent_gestures_and_worker_are_rejected(self):
        from concurrent.futures import ThreadPoolExecutor
        from unittest.mock import Mock
        frame = self.connect_and_capture()
        body = {'type': 'tap', 'frame_id': frame, 'start': [10, 20]}
        app = self.client.application
        def submit():
            return app.test_client().post('/api/gesture', headers=self.auth, json=body).status_code
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(lambda _: submit(), range(2))), [200, 409])
        frame = self.client.get('/api/screenshot', headers=self.auth).headers['X-Frame-Id']
        body['frame_id'] = frame
        self.controller.worker = Mock()
        self.controller.worker.is_alive.return_value = True
        self.assertEqual(submit(), 409)
        self.controller.worker = None
        self.adapter.online = False
        self.assertEqual(submit(), 503)
        self.assertEqual(len(self.adapter.gestures), 1)


    def test_task_settings_lifecycle_and_restart(self):
        import time
        self.connect_and_capture()
        def post(action, body=None):
            return self.client.post('/api/task/' + action, headers=self.auth, json=body if body is not None else ({} if action=='start' else {'task_id':self.controller.task_id}))
        def status():
            return self.client.get('/api/status', headers=self.auth).json
        def wait(state):
            deadline = time.monotonic() + 2
            while time.monotonic() < deadline:
                s = status()
                if s['state'] == state:
                    return s
                time.sleep(.01)
            self.fail(f'Expected {state}, got {status()}')
        settings = {'mode':'manual','teamIndex':3,'repeat':2,'appleKind':1,'appleTotal':0}
        for bad in ({'repeat':True}, {'teamIndex':16}, {'appleKind':5}, {'mode':'unknown'}):
            self.assertEqual(post('settings', bad).status_code, 400)
        self.assertEqual(post('settings', settings).status_code, 200)
        try:
            self.assertEqual(post('start').status_code, 200)
            self.assertEqual(wait('running')['settings'], settings)
            self.assertEqual(post('start').status_code, 409)
            self.assertEqual(post('settings', settings).status_code, 409)
            self.assertEqual(self.client.post('/api/disconnect', headers=self.auth).status_code, 409)
            shot = self.client.get('/api/screenshot', headers=self.auth)
            self.assertEqual(shot.headers['X-Frame-Source'], 'cached')
            self.assertEqual(shot.data, b'cached-png')
            self.assertEqual(post('pause').status_code, 200)
            self.assertFalse(wait('paused')['manualReady'])
            self.assertEqual(post('resume').status_code, 200)
            wait('running')
            self.assertEqual(post('stop').status_code, 200)
            self.assertEqual(wait('idle')['taskResult']['outcome'], 'stopped')
            self.assertEqual(post('start').status_code, 200)
            self.adapter.finish.set()
            result = wait('idle')
            self.assertEqual(result['taskResult']['outcome'], 'completed')
            self.assertEqual(result['taskResult']['result'], {'battle':2})
            self.assertTrue(result['logs'])
            self.assertEqual([{k:s[k] for k in settings} for s in self.adapter.prepared], [settings, settings])
        finally:
            self.adapter.finish.set()
            if self.controller.running:
                self.adapter.stop_task()
                self.controller.worker.join(2)

    def test_takeover_checkpoint_and_dirty_release(self):
        import time
        self.connect_and_capture()
        def post(action, task=None):
            return self.client.post('/api/task/'+action, headers=self.auth,
                                    json={} if action=='start' else {'task_id':task or self.controller.task_id})
        def wait(state):
            deadline = time.monotonic()+2
            while time.monotonic()<deadline:
                s=self.controller.status()
                if s['state']==state:return s
                time.sleep(.01)
            self.fail(str(self.controller.status()))
        self.adapter.checkpoint.clear()
        try:
            self.assertEqual(post('start').status_code,200)
            old=self.controller.task_id
            self.assertEqual(post('takeover').json['state'],'pause_requested')
            self.assertFalse(self.controller.status()['manualReady'])
            self.assertEqual(post('release').status_code,409)
            self.adapter.checkpoint.set()
            wait('manual_takeover')
            self.assertEqual(post('release').status_code,200)
            wait('running')
            post('takeover')
            wait('manual_takeover')
            shot=self.client.get('/api/screenshot',headers=self.auth)
            self.assertEqual(shot.headers['X-Frame-Source'],'live')
            body={'type':'tap','frame_id':shot.headers['X-Frame-Id'],'start':[10,20]}
            self.assertEqual(self.client.post('/api/gesture',headers=self.auth,json=body).status_code,200)
            self.assertEqual(post('resume').status_code,409)
            self.assertEqual(post('release').status_code,200)
            self.assertTrue(wait('idle')['taskResult']['restartRequired'])
            post('start')
            self.assertEqual(post('stop',old).status_code,409)
            self.adapter.fail.set()
            s=wait('error_stopped')
            self.assertTrue(s['taskResult']['errorScreenshotAvailable'])
            self.assertEqual(self.client.get('/api/error-screenshot').status_code,403)
            self.assertEqual(self.client.get('/api/error-screenshot',headers=self.auth).data,b'cached-png')
            post('start')
            self.adapter.online=False
            wait('disconnected')
            self.assertEqual(self.controller.status()['taskResult']['reason'],'device_disconnected')
        finally:
            self.adapter.checkpoint.set()
            self.adapter.finish.set()
            if self.controller.running:
                self.adapter.stop_task()
                self.controller.worker.join(2)

    def test_supported_navigation_queue(self):
        self.connect_and_capture()
        get=lambda p:self.client.get('/api/'+p,headers=self.auth)
        post=lambda p,b:self.client.post('/api/'+p,headers=self.auth,json=b)
        self.assertEqual(get('quests').json['quests'],self.adapter.quests())
        self.assertEqual(get('status').json['settings']['mode'],'manual')
        self.assertEqual(post('task/settings',{'mode':'navigation'}).status_code,200)
        self.assertEqual(post('task/start',{}).status_code,400)
        a={'quest':'1-2-3-0','times':2}
        b={'quest':'1-2-4-0','times':0}
        self.assertEqual(post('queue',{'items':[{'quest':'unknown','times':1}],'wait':False}).status_code,400)
        self.assertEqual(post('queue',{'items':[dict(a,times=True)],'wait':False}).status_code,400)
        self.assertEqual(post('queue',{'items':[a,b],'wait':False}).status_code,200)
        self.assertEqual(post('queue',{'items':[b,a],'wait':True}).json['queue'],[b,a])
        self.assertEqual(post('queue',{'items':[a],'wait':False}).status_code,200)
        try:
            self.assertEqual(post('task/start',{}).status_code,200)
            self.assertEqual(self.adapter.prepared[-1]['queue'],[a])
            self.assertFalse(self.adapter.prepared[-1]['wait'])
            self.assertEqual(post('queue',{'items':[],'wait':False}).status_code,409)
        finally:
            self.adapter.finish.set()
            if self.controller.running:self.controller.worker.join(2)
        self.assertEqual(post('queue',{'items':[],'wait':True}).status_code,200)
        self.assertEqual(post('task/settings',{'mode':'manual'}).status_code,200)
        try:
            self.assertEqual(post('task/start',{}).status_code,200)
            self.assertNotIn('queue',self.adapter.prepared[-1])
        finally:
            self.adapter.finish.set()
            if self.controller.running:self.controller.worker.join(2)

    def test_teamup_ini_roundtrip_without_eval(self):
        from fgoWebTeamup import read_preset, save_preset, preset_names
        import tempfile, shutil
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'teamup.ini'
            shutil.copy('fgoTeamup.ini',p)
            data=read_preset('DEFAULT',p)
            save_preset('Fixture',data,p)
            self.assertIn('Fixture',preset_names(p))
            self.assertEqual(read_preset('Fixture',p),data)
            with self.assertRaises(ValueError):save_preset('DEFAULT',data,p)
            with self.assertRaises(ValueError):save_preset('Bad',dict(data,houguInfo=[]),p)
            with self.assertRaises(ValueError):save_preset('../x',data,p)

    def test_advanced_allowlist_and_worker_guard(self):
        self.connect_and_capture()
        post=lambda p,b:self.client.post('/api/'+p,headers=self.auth,json=b)
        get=lambda p:self.client.get('/api/'+p,headers=self.auth)
        self.assertEqual(get('advanced').status_code,200)
        self.assertEqual(post('advanced',{'specialDrop':-1}).status_code,400)
        self.assertEqual(post('advanced',{'stopOnDefeated':1}).status_code,400)
        self.assertEqual(post('advanced',{'autoFormation':True,'specialDrop':2}).status_code,200)
        self.assertEqual(post('advanced/ratio',{'action':'reset'}).status_code,200)
        self.assertEqual(self.adapter.advanced_calls,[('ratio','reset')])
        self.assertEqual(post('task/start',{'action':'exec'}).status_code,400)
        self.assertEqual(post('task/start',{'action':'classic','preset':'unknown'}).status_code,400)
        try:
            self.assertEqual(post('task/start',{'action':'classic','preset':'Fixture'}).status_code,200)
            self.assertEqual(self.adapter.prepared[-1]['action'],'classic')
            self.assertEqual(self.adapter.prepared[-1]['preset'],'Fixture')
            self.assertEqual(self.adapter.prepared[-1]['advanced']['specialDrop'],2)
            self.assertEqual(post('advanced/ratio',{'action':'reset'}).status_code,409)
            self.assertEqual(post('advanced',{'autoFormation':False}).status_code,409)
            self.assertEqual(post('task/start',{'action':'mail'}).status_code,409)
            self.assertEqual(post('advanced/stop-after',{'task_id':'old','count':1}).status_code,409)
            self.assertEqual(post('advanced/stop-after',{'task_id':self.controller.task_id,'count':1}).status_code,200)
        finally:
            self.adapter.finish.set()
            if self.controller.running:self.controller.worker.join(2)

    def test_task_settings_persist_in_existing_config(self):
        class Config(dict):
            saved = 0
            def save(self):
                self.saved += 1
        cfg = Config(teamIndex=4, headless={'repeat':1,'appleKind':0,'appleTotal':0})
        client = create_app(Controller(self.adapter, cfg)).test_client()
        self.assertEqual(client.get('/api/status', headers=self.auth).json['settings']['teamIndex'],4)
        body={'mode':'manual','teamIndex':5,'repeat':3,'appleKind':2,'appleTotal':1}
        self.assertEqual(client.post('/api/task/settings',headers=self.auth,json=body).status_code,200)
        self.assertEqual(cfg['teamIndex'],5)
        self.assertEqual(cfg['headless'],{'repeat':3,'appleKind':2,'appleTotal':1})
        self.assertEqual(cfg.saved,1)
        client = create_app(Controller(self.adapter, cfg)).test_client()
        self.assertEqual(client.get('/api/status',headers=self.auth).json['settings'],body)


if __name__ == '__main__':
    unittest.main()
