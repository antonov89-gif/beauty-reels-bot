#!/usr/bin/env python3
"""Stream only the one locally-created preview image, never other private assets."""
import os,stat,sys
name=sys.argv[1] if len(sys.argv)>1 else 'preview-01'
if name not in ('preview-01','preview-02','preview-03'):raise ValueError('invalid preview')
p=f'/workspaces/.arena-lantern-film/{name}/preview.jpg'
fd=os.open(p,os.O_RDONLY|os.O_NOFOLLOW)
with os.fdopen(fd,'rb') as f:
 s=os.fstat(f.fileno())
 if not stat.S_ISREG(s.st_mode) or not 0<s.st_size<=26000:raise ValueError('preview size or type invalid')
 sys.stdout.buffer.write(f.read())
