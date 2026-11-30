#!/usr/bin/env python3
"""Run one local authenticated non-LLM API check using existing credentials."""
import importlib.util,os,re,subprocess,sys
from pathlib import Path
here=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('safe_guardian',here/'opencode-guardian-safe.py');module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
values=module.read_env();env=os.environ.copy();env['OPENCODE_SERVER_PASSWORD']=values['OPENCODE_SERVER_PASSWORD']
r=subprocess.run(['bash',str(here/'check-api.sh'),'http://127.0.0.1:4096','local','--deep'],env=env,stdin=subprocess.DEVNULL,capture_output=True,text=True,timeout=160)
for line in r.stdout.splitlines():
 if re.fullmatch(r'[a-z_]+=[A-Za-z0-9_./-]+',line):print(line,flush=True)
if r.returncode:print('api_check_result=FAILED',flush=True);sys.exit(1)
print('api_check_result=PASS',flush=True)
