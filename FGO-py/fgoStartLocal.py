"""Idempotent Windows logon launcher. Never starts a game task or stops a process."""
import argparse
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

from fgoLease import acquire, state_dir


def probe(port, path, headers=None):
    req = urllib.request.Request(f'http://127.0.0.1:{port}{path}', headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=3) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as r:
        with r:
            return r.code, json.load(r)


def console_ready():
    code, data = probe(15000, '/api/status', {'X-FGO-Console': '1'})
    return code == 200 and isinstance(data, dict) and all(
        k in data for k in ('state', 'running', 'deviceAvailable', 'manualReady'))


def gateway_ready(host):
    code, data = probe(15002, '/', {'Host': host})
    return code == 403 and data == {'error': 'remote_access_denied'}


def port_open(port):
    with socket.socket() as sock:
        sock.settimeout(0.5)
        return sock.connect_ex(('127.0.0.1', port)) == 0


def ensure_service(name, port, ready, script, args, log_dir, check_only=False):
    if port_open(port):
        if not ready():
            raise RuntimeError(f'{name}: occupied by unexpected service; leaving untouched')
        print(f'{name}: already running', flush=True)
        return
    if check_only:
        raise RuntimeError(f'{name}: not running (check-only)')
    flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP if os.name == 'nt' else 0
    with (log_dir / f'{name}.log').open('ab') as log:
        process = subprocess.Popen([sys.executable, '-u', str(script), *args],
                                   cwd=script.parent, stdin=subprocess.DEVNULL,
                                   stdout=log, stderr=subprocess.STDOUT, creationflags=flags)
    for _ in range(60):
        if process.poll() is not None:
            raise RuntimeError(f'{name}: startup exited {process.returncode}; see log')
        if port_open(port) and ready():
            print(f'{name}: started PID {process.pid}', flush=True)
            return
        time.sleep(0.5)
    raise RuntimeError(f'{name}: startup readiness timed out; inspect log, no forced stop')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--console-dir', type=Path, required=True)
    parser.add_argument('--config', type=Path, required=True)
    parser.add_argument('--check-only', action='store_true')
    args = parser.parse_args()
    console = args.console_dir.resolve() / 'fgoHeadless.py'
    gateway = Path(__file__).resolve().with_name('fgoTailnet.py')
    config = args.config.resolve()
    cfg = json.loads(config.read_text(encoding='utf-8-sig'))
    if not console.is_file() or not gateway.is_file():
        raise RuntimeError('Missing console or gateway script')
    log_dir = state_dir() / 'startup'
    log_dir.mkdir(parents=True, exist_ok=True)
    with acquire(state_dir() / 'startup.lock'):
        ensure_service('headless', 15000, console_ready, console, ['--port', '15000'], log_dir, args.check_only)
        if cfg.get('enabled') is True:
            ensure_service('tailnet', 15002, lambda: gateway_ready(cfg['host']), gateway,
                           ['--config', str(config)], log_dir, args.check_only)
        else:
            print('tailnet: disabled in local config; no service started', flush=True)


if __name__ == '__main__':
    main()
