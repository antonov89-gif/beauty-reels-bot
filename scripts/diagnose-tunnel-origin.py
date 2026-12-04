"""Read-only Origin/auth boundary probe. No port changes, redirects, tasks, or host starts."""
import hashlib
import http.client
import http.cookiejar
import json
import os
import re
import subprocess
from email.message import Message
from urllib.request import Request

CS = 'special-halibut-777qqxv64w662xqgv'
HOST = CS + '-4097.app.github.dev'
ORIGIN = 'https://' + HOST
PATH = '/__oc_readonly_diagnostic_nonexistent_20261202'


def gh(*args):
    result = subprocess.run(['gh', *args], capture_output=True, text=True, timeout=30)
    if result.returncode:
        raise RuntimeError('GitHub read failed; private diagnostic stopped')
    return json.loads(result.stdout)


def safe_name(name):
    return name if re.fullmatch(r'[A-Za-z0-9_.-]{1,100}', name) else 'redacted'


def evidence(status, headers, body):
    # No cookie values, response text, redirect URLs, credentials or correlation IDs.
    names = []
    for line in headers.get_all('Set-Cookie', []):
        names.append(safe_name(line.split('=', 1)[0].strip()))
    challenge = headers.get('WWW-Authenticate', '').split(' ', 1)[0].lower()
    return {
        'status': status, 'upstream': headers.get('X-Oc-Upstream-Response') == '1',
        'challenge_scheme': challenge if challenge in ('basic', 'tunnel', 'bearer') else ('other' if challenge else None),
        'set_cookie_names': names, 'has_tunnel_served_by': bool(headers.get('X-Served-By')),
        'has_tunnel_request_id': bool(headers.get('Vssaas-Request-Id')),
        'has_github_request_id': bool(headers.get('X-Github-Request-Id')),
        'location_present': headers.get('Location') is not None,
        'window_denied': headers.get('X-Oc-Window-Expired') == '1',
        'body_bytes': len(body), 'body_sha256': hashlib.sha256(body).hexdigest(),
    }


def probe(method, path, headers, jar=None):
    request = Request(ORIGIN + path, headers=headers, method=method)
    if jar is not None:
        jar.add_cookie_header(request)
    connection = http.client.HTTPSConnection(HOST, 443, timeout=12)
    try:
        connection.request(method, path, body=b'{}' if method == 'POST' else None,
                           headers=dict(request.header_items()))
        response = connection.getresponse()
        body = response.read(65536)
        if jar is not None:
            jar.extract_cookies(response, request)
        row = evidence(response.status, response.headers, body)
        row['cookie_sent'] = request.has_header('Cookie')
        return row
    except (OSError, http.client.HTTPException) as error:
        return {'transport_error': type(error).__name__}
    finally:
        connection.close()


def main():
    codespace = gh('api', '/user/codespaces/' + CS)
    if codespace.get('state') != 'Available':
        print(json.dumps({'status': 'not-available-no-connection', 'host_started': False}))
        return 1
    ports = gh('codespace', 'ports', '-c', CS, '--json', 'sourcePort,visibility')
    if not isinstance(ports, list) or any(p.get('visibility') != 'private' for p in ports if p.get('sourcePort') in (4096, 4097)):
        raise RuntimeError('Expected private ports; no change attempted')
    details = gh('api', '/user/codespaces/' + CS + '?internal=true&refresh=true')
    if details.get('state') != 'Available':
        raise RuntimeError('Host state changed; no start attempted')
    token = details.get('connection', {}).get('tunnelProperties', {}).get('connectAccessToken')
    if not isinstance(token, str) or not token:
        raise RuntimeError('Existing authorized tunnel connection token unavailable')
    rows = []
    for authenticated in (False, True):
        for cookies in (False, True):
            jar = http.cookiejar.CookieJar() if cookies else None
            headers = {'Accept': 'application/json', 'Connection': 'close'}
            if authenticated:
                headers['X-Tunnel-Authorization'] = 'tunnel ' + token
            row = probe('GET', '/__oc_gateway_health', headers, jar)
            rows.append({'mode': 'authorized-token' if authenticated else 'no-github-auth', 'cookie_jar': cookies, 'case': 'health-get', **row})
            for name, origin, referer in (('native-no-origin', None, False), ('expected-origin', ORIGIN, False),
                                           ('expected-origin-referer', ORIGIN, True), ('foreign-origin', 'https://foreign.invalid', False)):
                current = {**headers, 'Content-Type': 'application/json'}
                if name != 'native-no-origin':
                    current['Sec-Fetch-Site'] = 'cross-site' if name == 'foreign-origin' else 'same-origin'
                if origin is not None:
                    current['Origin'] = origin
                if referer:
                    current['Referer'] = ORIGIN + '/'
                row = probe('POST', PATH, current, jar)
                rows.append({'mode': 'authorized-token' if authenticated else 'no-github-auth', 'cookie_jar': cookies, 'case': name, **row})
    after = gh('codespace', 'ports', '-c', CS, '--json', 'sourcePort,visibility')
    if sorted(after, key=lambda p: p['sourcePort']) != sorted(ports, key=lambda p: p['sourcePort']):
        raise RuntimeError('Port inventory changed during read-only probe; inspect')
    print(json.dumps({'status': 'private-probe-collected', 'host_started': False, 'visibility_changed': False,
                      'application_credentials_used': False, 'rows': rows}, sort_keys=True))
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except Exception as error:
        # Exception text may originate in a network library; never print it.
        print(json.dumps({'status': 'stopped', 'error_class': type(error).__name__, 'host_started': False}))
        raise SystemExit(1)
