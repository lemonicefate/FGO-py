import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from fgoRemoteWeb import create_app, load_or_create_token


class RemoteWebTests(unittest.TestCase):
    def setUp(self):
        self.bridge = Mock()
        self.bridge.status.return_value = {'mode': 'gui', 'running': True, 'paused': False}
        self.bridge.screenshot.return_value = b'PNG!'
        self.secret = 'an-isolated-test-secret-not-for-production'
        self.client = create_app(self.bridge, self.secret).test_client()
        self.header = {'Authorization': 'Bearer ' + self.secret}

    def test_page_serves_without_secrets(self):
        response = self.client.get('/')
        self.assertEqual(response.status_code, 200)
        self.assertNotIn(self.secret.encode(), response.data)
        self.assertIn(b'FGO-py Remote', response.data)

    def test_status_requires_authorization(self):
        self.assertEqual(self.client.get('/api/status').status_code, 401)
        self.assertEqual(self.client.get('/api/status', headers={'Authorization': 'Bearer wrong'}).status_code, 401)
        response = self.client.get('/api/status', headers=self.header)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json['running'])

    def test_screenshot_requires_authorization(self):
        self.assertEqual(self.client.get('/api/screenshot').status_code, 401)
        response = self.client.get('/api/screenshot', headers=self.header)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, b'PNG!')
        self.assertEqual(response.mimetype, 'image/png')

    def test_screenshot_returns_unavailable(self):
        self.bridge.screenshot.return_value = None
        self.assertEqual(self.client.get('/api/screenshot', headers=self.header).status_code, 503)

    def test_remote_commands_are_authenticated_and_allowlisted(self):
        self.assertEqual(self.client.post('/api/action', json={'action': 'stop'}).status_code, 401)
        self.bridge.send.assert_not_called()
        self.assertEqual(self.client.post('/api/action', json={'action': 'exec'}, headers=self.header).status_code, 400)
        self.bridge.send.assert_not_called()
        for action in ['pause', 'resume', 'stop', 'battle', 'main', 'takeover', 'release']:
            with self.subTest(action=action):
                response = self.client.post('/api/action', json={'action': action}, headers=self.header)
                self.assertEqual(response.status_code, 202)
                self.assertEqual(response.json, {'queued': action})
        self.assertEqual(self.bridge.send.call_count, 7)

    def test_gestures_require_auth_and_validate_coordinates(self):
        url = '/api/gesture'
        valid = {'type': 'tap', 'start': [640, 360]}
        self.assertEqual(self.client.post(url, json=valid).status_code, 401)
        for bad in ({'type':'tap','start':[1280,0]}, {'type':'swipe','start':[1,1]},
                    {'type':'swipe','start':[1,1],'end':[1,1]},
                    {'type':'tap','start':[True,1]}):
            self.assertEqual(self.client.post(url, json=bad, headers=self.header).status_code, 400)
        self.assertEqual(self.client.post(url, json=valid, headers=self.header).status_code, 202)
        self.bridge.gesture.assert_called_once_with({'type':'tap','start':(640,360),'end':None})

    def test_gesture_not_ready_returns_conflict(self):
        self.bridge.gesture.side_effect = RuntimeError('not ready')
        response = self.client.post('/api/gesture', json={'type':'tap','start':[640,360]}, headers=self.header)
        self.assertEqual(response.status_code, 409)

    def test_no_csrf_cookie_or_cache(self):
        response = self.client.get('/api/status', headers=self.header)
        self.assertEqual(response.headers['Cache-Control'], 'no-store')
        self.assertEqual(response.headers['X-Frame-Options'], 'DENY')
        self.assertNotIn('Set-Cookie', response.headers)

    def test_secret_is_persistent_and_not_weak(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'remote-web.token'
            first = load_or_create_token(path)
            second = load_or_create_token(path)
            self.assertEqual(first, second)
            self.assertGreaterEqual(len(first), 32)


class GuiBridgeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtCore import QCoreApplication
        cls.qt_app = QCoreApplication.instance() or QCoreApplication([])

    def setUp(self):
        from PySide6.QtCore import QObject
        from fgoRemoteWeb import GuiBridge
        self.device_patch = __import__('unittest').mock.patch('fgoRemoteWeb.fgoDevice.device')
        self.device = self.device_patch.start()
        self.device.name = 'test-emulator'
        self.device.available = True
        self.window = QObject()
        self.window.worker = Mock()
        self.window.BTN_PAUSE = Mock()
        self.window.BTN_PAUSE.isChecked.return_value = False
        self.window.stop = Mock()
        self.window.runBattle = Mock()
        self.window.runMain = Mock()
        self.bridge = GuiBridge(self.window)
        self.bridge.timer.stop()

    def tearDown(self):
        self.bridge.timer.stop()
        self.device_patch.stop()

    def test_gui_thread_pause_resume_are_idempotent(self):
        self.window.worker.is_alive.return_value = True
        self.bridge.send('pause')
        self.bridge.tick()
        self.window.BTN_PAUSE.setChecked.assert_called_once_with(True)
        self.window.BTN_PAUSE.isChecked.return_value = True
        self.bridge.send('pause')
        self.bridge.tick()
        self.assertEqual(self.window.BTN_PAUSE.setChecked.call_count, 1)
        self.bridge.send('resume')
        self.bridge.tick()
        self.assertEqual(self.window.BTN_PAUSE.setChecked.call_args.args, (False,))

    def test_gui_thread_does_not_start_duplicate_work(self):
        self.window.worker.is_alive.return_value = True
        self.bridge.send('battle')
        self.bridge.tick()
        self.window.runBattle.assert_not_called()
        self.window.worker.is_alive.return_value = False
        self.bridge.send('battle')
        self.bridge.tick()
        self.window.runBattle.assert_called_once()

    def test_takeover_waits_for_safe_checkpoint(self):
        import fgoRemoteWeb
        from unittest.mock import patch
        self.window.worker.is_alive.return_value = True
        with patch.object(fgoRemoteWeb.fgoKernel.schedule.__class__, 'paused_at_checkpoint',
                          new_callable=__import__('unittest').mock.PropertyMock) as checkpoint:
            checkpoint.return_value = False
            self.bridge.send('takeover')
            self.bridge.tick()
            self.window.BTN_PAUSE.setChecked.assert_called_once_with(True)
            self.window.BTN_PAUSE.isChecked.return_value = True
            self.bridge.tick()
            self.assertFalse(self.bridge.status()['manualReady'])
            with self.assertRaises(RuntimeError):
                self.bridge.gesture({'type':'tap','start':(3,4),'end':None})
            self.device.touch.assert_not_called()
            checkpoint.return_value = True
            self.bridge.tick()
            self.assertTrue(self.bridge.status()['manualReady'])
            self.bridge.gesture({'type':'tap','start':(3,4),'end':None})
            self.bridge.tick()
            self.device.touch.assert_called_once_with((3,4))
            self.bridge.send('release')
            self.bridge.tick()
            self.window.BTN_PAUSE.setChecked.assert_called_with(False)

    def test_screenshot_reuses_cached_frame(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        import numpy
        import fgoRemoteWeb
        frame = numpy.zeros((10, 12, 3), dtype=numpy.uint8)
        with patch.object(fgoRemoteWeb.fgoKernel.Detect, 'cache', SimpleNamespace(im=frame)):
            data = self.bridge.screenshot()
        self.assertEqual(data[:4], bytes([0x89, 0x50, 0x4E, 0x47]))


if __name__ == '__main__':
    unittest.main()
