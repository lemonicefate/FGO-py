"""Install the locked environment without touching a running controller."""
import argparse
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'FGO-py'))
from fgoLease import acquire

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--gui', action='store_true', help='Include the legacy Qt GUI')
parser.add_argument('--legacy-gateway', action='store_true', help='Include legacy gateway discovery')
args = parser.parse_args()
cmd = ['uv', 'sync', '--locked', '--python', '3.11']
if args.gui:
    cmd += ['--extra', 'gui']
if args.legacy_gateway:
    cmd += ['--extra', 'legacy-gateway']
env = os.environ.copy()
env.pop('VIRTUAL_ENV', None)
env['UV_PROJECT_ENVIRONMENT'] = str(ROOT / '.venv')
try:
    with acquire():
        sys.exit(subprocess.call(cmd, cwd=ROOT, env=env))
except RuntimeError as exc:
    sys.exit(f'{exc}. Stop the existing controller before updating.')
