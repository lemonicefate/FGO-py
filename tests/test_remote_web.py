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

    def test_all_legacy_routes_are_disabled_even_with_valid_token(self):
        paths = ('/', '/api/status', '/api/screenshot', '/api/history',
                 '/api/action', '/api/gesture', '/unknown')
        for method in ('GET', 'POST', 'HEAD', 'OPTIONS'):
            for path in paths:
                for headers in ({}, self.header):
                    with self.subTest(method=method, path=path, authorized=bool(headers)):
                        response = self.client.open(path, method=method, headers=headers,
                            json={'action': 'battle', 'type': 'tap', 'start': [640, 360]})
                        self.assertEqual(response.status_code, 410)
                        self.assertNotIn(self.secret.encode(), response.data)
        self.assertEqual(self.bridge.mock_calls, [])

    def test_disabled_response_retains_security_headers(self):
        response = self.client.get('/api/status', headers=self.header)
        self.assertEqual(response.json['error'], 'legacy_gui_bridge_disabled')
        self.assertEqual(response.json['replacement'], 'headless')
        self.assertEqual(response.headers['Cache-Control'], 'no-store')
        self.assertEqual(response.headers['X-Frame-Options'], 'DENY')
        self.assertNotIn('Set-Cookie', response.headers)

    def test_start_rejects_before_any_token_device_or_server_operation(self):
        from unittest.mock import patch
        from fgoRemoteWeb import start
        with patch('fgoRemoteWeb.load_or_create_token') as token, \
             patch('fgoRemoteWeb.GuiBridge') as bridge, \
             patch('fgoRemoteWeb.create_app') as app, \
             patch('fgoRemoteWeb.Thread') as thread:
            with self.assertRaisesRegex(RuntimeError, 'disabled'):
                start(Mock())
            for operation in (token, bridge, app, thread):
                operation.assert_not_called()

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
