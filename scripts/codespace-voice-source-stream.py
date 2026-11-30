#!/usr/bin/env python3
"""Stream only the two user-selected files; no credentials or additional files."""
import base64,json,os,re,stat,sys
from pathlib import Path
base=Path('/home/codespace/youtube-factory')
files={'source':base/'assets/catalog/voice_director.py','handover':base/'state/HANDOVER_PACKAGE_VOICE_DIRECTOR.md'}
result={}
for name,path in files.items():
 fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW)
 with os.fdopen(fd,'rb') as f:
  st=os.fstat(f.fileno())
  if not stat.S_ISREG(st.st_mode) or not 0<st.st_size<=50000:raise ValueError('unexpected source size or type')
  data=f.read(); text=data.decode('utf8')
  if re.search(r'(?i)(?:sk-[a-z0-9]{24,}|AIza[0-9A-Za-z_-]{30,}|gh[pousr]_[A-Za-z0-9]{30,}|-----BEGIN [A-Z ]*PRIVATE KEY-----)',text):raise ValueError('credential-like content refused')
  result[name]=base64.b64encode(data).decode('ascii')
sys.stdout.write(json.dumps(result))
