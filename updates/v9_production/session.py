#!/usr/bin/env python3
"""Read-only task-specific session context; never changes skills, agents or memory."""
import argparse, hashlib, json, subprocess, sys
from pathlib import Path
from layout import discover, LayoutError
p=argparse.ArgumentParser(); p.add_argument('--studio-root',required=True); p.add_argument('--task',required=True); a=p.parse_args()
r=Path(a.studio_root).resolve(); output={'status':'PARTIAL','skills':[],'agents':[],'memory':[],'note':'discovery only; actual startup and activation must be confirmed in each client'}
try:
    arena, studio=discover(r); output['studio_root']=str(arena); router=studio/'router.py'
except (LayoutError,OSError):
    arena=r; router=r/'__missing_router__'
for base in dict.fromkeys((r,arena)):
    for n in ('AGENTS.md','GLOBAL_MEMORY.md','SESSION_STATE.json','LEARNED_RULES.md','ASSETS.json'):
        f=base/n
        if f.is_file(): output['memory'].append({'path':str(f.relative_to(r)),'sha256':hashlib.sha256(f.read_bytes()).hexdigest()})
    for d in ('.agents/agents','.claude/agents'):
        f=base/d
        if f.is_dir(): output['agents'] += [str(x.relative_to(r)) for x in sorted(f.glob('*.md'))]
if router.is_file():
    try:
        res=subprocess.run([sys.executable,str(router),'--task',a.task,'--json'],cwd=arena,capture_output=True,text=True,timeout=20,check=True)
        route=json.loads(res.stdout); output['skills']=route.get('paths',[]); output['route_status']='PASS'
    except (OSError,ValueError,subprocess.SubprocessError): output['route_status']='BLOCKED'
else: output['route_status']='BLOCKED'
output['orchestration']='python3 '+str(Path(__file__).resolve().with_name('orchestrator.py'))+' --help'
print(json.dumps(output,indent=2,ensure_ascii=False))
