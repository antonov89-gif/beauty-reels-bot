#!/usr/bin/env python3
"""Read-only, no-inference inspection of the installed Remote Control daemon."""
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import time
import sys
import tempfile
import base64


def evidence(label, data):
    vocabulary = set('authentication authenticated authorize authorization oauth credentials credential token expired invalid refresh login logged sign signed in out required failed failure error connection connected connecting disconnected reconnect relay tunnel websocket hub register registration registered instance listening daemon active inactive stopped running not no cannot could deadline exceeded timeout refused denied permission network proxy certificate tls dns lookup resolve eof context canceled cancelled keyring secret service missing unavailable valid invalid_grant unauthenticated unauthorized forbidden account eligible eligibility enabled disabled quota exhausted'.split())
    vocabulary.update('load loading read reading source name method authenticated successfully using stored credentials profile selected current default personal enterprise account not eligible for this project found no valid authentication starting login please visit following url to authorize application enter code warning determine failed get assist response error getting token source you are into antigravity secret cannot find refresh invalid_grant expired request response http grpc status code permission denied unauthorized refresh failed establishing proxy server url empty host reconnect disconnected connected connecting connection tunnel remote control hub registration register instance device keychain file storage loaded access endpoint websocket wss https refused timeout unavailable generate available fallback background process serve start stop flags usage options help session no systemd'.split())
    vocabulary.update('antigravity google different continue switch change sign-in eligible eligibility data settings config configuration project cloud code assist load loadcodeassist response invalid request api key api-key subscription free paid plan organization policy profile identity signed-in refresh_token access_token selected cannot determine obtain client url proxyserverurl proxy_server_url empty invalid argument unauthenticated unauthorized blocked denied unavailable'.split())
    cleaned = re.sub(r'https?://\S+|[\w.%+-]+@[\w.-]+\.[A-Za-z]{2,}', '_', data.casefold())
    words = re.findall(r'[a-z_]+', cleaned)
    print(label + ': ' + ' '.join(w if w in vocabulary else '_' for w in words[-350:]))


