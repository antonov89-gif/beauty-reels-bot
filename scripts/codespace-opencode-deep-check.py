#!/usr/bin/env python3
"""Bounded read-only loopback OpenCode snapshot. Never emit secrets, IDs or message text."""
import base64
import http.client
import importlib.util
import json
import os
import re
import socket
import sys
import time
from pathlib import Path
from urllib.parse import quote


def get_json(port, auth, path):
    conn = http.client.HTTPConnection('127.0.0.1', port, timeout=5)
    try:
        conn.request('GET', path, headers={'Authorization': auth})
        res = conn.getresponse()
        if res.status != 200 or res.getheader('Content-Type', '').split(';')[0] != 'application/json':
            raise ValueError('unexpected_response')
        raw = res.read(1048577)
        if len(raw) > 1048576:
            raise ValueError('oversize_response')
        return json.loads(raw)
    finally:
        conn.close()


def sse(port, auth, path, seconds):
    """Count framed events and observed heartbeat messages, not their contents."""
    conn = http.client.HTTPConnection('127.0.0.1', port, timeout=min(5, seconds))
    out = dict(http=0, events=0, heartbeat=0, tool_updates=0, retry_updates=0,
               first_event_ms=-1, end='unavailable')
    started = time.monotonic()
    try:
        conn.request('GET', path, headers={'Authorization': auth, 'Accept': 'text/event-stream'})
        res = conn.getresponse()
        out['http'] = res.status
        if res.status != 200 or res.getheader('Content-Type', '').split(';')[0] != 'text/event-stream':
            out['end'] = 'unexpected_response'
            return out
        # Only a bounded local stream; avoid buffering an entire conversation.
        fields = []
        size = 0
        while time.monotonic() - started < seconds:
            # HTTPResponse may own the socket after a Connection: close header.
            sock = conn.sock or getattr(getattr(res.fp, 'raw', None), '_sock', None)
            if sock is not None:
                sock.settimeout(max(0.1, seconds - (time.monotonic() - started)))
            raw = res.readline(65537)
            if not raw:
                out['end'] = 'eof'
                return out
            if len(raw) > 65536:
                out['end'] = 'oversize_event'
                return out
            line = raw.rstrip(b'\r\n')
            if line.startswith(b':'):
                out['heartbeat'] += 1
            elif line.startswith(b'data:'):
                size += len(line)
                if size > 65536:
                    out['end'] = 'oversize_event'
                    return out
                fields.append(line[5:].lstrip(b' '))
            elif not line and fields:
                out['events'] += 1
                if out['first_event_ms'] < 0:
                    out['first_event_ms'] = round((time.monotonic() - started) * 1000)
                try:
                    event = json.loads(b'\n'.join(fields))
                    if isinstance(event, dict):
                        event = event.get('payload', event)
                    if isinstance(event, dict):
                        kind = event.get('type')
                        props = event.get('properties')
                        props = props if isinstance(props, dict) else {}
                        part = props.get('part')
                        status = props.get('status')
                        if kind == 'server.heartbeat':
                            out['heartbeat'] += 1
                        if kind == 'message.part.updated' and isinstance(part, dict) and part.get('type') == 'tool':
                            out['tool_updates'] += 1
                        if kind == 'session.status' and isinstance(status, dict) and status.get('type') == 'retry':
                            out['retry_updates'] += 1
                except (ValueError, UnicodeError):
                    pass
                fields, size = [], 0
        out['end'] = 'window_complete'
    except (socket.timeout, TimeoutError):
        out['end'] = 'window_timeout'
    except (OSError, http.client.HTTPException, ValueError):
        out['end'] = 'transport_error'
    finally:
        conn.close()
    return out


def status_counts(value):
    if not isinstance(value, dict):
        raise ValueError('invalid_status')
    counts = dict(idle=0, busy=0, retry=0, unknown=0)
    for status in value.values():
        kind = status.get('type') if isinstance(status, dict) else None
        counts[kind if isinstance(kind, str) and kind in ('idle', 'busy', 'retry') else 'unknown'] += 1
    return counts


