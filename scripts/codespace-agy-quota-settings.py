#!/usr/bin/env python3
"""Classify only overage settings in known CLI config; never read tokens."""
import json,os
from pathlib import Path
def emit(k,v):print(k+'='+str(v),flush=True)
h=Path.home();paths=[h/'.gemini/antigravity-cli/settings.json',h/'.config/Antigravity/User/settings.json'];values=[];present=0
for p in paths:
 try:
  if p.is_symlink() or not p.is_file() or p.stat().st_uid!=os.getuid() or p.stat().st_size>1000000:continue
  present+=1;data=json.loads(p.read_text())
  def walk(v):
   if isinstance(v,dict):
    for k,x in v.items():
     key=''.join(c for c in str(k).lower() if c.isalnum())
     if 'overage' in key and 'credit' in key and isinstance(x,(str,bool)):values.append(x)
     else:walk(x)
   elif isinstance(v,list):
    for x in v:walk(x)
  walk(data)
 except (ValueError,OSError):pass
emit('known_settings_files_present',present);emit('credit_overage_fields_found',len(values));emit('credit_overage_never_explicit',any(isinstance(v,str) and v.lower()=='never' for v in values));emit('credit_overage_always_explicit',any(isinstance(v,str) and v.lower()=='always' for v in values));emit('account_quota_verified',False)
