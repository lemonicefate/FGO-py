import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fgoStartLocal import ensure_service


class StartupTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.script = self.root / 'fixture.py'
        self.addCleanup(self.root.rmdir)

    @patch('fgoStartLocal.subprocess.Popen')
    @patch('fgoStartLocal.port_open', return_value=True)
    def test_running_service_is_not_restarted(self, port, spawn):
        ensure_service('fixture', 15000, lambda: True, self.script, [], self.root)
        spawn.assert_not_called()

    @patch('fgoStartLocal.subprocess.Popen')
    @patch('fgoStartLocal.port_open', return_value=True)
    def test_unexpected_listener_is_not_stopped_or_replaced(self, port, spawn):
        with self.assertRaises(RuntimeError):
            ensure_service('fixture', 15000, lambda: False, self.script, [], self.root)
        spawn.assert_not_called()

    @patch('fgoStartLocal.subprocess.Popen')
    @patch('fgoStartLocal.port_open', return_value=False)
    def test_check_only_does_not_spawn(self, port, spawn):
        with self.assertRaises(RuntimeError):
            ensure_service('fixture', 15000, lambda: True, self.script, [], self.root, True)
        spawn.assert_not_called()

    @patch('fgoStartLocal.subprocess.Popen')
    @patch('fgoStartLocal.port_open', side_effect=[False, True])
    def test_starts_only_missing_service(self, port, spawn):
        process = spawn.return_value
        process.poll.return_value = None
        process.pid = 123
        self.addCleanup((self.root / 'fixture.log').unlink)
        ensure_service('fixture', 15000, lambda: True, self.script, ['--port', '15000'], self.root)
        spawn.assert_called_once()
        self.assertEqual(spawn.call_args.args[0][2:], [str(self.script), '--port', '15000'])
        process.terminate.assert_not_called()
