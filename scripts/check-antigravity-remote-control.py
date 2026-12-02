#!/usr/bin/env python3
"""Read-only, no-inference inspection of the installed Remote Control daemon."""
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import time


def evidence(label, data):
    vocabulary = set('authentication authenticated authorize authorization oauth credentials credential token expired invalid refresh login logged sign signed in out required failed failure error connection connected connecting disconnected reconnect relay tunnel websocket hub register registration registered instance listening daemon active inactive stopped running not no cannot could deadline exceeded timeout refused denied permission network proxy certificate tls dns lookup resolve eof context canceled cancelled keyring secret service missing unavailable valid invalid_grant unauthenticated unauthorized forbidden account eligible eligibility enabled disabled quota exhausted'.split())
    words = re.findall(r'[A-Za-z0-9_@./:+?=-]+', data.casefold())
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
            env = dict(pair.split(b'=', 1) for pair in (proc / 'environ').read_bytes().split(b'\0') if b'=' in pair)
            path = os.fsdecode(env.get(b'PATH', b''))
            stat_fields = (proc / 'stat').read_text().split(') ', 1)[1].split()
            elapsed = float(Path('/proc/uptime').read_text().split()[0]) - int(stat_fields[19]) / os.sysconf('SC_CLK_TCK')
            print(f'agy process age_seconds={int(elapsed)} state={stat_fields[0]} flags={flags}; shell_available={bool(shutil.which("sh", path=path))}; bash_available={bool(shutil.which("bash", path=path))}.')
        except (OSError, ValueError):
            continue
    print('agy process count=' + str(count))
    home = Path.home()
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
        evidence('Recent relevant log tail', '\n'.join(relevant[-16:]))
    print('recent log files inspected=' + str(len(logs)))


if __name__ == '__main__':
    main()