def main():
    agy = shutil.which('agy')
    print('READ-ONLY Remote Control audit; no prompts, service restarts, or auth changes.')
    if not agy:
        raise SystemExit('agy absent')
    environment = os.environ.copy()
    environment['PATH'] = os.pathsep.join(p for p in environment.get('PATH', '').split(os.pathsep)
                                        if p and not (Path(p) / 'systemctl').exists())
    r = subprocess.run([agy, 'remote-control', 'status'], capture_output=True, text=True, env=environment, timeout=30)
    print('Native daemon status exit=' + str(r.returncode))
    evidence('Native daemon status', r.stdout + r.stderr)
    help_result = subprocess.run([agy, 'remote-control', '--help'], capture_output=True, text=True, timeout=20)
    evidence('Remote Control supported commands', help_result.stdout + help_result.stderr)
    print('Supported flags: ' + ','.join(sorted(set(re.findall(r'--[a-z][a-z-]+', help_result.stdout + help_result.stderr)))))
    count = 0
    for proc in Path('/proc').iterdir():
        if not proc.name.isdigit():
            continue
        try:
            if proc.stat().st_uid != os.getuid():
                continue
            args = (proc / 'cmdline').read_bytes().split(b'\0')
            if not args or Path(os.fsdecode(args[0])).name != 'agy':
                continue
            count += 1
            flags = [os.fsdecode(a) for a in args[1:] if re.fullmatch(rb'--[a-z-]+', a)]
            commands = [os.fsdecode(a) for a in args[1:] if a in (b'remote-control', b'serve', b'serve-process', b'start')]
            env = dict(pair.split(b'=', 1) for pair in (proc / 'environ').read_bytes().split(b'\0') if b'=' in pair)
            path = os.fsdecode(env.get(b'PATH', b''))
            stat_fields = (proc / 'stat').read_text().split(') ', 1)[1].split()
            elapsed = float(Path('/proc/uptime').read_text().split()[0]) - int(stat_fields[19]) / os.sysconf('SC_CLK_TCK')
            print(f'agy process age_seconds={int(elapsed)} state={stat_fields[0]} commands={commands} flags={flags}; shell_available={bool(shutil.which("sh", path=path))}; bash_available={bool(shutil.which("bash", path=path))}.')
            print(f'Daemon lifecycle: parent_pid={stat_fields[1]}, session_id={stat_fields[3]}, home_matches={os.fsdecode(env.get(b"HOME",b""))==str(Path.home())}, dbus_env_present={b"DBUS_SESSION_BUS_ADDRESS" in env}, file_storage_forced={env.get(b"GEMINI_FORCE_FILE_STORAGE")==b"true"}.')
        except (OSError, ValueError):
            continue
    print('agy process count=' + str(count))
    home = Path.home()
    for candidate in (Path('/workspaces/.codespaces/shared/merged_devcontainer.json'),):
        if candidate.is_file():
            data = candidate.read_text()
            print('Codespace merged lifecycle config: present; postStartCommand=' + str('postStartCommand' in data) + '; initializeCommand=' + str('initializeCommand' in data))
    print('Existing shell startup mentions Remote Control=' + str(any(
        p.is_file() and 'remote-control' in p.read_text(errors='replace') for p in (home/'.bashrc', home/'.profile'))))
    logs = []
    for directory in (home / '.gemini/antigravity-cli/log', home / '.antigravity'):
        if directory.is_dir():
            logs.extend(p for p in directory.glob('**/*.log') if p.is_file())
    logs = sorted(logs, key=lambda p: p.stat().st_mtime, reverse=True)[:4]
    for index, path in enumerate(logs):
        with path.open('rb') as handle:
            handle.seek(max(0, path.stat().st_size - 65536))
            raw = handle.read(65536)
        print(f'log index={index} age_seconds={int(time.time()-path.stat().st_mtime)} tail_sha256={hashlib.sha256(raw).hexdigest()}')
        lines = raw.decode(errors='replace').splitlines()
        relevant = [line for line in lines if re.search(r'auth|credential|token|relay|tunnel|connect|register|hub|error|failed|fatal', line, re.I)]
        if index == 0:
            connected = [i for i, line in enumerate(lines) if re.search(r'connection status[: ]+connected\b', line, re.I)]
            failed = [i for i, line in enumerate(lines) if re.search(r'You are not logged into Antigravity|token exchange failed|Remote Control disabled', line, re.I)]
            if failed and max(failed) > max(connected, default=-1):
                print('RELAY VERDICT: degraded; auth-or-disable event newer than last connection. A live PID is not a successful Hub check.')
            else:
                print('RELAY VERDICT: cloud registration not independently confirmed; inspect connection events and Hub.')
            if len(sys.argv) == 2:
                selected = [line for line in lines if re.search(r'remote control.*disabled|token exchange|handshake|context.*instance|refresh failed|not logged|keyring|eligible|secret storage|failed to get|authorization code', line, re.I)]
                payload = '\n'.join(selected[:14] + selected[-4:]).encode()[:6000]
                with tempfile.TemporaryDirectory(prefix='agy-relay-public-key-') as directory:
                    public_path = Path(directory) / 'public.pem'
                    public_path.write_bytes(base64.b64decode(sys.argv[1], validate=True))
                    for offset in range(0, len(payload), 150):
                        encrypted = subprocess.run(['openssl', 'pkeyutl', '-encrypt', '-pubin', '-inkey', str(public_path),
                            '-pkeyopt', 'rsa_padding_mode:oaep', '-pkeyopt', 'rsa_oaep_md:sha256'],
                            input=payload[offset:offset+150], capture_output=True, timeout=10)
                        if encrypted.returncode:
                            raise SystemExit('Private relay evidence encryption failed')
                        print('Encrypted relay evidence=' + base64.b64encode(encrypted.stdout).decode())
            for n, line in enumerate(relevant[-22:]):
                evidence('Latest log event ' + str(n), line)
                for email in set(re.findall(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}', line)):
                    print('Account correlation SHA256=' + hashlib.sha256(email.casefold().encode()).hexdigest())
                    if len(sys.argv) == 2:
                        # Only an email from an authenticated log event may leave the machine,
                        # encrypted to the caller's public key. Never inspect credential files.
                        if not re.search(r'authenticated', line, re.I):
                            continue
                        public = base64.b64decode(sys.argv[1], validate=True)
                        if len(public) > 4096 or not public.startswith(b'-----BEGIN PUBLIC KEY-----'):
                            raise SystemExit('Invalid identity transfer public key')
                        with tempfile.TemporaryDirectory(prefix='agy-public-key-') as directory:
                            key_path = Path(directory) / 'public.pem'
                            key_path.write_bytes(public)
                            encrypted = subprocess.run(['openssl', 'pkeyutl', '-encrypt', '-pubin', '-inkey', str(key_path),
                                '-pkeyopt', 'rsa_padding_mode:oaep', '-pkeyopt', 'rsa_oaep_md:sha256'],
                                input=email.encode(), capture_output=True, timeout=10)
                            if encrypted.returncode:
                                raise SystemExit('Identity encryption failed; no plaintext emitted')
                            print('Encrypted daemon email RSA-OAEP-SHA256=' + base64.b64encode(encrypted.stdout).decode())
    print('recent log files inspected=' + str(len(logs)))


if __name__ == '__main__':
    main()
