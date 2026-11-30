#!/usr/bin/env python3
"""Inspect state and registry schema names only; never transmit values or secrets."""
import json,re,os
from pathlib import Path
F=Path('/home/codespace/youtube-factory');R=Path('/workspaces/codespaces-blank')
def emit(k,v):print(k+'='+str(v),flush=True)
for label,p in {'factory':F/'state/project_state.json','checkout':R/'state/project_state.json'}.items():
 try:
  obj=json.loads(p.read_text());emit(label+'_object',isinstance(obj,dict))
  if not isinstance(obj,dict):continue
  for i,(k,v) in enumerate(obj.items()):
   if re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]{0,45}',k) and not re.search(r'(?i)(secret|token|key|password|credential|auth)',k):
    emit(label+'_key_'+str(i),k);emit(label+'_type_'+str(i),type(v).__name__)
    if isinstance(v,(list,dict)):emit(label+'_size_'+str(i),len(v))
 except Exception:emit(label+'_parse_error',True)
for label,p in {'factory_agents':F/'AGENTS.md','factory_claude':F/'.claude/agents','factory_skills':F/'.agents/skills','factory_memory':F/'memory','factory_mcp':F/'.mcp.json','checkout_agents':R/'AGENTS.md','shared_state':F/'state/arena_shared_memory.json','shared_instruction':F/'.opencode/instructions/arena-shared-memory.md'}.items():emit(label+'_exists',p.exists());emit(label+'_symlink',p.is_symlink())
try:
 obj=json.loads((F/'state/project_state.json').read_text())
 for field in ('completed_tasks','unfinished_tasks','checkpoints','sessions','tools','skills','agents','mcp','handover_to_arena','config_files'):
  val=obj.get(field);emit('live_field_'+field+'_present',field in obj);emit('live_field_'+field+'_type',type(val).__name__)
  if isinstance(val,list):
   for typ in ('str','dict','list'):emit('live_field_'+field+'_'+typ+'_count',sum(type(x).__name__==typ for x in val))
  if isinstance(val,dict):emit('live_field_'+field+'_count',len(val))
except Exception:pass
