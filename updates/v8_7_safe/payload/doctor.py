#!/usr/bin/env python3
"""Bounded local diagnostics; no installation, downloads, provider requests or secrets."""
import json, shutil, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent

def run(argv, timeout=20):
    try:
        return subprocess.run(argv, cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=timeout).returncode == 0
    except (OSError, subprocess.TimeoutExpired): return False

def command(exe, args, functional_label):
    path = shutil.which(exe)
    ok = bool(path and run([path]+args))
    return {'INSTALLED': bool(path), 'FUNCTIONAL': ok, 'functional_scope': functional_label if ok else 'not verified', 'INTEGRATED': False, 'E2E_VERIFIED': False, 'BLOCKED': None if ok else 'missing or probe failed'}

def main():
    checks = {
        'RTK': command('rtk',['gain'], 'rtk gain identity and command'),
        'FFmpeg': command('ffmpeg',['-v','error','-f','lavfi','-i','color=black:s=16x16:r=1:d=1','-frames:v','1','-f','null','-'], 'one-frame lavfi encode to null'),
        'ffprobe': command('ffprobe',['-version'], 'version only'),
        'Spec Kit': command('specify',['--version'], 'version only'),
    }
    whisper = shutil.which('whisper')
    checks['Whisper'] = {'INSTALLED': bool(whisper), 'FUNCTIONAL': False, 'INTEGRATED': False, 'E2E_VERIFIED': False, 'BLOCKED': 'local speech inference and model weights not tested'}
    for name, paths in {
        'FreeLLMAPI': ['vendor/freellmapi'],
        'OpenMontage': ['vendor/openmontage'],
        'Graphify': ['graphify-out'],
        'Context Mode': ['scripts/studio'],
    }.items():
        checks[name] = {'INSTALLED': None, 'FUNCTIONAL': False, 'INTEGRATED': False, 'E2E_VERIFIED': False, 'BLOCKED': 'not verified; possible source path present: '+str(any((ROOT/x).exists() for x in paths))}
    print(json.dumps({'checks':checks, 'note':'false or null means not proven; version probes do not prove workloads; no E2E claimed'}, indent=2))
    return 0
if __name__ == '__main__': sys.exit(main())
