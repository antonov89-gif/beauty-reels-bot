#!/usr/bin/env python3
"""Fail closed if Blender or FFmpeg is running before an isolated recovery test."""
import os,sys
from pathlib import Path
for p in Path('/proc').iterdir():
 if not p.name.isdigit():continue
 try:
  exe=os.path.basename((p/'cmdline').read_bytes().split(bytes([0]))[0]).lower()
  if b'blender' in exe or b'ffmpeg' in exe:sys.exit(1)
 except OSError:pass
