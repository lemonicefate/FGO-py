import json
import unittest
from unittest.mock import patch

from fgoTailnet import CAPABILITY, create_gateway


class TailnetGatewayTests(unittest.TestCase):
    host = 'desktop.example.ts.net:9443'
    login = 'owner@example.test'

    def setUp(self):
        self.client = create_gateway(self.host, self.login).test_client()
        self.headers = {
            'Host': self.host,
            'Tailscale-User-Login': self.login,
            'Tailscale-App-Capabilities': json.dumps({CAPABILITY: [{'control': True}]}),
            'X-FGO-Console': '1',
        }
        self.origin = 'https://' + self.host

    @patch('fgoTailnet.http.client.HTTPConnection')
    def test_denied_requests_never_contact_upstream(self, factory):
        url = '/api/status'
        for missing in ('Tailscale-User-Login', 'Tailscale-App-Capabilities', 'X-FGO-Console'):
            headers = {k: v for k, v in self.headers.items() if k != missing}
            self.assertEqual(self.client.get(url, headers=headers).status_code, 403)
        for field, value in (
            ('Tailscale-User-Login', 'other@example.test'),
            ('Tailscale-App-Capabilities', '{}'),
            ('Tailscale-App-Capabilities', 'not-json'),
            ('Tailscale-App-Capabilities', json.dumps({CAPABILITY: [{'control': False}]})),
            ('Tailscale-App-Capabilities', json.dumps({CAPABILITY: [{'control': 1}]})),
            ('Tailscale-App-Capabilities', json.dumps({CAPABILITY: [{'control': True}, {'control': True}]})),
            ('Host', 'example.test'),
            ('Origin', 'https://example.test'),
        ):
            self.assertEqual(self.client.get(url, headers={**self.headers, field: value}).status_code, 403)
        self.assertEqual(self.client.get('/', headers={'Host': self.host}).status_code, 403)
        self.assertEqual(self.client.get(url, headers=self.headers,
                         environ_overrides={'REMOTE_ADDR': '192.0.2.2'}).status_code, 403)
        for origin in (None, 'null', 'https://example.test'):
            headers = dict(self.headers)
            if origin is not None:
                headers['Origin'] = origin
            self.assertEqual(self.client.post('/api/connect', headers=headers, json={}).status_code, 403)
        self.assertEqual(self.client.get('/api/exec', headers=self.headers).status_code, 404)
        self.assertEqual(self.client.get('/api/status?next=https://example.test',
                                         headers=self.headers).status_code, 400)
        self.assertEqual(self.client.post('/api/connect', headers={**self.headers, 'Origin':self.origin},
                                          data='a=b').status_code, 415)
        factory.assert_not_called()

    @patch('fgoTailnet.http.client.HTTPConnection')
    def test_landing_query_is_discarded_only_after_authorization(self, factory):
        conn = factory.return_value
        response = conn.getresponse.return_value
        response.status = 200
        response.read.return_value = b'<html>fixture</html>'
        response.getheaders.return_value = [('Content-Type', 'text/html')]
        url = '/?utm_source=chatgpt.com&next=https%3A%2F%2Fexample.test'
        self.assertEqual(self.client.get(url, headers={'Host': self.host}).status_code, 403)
        factory.assert_not_called()
        self.assertEqual(self.client.get(url, headers=self.headers).status_code, 200)
        conn.request.assert_called_once_with('GET', '/', body=None,
                headers={'Host':'127.0.0.1:15000','X-FGO-Console':'1'})
        factory.reset_mock()
        self.assertEqual(self.client.get('/api/status?utm_source=chatgpt.com', headers=self.headers).status_code, 400)
        factory.assert_not_called()

    @patch('fgoTailnet.http.client.HTTPConnection')
    def test_allowed_preview_preserves_response_and_strips_identity(self, factory):
        conn = factory.return_value
        response = conn.getresponse.return_value
        response.status = 200
        response.read.return_value = b'fixture-jpeg'
        response.getheaders.return_value = [
            ('Content-Type', 'image/jpeg'), ('X-Frame-Id', 'fixture-id'),
            ('X-Frame-Width', '1280'), ('X-Frame-Height', '720'),
            ('Set-Cookie', 'unexpected=1'), ('X-Frame-Source', 'live')
        ]
        r = self.client.get('/api/screenshot', headers={**self.headers, 'Accept':'image/jpeg'})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data, b'fixture-jpeg')
        self.assertEqual(r.mimetype, 'image/jpeg')
        self.assertEqual(r.headers['X-Frame-Id'], 'fixture-id')
        self.assertEqual(r.headers['X-Frame-Width'], '1280')
        self.assertNotIn('Set-Cookie', r.headers)
        self.assertEqual(r.headers['Cache-Control'], 'no-store')
        factory.assert_called_once_with('127.0.0.1', 15000, timeout=30)
        conn.request.assert_called_once_with('GET', '/api/screenshot', body=None,
                headers={'Host':'127.0.0.1:15000','X-FGO-Console':'1','Accept':'image/jpeg'})
        conn.close.assert_called_once()

    @patch('fgoTailnet.http.client.HTTPConnection')
    def test_post_origin_rewritten_only_after_auth(self, factory):
        response = factory.return_value.getresponse.return_value
        response.status = 200
        response.read.return_value = b'{}'
        response.getheaders.return_value = [('Content-Type', 'application/json')]
        r = self.client.post('/api/connect', headers={**self.headers,'Origin':self.origin},
                             json={'serial':'fixture'})
        self.assertEqual(r.status_code, 200)
        args, kwargs = factory.return_value.request.call_args
        self.assertEqual(args, ('POST', '/api/connect'))
        self.assertEqual(json.loads(kwargs['body']), {'serial':'fixture'})
        self.assertEqual(kwargs['headers']['Origin'], 'http://127.0.0.1:15000')
        self.assertNotIn('Tailscale-User-Login', kwargs['headers'])

    @patch('fgoTailnet.http.client.HTTPConnection')
    def test_unlock_keepalive_uses_existing_authorization(self, factory):
        response = factory.return_value.getresponse.return_value
        response.status = 200
        response.read.return_value = b'{"pinReady":true}'
        response.getheaders.return_value = [('Content-Type', 'application/json')]
        url = '/api/unlock-keepalive'
        self.assertEqual(self.client.post(url, headers=self.headers, json={}).status_code, 403)
        factory.assert_not_called()
        reply = self.client.post(url, headers={**self.headers, 'Origin':self.origin}, json={})
        self.assertEqual(reply.status_code, 200)
        self.assertTrue(reply.json['pinReady'])

    @patch('fgoTailnet.http.client.HTTPConnection')
    def test_upstream_failure_is_closed(self, factory):
        factory.return_value.request.side_effect = OSError('fixture failure')
        r = self.client.get('/api/status', headers=self.headers)
        self.assertEqual(r.status_code, 502)
        self.assertEqual(r.json, {'error':'upstream_unavailable'})
        factory.return_value.close.assert_called_once()

    @patch('fgoTailnet.http.client.HTTPConnection')
    def test_tailnet_mode_accepts_any_peer_with_capability_only(self, factory):
        response = factory.return_value.getresponse.return_value
        response.status = 200
        response.read.return_value = b'{}'
        response.getheaders.return_value = [('Content-Type', 'application/json')]
        client = create_gateway(self.host, None).test_client()
        for login in (None, self.login, 'other@example.test'):
            headers = {k: v for k, v in self.headers.items() if k != 'Tailscale-User-Login'}
            if login is not None:
                headers['Tailscale-User-Login'] = login
            self.assertEqual(client.get('/api/status', headers=headers).status_code, 200)
        factory.reset_mock()
        for login in (None, self.login, 'other@example.test'):
            headers = {'Host': self.host, 'X-FGO-Console': '1'}
            if login is not None:
                headers['Tailscale-User-Login'] = login
            self.assertEqual(client.get('/api/status', headers=headers).status_code, 403)
        factory.assert_not_called()

    def test_configuration_rejects_insecure_host_or_login(self):
        for host in ('localhost:9443', '0.0.0.0:9443', 'desktop.example.ts.net:443',
                     'desktop.example.ts.net:9443/'):
            with self.assertRaises(ValueError):
                create_gateway(host, self.login)
        with self.assertRaises(ValueError):
            create_gateway(self.host, '')
