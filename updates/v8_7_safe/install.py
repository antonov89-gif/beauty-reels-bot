#!/usr/bin/env python3
"""Install a new, self-contained namespace only. No repository files are replaced."""
import argparse, hashlib, json, subprocess, sys
from pathlib import Path

EXPECTED = '461c1f7300d398164bba39261fe52518c14933f8'
SOURCE = Path(__file__).resolve().parent
FILES = ('doctor.py', 'router.py', 'shorts_test.py', 'session-guidance.md')

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def install(root):
    root = Path(root).resolve(strict=True)
    top = subprocess.run(['git', '-C', str(root), 'rev-parse', '--show-toplevel'], capture_output=True, text=True, check=True).stdout.strip()
    if Path(top).resolve() != root:
        raise ValueError('target must be the repository root')
    head = subprocess.run(['git', '-C', str(root), 'rev-parse', 'HEAD'], capture_output=True, text=True, check=True).stdout.strip()
    if head != EXPECTED:
        raise ValueError('HEAD does not equal reviewed target ' + EXPECTED)
    manifest = json.loads((SOURCE/'manifest.json').read_text())
    payload = {}
    for name in FILES:
        p = SOURCE/'payload'/name
        if p.is_symlink() or not p.is_file():
            raise ValueError('package integrity check failed: ' + name)
        payload[name] = p.read_bytes()
        if hashlib.sha256(payload[name]).hexdigest() != manifest['payload_sha256'][name]:
            raise ValueError('package integrity check failed: ' + name)
    target = root/'.unified-v87'
    if target.is_symlink():
        raise ValueError('target namespace is a symlink')
    if target.exists():
        if not target.is_dir() or any((target/n).is_symlink() or not (target/n).is_file() or digest(target/n) != manifest['payload_sha256'][n] for n in FILES):
            raise ValueError('namespace conflict: no changes made; inspect manually')
        return 'UNCHANGED: matching files already present'
    # Atomic mkdir claims the namespace; exclusive file creation never overwrites a path.
    # A crash can leave a partial namespace: the next run fails closed for manual inspection.
    target.mkdir()
    for name in FILES:
        with (target/name).open('xb') as out:
            out.write(payload[name])
    return 'INSTALLED: additive namespace only; no existing files overwritten'

def main():
    p = argparse.ArgumentParser(); p.add_argument('--repo', required=True); args = p.parse_args()
    try: print(install(args.repo))
    except (ValueError, OSError, subprocess.CalledProcessError) as e:
        print('BLOCKED:', e, file=sys.stderr); return 1
    return 0
if __name__ == '__main__': sys.exit(main())
