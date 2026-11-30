#!/usr/bin/env python3
"""Bundle only explicitly selected existing tracked public files; no local private state."""
import hashlib,json,os,subprocess,sys,tarfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
EXACT=['AGENTS.md','GLOBAL_MEMORY.md','SESSION_STATE.json','AGENT_REGISTRY.json','MCP_REGISTRY.json','GLOBAL_SKILL_REGISTRY.json','TOOL_REGISTRY.json','SKILL_UNION.json','docs/opencode-independent-audit-2026-11-30.md','docs/freeapi-recovery-2026-11-30.md','docs/continuation-checkpoint-2026-11-30.md','docs/integration-checkpoint-2026-11-30.md','shared_memory/contract.json','shared_memory/README.md','shared_memory/tasks/frame-duration.json','shared_memory/tasks/frame-duration-result.json']
PREFIX=('memory/global/','.agents/skills/','.claude/agents/')
def main(out):
 tracked=subprocess.run(['git','-C',str(ROOT),'ls-files','-z'],capture_output=True,check=True).stdout.decode().split('\0')
 selected=sorted(p for p in tracked if p in EXACT or (p.startswith(PREFIX) and (p.startswith('memory/global/') or p.endswith('/SKILL.md') or (p.startswith('.claude/agents/') and p.endswith('.md')))))
 if not set(EXACT).issubset(selected):raise RuntimeError('missing_source')
 files={}
 for rel in selected:
  p=ROOT/rel
  if p.is_symlink() or not p.is_file() or p.stat().st_size>1000000:raise RuntimeError('unsafe_file')
  data=p.read_bytes()
  if b'\x00' in data:raise RuntimeError('binary_file')
  files[rel]=hashlib.sha256(data).hexdigest()
 rev=subprocess.run(['git','-C',str(ROOT),'rev-parse','HEAD'],capture_output=True,text=True,check=True).stdout.strip()
 metadata=json.dumps({'schema':'arena-reference-snapshot/v1','revision':rev,'files':files},sort_keys=True,indent=2).encode()+b'\n'
 with tarfile.open(out,'w:gz') as tar:
  import io
  info=tarfile.TarInfo('SNAPSHOT.json');info.size=len(metadata);info.mode=0o600;info.mtime=0;tar.addfile(info,io.BytesIO(metadata))
  for rel in selected:
   data=(ROOT/rel).read_bytes()
   if hashlib.sha256(data).hexdigest()!=files[rel]:raise RuntimeError('source_changed')
   info=tarfile.TarInfo(rel);info.size=len(data);info.mode=0o600;info.mtime=0;tar.addfile(info,io.BytesIO(data))
 print('snapshot_file_count='+str(len(selected)))
if __name__=='__main__':main(sys.argv[1])
