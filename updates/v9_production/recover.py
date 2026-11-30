#!/usr/bin/env python3
"""Opt-in recovery of missing, pinned local media dependencies into an isolated venv."""
import argparse, importlib.util, json, os, shutil, subprocess, sys
from pathlib import Path
PINS={'imageio_ffmpeg':'imageio-ffmpeg==0.6.0','numpy':'numpy==2.2.6','PIL':'Pillow==11.3.0'}

def inspect():
    return {name: bool(importlib.util.find_spec(name)) for name in PINS}

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--restore',action='store_true'); p.add_argument('--runtime',help='absolute path for a NEW dedicated runtime outside the repo'); a=p.parse_args()
    found=inspect()
    missing=[name for name,present in found.items() if not present and not (name=='imageio_ffmpeg' and shutil.which('ffmpeg'))]
    if not a.restore:
        print(json.dumps({'present_modules':found,'system_ffmpeg':bool(shutil.which('ffmpeg')),'missing':missing,'action':'REPORT ONLY; no installs'},indent=2)); return 0
    if not missing:
        print(json.dumps({'action':'NONE','reason':'all required imports or system ffmpeg already available; no reinstall'})); return 0
    if not a.runtime: p.error('--restore requires --runtime (a new isolated path outside the repository)')
    runtime=Path(a.runtime).expanduser()
    if not runtime.is_absolute(): p.error('--runtime must be absolute')
    if runtime.exists() or runtime.is_symlink(): p.error('runtime already exists; refusing to modify it')
    runtime=runtime.resolve()
    source=Path(__file__).resolve()
    repo=source.parent.parent if source.parent.name=='.unified-v9' else source.parents[2]
    if runtime==repo or repo in runtime.parents: p.error('runtime must be outside the repository')
    if runtime.exists() or runtime.is_symlink(): p.error('runtime already exists; refusing to modify it')
    try:
        subprocess.run([sys.executable,'-m','venv','--system-site-packages',str(runtime)],check=True,timeout=120)
        py=runtime/'bin'/'python'
        env=dict(os.environ); env['PIP_DISABLE_PIP_VERSION_CHECK']='1'; env['PIP_NO_INPUT']='1'
        cmd=[str(py),'-m','pip','--isolated','install','--no-input','--disable-pip-version-check']+[PINS[x] for x in missing]
        subprocess.run(cmd,env=env,check=True,timeout=600)
        # Actual import, including binary dependencies, not just module presence.
        check='import '+','.join(PINS)
        # ffmpeg system binary is a valid alternative to imageio-ffmpeg.
        if 'imageio_ffmpeg' not in missing and not found['imageio_ffmpeg']: check='import numpy,PIL'
        subprocess.run([str(py),'-c',check],check=True,timeout=60)
        print(json.dumps({'action':'RESTORED_IN_ISOLATED_VENV','packages':[PINS[x] for x in missing],'python':str(py),'note':'existing tools not changed; use this interpreter for the orchestrator'})); return 0
    except (OSError,subprocess.SubprocessError) as e:
        print(json.dumps({'action':'BLOCKED','reason':type(e).__name__,'note':'inspect isolated runtime; no existing installation was changed'})); return 1
if __name__=='__main__': sys.exit(main())
