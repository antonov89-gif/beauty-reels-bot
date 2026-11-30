#!/usr/bin/env python3
"""Install only new V9 files in a new namespace, and only on the stated V8.7 HEAD."""
import argparse, hashlib, json, subprocess, sys
from pathlib import Path
SRC=Path(__file__).resolve().parent
TARGET_HEAD='461c1f7300d398164bba39261fe52518c14933f8'
FILES=('orchestrator.py','recover.py','session.py','layout.py','README.md')
def install(root):
    root=Path(root).resolve(strict=True)
    def git(*args): return subprocess.run(['git','-C',str(root),*args],capture_output=True,text=True,check=True).stdout.strip()
    if Path(git('rev-parse','--show-toplevel')).resolve()!=root: raise ValueError('not repository root')
    if git('rev-parse','HEAD')!=TARGET_HEAD: raise ValueError('target HEAD mismatch')
    manifest=json.loads((SRC/'manifest.json').read_text())
    payload={}
    for name in FILES:
        p=SRC/name
        if p.is_symlink() or not p.is_file(): raise ValueError('invalid package file')
        payload[name]=p.read_bytes()
        if hashlib.sha256(payload[name]).hexdigest()!=manifest['payload_sha256'][name]: raise ValueError('package hash mismatch')
    dst=root/'.unified-v9'
    if dst.is_symlink(): raise ValueError('namespace is symlink')
    if dst.exists():
        if not dst.is_dir() or any((dst/n).is_symlink() or not (dst/n).is_file() or hashlib.sha256((dst/n).read_bytes()).hexdigest()!=manifest['payload_sha256'][n] for n in FILES): raise ValueError('existing namespace differs; no changes made')
        return 'UNCHANGED'
    dst.mkdir()
    for name in FILES:
        with (dst/name).open('xb') as f: f.write(payload[name])
    return 'INSTALLED (add-only; no existing component changed)'
def main():
    p=argparse.ArgumentParser(); p.add_argument('--repo',required=True); a=p.parse_args()
    try: print(install(a.repo)); return 0
    except (ValueError,OSError,subprocess.SubprocessError) as e: print('BLOCKED: '+str(e),file=sys.stderr); return 1
if __name__=='__main__': sys.exit(main())
