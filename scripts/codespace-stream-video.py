#!/usr/bin/env python3
import os,sys,stat
p='/workspaces/codespaces-blank/state/shorts_test.mp4'
fd=os.open(p,os.O_RDONLY|os.O_NOFOLLOW);s=os.fstat(fd)
if not stat.S_ISREG(s.st_mode) or not 0<s.st_size<50000000:raise RuntimeError('invalid_file')
with os.fdopen(fd,'rb') as f:
 while True:
  block=f.read(1048576)
  if not block:break
  sys.stdout.buffer.write(block)
