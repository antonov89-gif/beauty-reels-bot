#!/usr/bin/env python3
"""Graphify code-only extraction of synthetic files in an isolated temp directory."""
import json,os,shutil,subprocess,tempfile
from pathlib import Path
def emit(k,v):print(k+'='+str(v),flush=True)
exe=shutil.which('graphify');emit('graphify_present',bool(exe))
if not exe:raise SystemExit(0)
with tempfile.TemporaryDirectory(prefix='arena-graphify-e2e-') as d:
 p=Path(d);(p/'sample.py').write_text('def render_scene(frame):\n    return encode_frame(frame)\n\ndef encode_frame(frame):\n    return frame * 2\n')
 env={'HOME':d,'PATH':os.environ.get('PATH',''),'LANG':'C.UTF-8','NO_COLOR':'1','HTTP_PROXY':'http://127.0.0.1:9','HTTPS_PROXY':'http://127.0.0.1:9','ALL_PROXY':'http://127.0.0.1:9','NO_PROXY':''}
 try:
  r=subprocess.run([exe,'extract','.','--code-only'],cwd=d,env=env,stdin=subprocess.DEVNULL,capture_output=True,timeout=60)
  emit('extract_exit',r.returncode)
  files=[x for x in p.rglob('*.json') if x.is_file() and x.stat().st_size<2000000]
  # Content is synthetic only; emit booleans, never raw graph contents.
  combined='\n'.join(x.read_text(errors='replace') for x in files)
  emit('json_artifacts',len(files));emit('render_symbol_found','render_scene' in combined);emit('encode_symbol_found','encode_frame' in combined)
  if r.returncode==0:
   q=subprocess.run([exe,'cluster-only','.','--no-label'],cwd=d,env=env,stdin=subprocess.DEVNULL,capture_output=True,timeout=60)
   emit('cluster_exit',q.returncode);emit('graph_report_created',bool(list(p.rglob('GRAPH_REPORT.md'))))
 except Exception as e:emit('graphify_test_error',type(e).__name__)
