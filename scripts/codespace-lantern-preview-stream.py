#!/usr/bin/env python3
"""Stream only the one locally-created preview image, never other private assets."""
import os,stat,sys
p='/workspaces/.arena-lantern-film/preview-01/preview.jpg'
fd=os.open(p,os.O_RDONLY|os.O_NOFOLLOW)
with os.fdopen(fd,'rb') as f:
 s=os.fstat(f.fileno())
 if not stat.S_ISREG(s.st_mode) or not 0<s.st_size<=26000:raise ValueError('preview size or type invalid')
 sys.stdout.buffer.write(f.read())
