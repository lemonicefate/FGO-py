"""Run device-free regression tests; the optional GUI group needs Qt."""
import argparse
import os
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument('--gui', action='store_true')
args = parser.parse_args()
os.chdir(ROOT / 'FGO-py')
sys.path.insert(0, str(ROOT / 'FGO-py'))
os.environ.setdefault('MPLBACKEND', 'Agg')
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
Path('fgoLog').mkdir(exist_ok=True)
suite = unittest.TestSuite()
for file in sorted((ROOT / 'tests').glob('test_*.py')):
    if file.name == 'test_remote_web.py' and not args.gui:
        continue
    suite.addTests(unittest.TestLoader().discover(str(ROOT / 'tests'), pattern=file.name))
sys.exit(not unittest.TextTestRunner(verbosity=1).run(suite).wasSuccessful())
