#!/usr/bin/env python3
"""Use an existing repository router; never invent a tool or execute a production task."""
import argparse, json, subprocess, sys
from pathlib import Path
root=Path(__file__).resolve().parent.parent
p=argparse.ArgumentParser(); p.add_argument('--task', required=True); a=p.parse_args()
router=root/'scripts/studio/router.py'
if not router.is_file():
    print(json.dumps({'status':'BLOCKED','reason':'existing V8 router not found; inspect V8.7 routing manually'})); sys.exit(1)
try:
    r=subprocess.run([sys.executable,str(router),'--task',a.task,'--json'], cwd=root, capture_output=True, text=True, timeout=20)
    if r.returncode: raise ValueError('router failed')
    data=json.loads(r.stdout)
except (OSError, subprocess.TimeoutExpired, ValueError):
    print(json.dumps({'status':'BLOCKED','reason':'existing router failed or returned invalid JSON'})); sys.exit(1)
print(json.dumps({'status':'ROUTED_NOT_EXECUTED','recommendation':data,'note':'Check actual tool capabilities; each paid call needs owner approval'},ensure_ascii=False,indent=2))
