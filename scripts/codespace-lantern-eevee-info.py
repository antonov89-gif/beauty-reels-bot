#!/usr/bin/env python3
"""Read-only Blender EEVEE capability probe, no rendering."""
import os,shutil,subprocess
from pathlib import Path
b=shutil.which('blender')
if not b:raise SystemExit('blender_missing')
code="""import bpy,os
s=bpy.context.scene
print('PROBE_version='+'.'.join(map(str,bpy.app.version)))
print('PROBE_logical_cpus='+str(os.cpu_count()))
print('PROBE_has_scene_eevee='+str(hasattr(s,'eevee')))
if hasattr(s,'eevee'):
 for a in ('taa_render_samples','taa_samples'):
  if hasattr(s.eevee,a):print('PROBE_'+a+'='+str(getattr(s.eevee,a)))
print('PROBE_engines='+'_'.join(x.identifier for x in s.render.bl_rna.properties['engine'].enum_items))
"""
r=subprocess.run([b,'--background','--factory-startup','--disable-autoexec','--threads','2','--python-expr',code],env={'PATH':'/usr/bin:/bin','HOME':'/tmp','LANG':'C.UTF-8'},stdin=subprocess.DEVNULL,capture_output=True,text=True,timeout=60)
if r.returncode:raise SystemExit('probe_failed')
for line in r.stdout.splitlines():
 if line.startswith('PROBE_'):print(line[6:],flush=True)
