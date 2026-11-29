"""Verify the inherited unsafe server fails closed, without a real device."""
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
CODE = ROOT / 'FGO-py'


class LegacyWebDisabledTests(unittest.TestCase):
    def test_legacy_cli_fails_before_controller_start(self):
        result = subprocess.run([sys.executable, str(CODE / 'fgo.py'), 'web'],
                                cwd=CODE, capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 2)
        self.assertIn('Legacy Web mode is disabled', result.stderr)

    def test_direct_entrypoint_never_listens(self):
        import fgoWebServer
        with patch.object(fgoWebServer.app, 'run') as run:
            with self.assertRaisesRegex(RuntimeError, 'Legacy Web mode is disabled'):
                fgoWebServer.main(None)
            run.assert_not_called()

    def test_imported_wsgi_application_denies_routes(self):
        import fgoWebServer
        client = fgoWebServer.app.test_client()
        with patch.object(fgoWebServer.fgoDevice, 'Device') as device:
            for method, path in [('GET', '/'), ('GET', '/index'),
                                 ('POST', '/api/connect'), ('POST', '/api/teamup/load'),
                                 ('POST', '/api/run/main'), ('POST', '/api/bench')]:
                with self.subTest(path=path):
                    self.assertEqual(client.open(path, method=method).status_code, 410)
            device.assert_not_called()