def process_snapshot(proc=Path('/proc')):
    result = {'server_process_count': 0, 'db_fd_count': 0, 'db_bytes': 0,
              'wal_bytes': 0, 'sqlite_metadata_scope': 'open_fd_only'}
    for p in proc.iterdir():
        if not p.name.isdigit():
            continue
        try:
            args = (p / 'cmdline').read_bytes().split(b'\0')
            if b'opencode' not in os.path.basename(args[0]).lower() or b'serve' not in args[1:]:
                continue
            result['server_process_count'] += 1
            seen = set()
            for fd in (p / 'fd').iterdir():
                try:
                    target = os.readlink(fd)
                    if not target.endswith(('.db', '.sqlite', '.sqlite3', '.db-wal', '.sqlite-wal', '.sqlite3-wal')):
                        continue
                    st = fd.stat()
                    key = (st.st_dev, st.st_ino)
                    if key in seen:
                        continue
                    seen.add(key)
                    result['db_fd_count'] += 1
                    result['wal_bytes' if target.endswith('-wal') else 'db_bytes'] += st.st_size
                except OSError:
                    continue
        except OSError:
            continue
    return result


def emit(prefix, values):
    for k, v in values.items():
        print(prefix + k + '=' + str(v), flush=True)


def main():
    here = Path(__file__).resolve().parent
    spec = importlib.util.spec_from_file_location('safe_guardian', here / 'opencode-guardian-safe.py')
    guardian = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(guardian)
    values = guardian.read_env()
    auth = 'Basic ' + base64.b64encode(('opencode:' + values['OPENCODE_SERVER_PASSWORD']).encode()).decode()
    port = 4096
    print('llm_calls=0\ntest_session_created=NO\nautomatic_restart=NOT_ATTEMPTED', flush=True)
    try:
        health = get_json(port, auth, '/global/health')
        version = health.get('version') if isinstance(health, dict) else None
        if not isinstance(version, str) or not re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+(?:[-+][A-Za-z0-9.-]{1,40})?', version):
            version = 'NOT_REPORTED'
        healthy = health.get('healthy') is True
        emit('', {'server_reported_version': version, 'authenticated_health': 'PASS' if healthy else 'FAIL'})
        if not healthy:
            return 1
    except (OSError, ValueError, AttributeError, http.client.HTTPException):
        emit('', {'authenticated_health': 'FAILED_OR_UNREACHABLE'})
        return 1
    emit('', process_snapshot())
    # Query only the configured directory, and the known existing Codespaces checkout.
    directories = dict.fromkeys([values.get('OPENCODE_PROJECT_DIR', ''), '/workspaces/codespaces-blank'])
    queries = ['?directory=' + quote(d, safe='') for d in directories if d and Path(d).is_dir()]
    if not queries:
        queries = ['']
    for i, query in enumerate(queries):
        try:
            emit('directory_' + str(i) + '_', status_counts(get_json(port, auth, '/session/status' + query)))
        except (OSError, ValueError, http.client.HTTPException):
            emit('directory_' + str(i) + '_', {'status': 'UNAVAILABLE'})
    print('session_status_scope=SELECTED_DIRECTORIES_ONLY\nsqlite_lock_wait=NOT_MEASURED\nprovider_inference=NOT_TESTED\nsafari_reconnect=NOT_TESTED', flush=True)
    first = sse(port, auth, '/global/event', 40)
    path = '/global/event'
    if first['http'] in (404, 405):
        path = '/event' + queries[0]
        first = sse(port, auth, path, 40)
    emit('sse_', first)
    emit('reconnect_', sse(port, auth, path, 8))
    # Compare the same directory statuses after the observation window.
    for i, query in enumerate(queries):
        try:
            emit('after_directory_' + str(i) + '_', status_counts(get_json(port, auth, '/session/status' + query)))
        except (OSError, ValueError, http.client.HTTPException):
            emit('after_directory_' + str(i) + '_', {'status': 'UNAVAILABLE'})
    print('diagnostic_scope=LOCAL_OBSERVATION_ONLY', flush=True)
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception:
        print('snapshot=UNAVAILABLE', flush=True)
        sys.exit(1)
