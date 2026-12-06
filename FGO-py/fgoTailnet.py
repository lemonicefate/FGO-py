"""Optional Tailscale Serve authorization gateway; never bind beyond loopback."""
import argparse
import http.client
import json
import re

from flask import Flask, Response, jsonify, request

CAPABILITY = 'github.com/lemonicefate/FGO-py/cap/control'
GET_PATHS = frozenset(('/', '/api/status', '/api/devices', '/api/quests',
                       '/api/screenshot', '/api/error-screenshot',
                       '/api/advanced', '/api/advanced/preset'))
POST_PATHS = frozenset(('/api/queue', '/api/gesture', '/api/task/settings',
                        '/api/advanced', '/api/advanced/preset', '/api/advanced/key',
                        '/api/advanced/ratio', '/api/advanced/stop-after',
                        '/api/connect', '/api/disconnect', '/api/unlock-mode', '/api/unlock-keepalive',
                        *('/api/task/' + action for action in
                          ('start', 'pause', 'resume', 'stop', 'takeover', 'release'))))
RESPONSE_HEADERS = frozenset(('content-type', 'cache-control', 'x-content-type-options',
                              'x-frame-options', 'referrer-policy', 'content-security-policy',
                              'x-frame-id', 'x-frame-width', 'x-frame-height',
                              'x-frame-time', 'x-frame-source'))


def create_gateway(host, login, upstream_port=15000):
    """Trust headers only on the local Serve-to-gateway hop; local processes are trusted."""
    if not re.fullmatch(r'[a-z0-9][a-z0-9.-]*\.ts\.net:9443', host):
        raise ValueError('Expected canonical Tailscale HTTPS host on port 9443')
    # None means the dedicated Tailscale app grant alone authorizes the peer.
    if login is not None and (not isinstance(login, str) or not login or login != login.strip() or any(c in login for c in ',\r\n')):
        raise ValueError('Invalid exact authorized Tailscale login')
    origin = 'https://' + host
    app = Flask(__name__, static_folder=None)
    app.config['MAX_CONTENT_LENGTH'] = 1024 * 1024

    @app.before_request
    def authorize():
        if request.remote_addr != '127.0.0.1' or request.host != host:
            return jsonify(error='remote_access_denied'), 403
        if login is not None and request.headers.get('Tailscale-User-Login') != login:
            return jsonify(error='remote_access_denied'), 403
        try:
            caps = json.loads(request.headers.get('Tailscale-App-Capabilities', ''))
        except (TypeError, ValueError):
            caps = None
        grant = caps.get(CAPABILITY) if isinstance(caps, dict) else None
        if (not isinstance(grant, list) or len(grant) != 1 or
                not isinstance(grant[0], dict) or set(grant[0]) != {'control'} or
                grant[0]['control'] is not True):
            return jsonify(error='remote_access_denied'), 403
        source = request.headers.get('Origin')
        if (source is not None and source != origin) or (request.method == 'POST' and source != origin):
            return jsonify(error='cross_origin'), 403
        if request.path != '/' and request.headers.get('X-FGO-Console') != '1':
            return jsonify(error='console_header_required'), 403

    @app.after_request
    def protect(response):
        response.headers['Cache-Control'] = 'no-store'
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['X-Frame-Options'] = 'DENY'
        response.headers['Referrer-Policy'] = 'no-referrer'
        return response

    @app.route('/', defaults={'path': ''}, methods=['GET', 'POST'], provide_automatic_options=False)
    @app.route('/<path:path>', methods=['GET', 'POST'], provide_automatic_options=False)
    def proxy(path):
        path = '/' + path
        allowed = GET_PATHS if request.method == 'GET' else POST_PATHS if request.method == 'POST' else ()
        if path not in allowed:
            return jsonify(error='not_found'), 404
        # Ignore landing-page tracking parameters; never forward them upstream.
        if request.query_string and path not in ('/', '/api/advanced/preset'):
            return jsonify(error='invalid_query'), 400
        if request.method == 'POST' and not request.is_json:
            return jsonify(error='json_required'), 415
        target = path
        if request.query_string and path == '/api/advanced/preset':
            try:
                query = request.query_string.decode('ascii')
            except UnicodeError:
                return jsonify(error='invalid_query'), 400
            if any(ord(c) < 33 or ord(c) > 126 for c in query):
                return jsonify(error='invalid_query'), 400
            target += '?' + query
        headers = {'Host': f'127.0.0.1:{upstream_port}', 'X-FGO-Console': '1'}
        if request.method == 'POST':
            headers.update({'Content-Type': 'application/json',
                            'Origin': f'http://127.0.0.1:{upstream_port}'})
        if request.headers.get('Accept') == 'image/jpeg':
            headers['Accept'] = 'image/jpeg'
        conn = http.client.HTTPConnection('127.0.0.1', upstream_port, timeout=30)
        try:
            conn.request(request.method, target, body=request.get_data() if request.method == 'POST' else None,
                         headers=headers)
            upstream = conn.getresponse()
            return Response(upstream.read(), status=upstream.status,
                            headers=[(k, v) for k, v in upstream.getheaders()
                                     if k.lower() in RESPONSE_HEADERS])
        except (OSError, http.client.HTTPException):
            return jsonify(error='upstream_unavailable'), 502
        finally:
            conn.close()

    return app


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', required=True, help='Local JSON configuration (not tracked by Git)')
    args = parser.parse_args()
    from pathlib import Path
    cfg = json.loads(Path(args.config).read_text(encoding='utf-8-sig'))
    if cfg.get('enabled') is not True:
        parser.error('Remote access is disabled')
    if cfg.get('funnel') is not False or cfg.get('access_mode') not in ('tailnet', 'policy'):
        parser.error('Invalid access mode or Funnel setting')
    if cfg.get('gateway_port') != 15002 or cfg.get('https_port') != 9443:
        parser.error('Only the dedicated 15002/9443 ports are supported')
    if 'allowed_login' not in cfg:
        parser.error('Explicit allowed_login is required (null for app-grant-only)')
    create_gateway(cfg['host'], cfg['allowed_login']).run(host='127.0.0.1', port=cfg['gateway_port'],
                                             debug=False, use_reloader=False)


if __name__ == '__main__':
    main()
