"""Summarize a host-cycle check without returning full provider/config payloads.
Full expected/actual values remain in the original private report and API files.
"""
import hashlib,json,os,sys,time,subprocess
from pathlib import Path
os.umask(0o077);run,prior=sys.argv[1:3];assert run.isdigit() and prior=='47229952449'
home=Path.home();source=home/'.local/state/opencode-archive-diagnostics'/prior/'report.json'
inputs=home/'.local/state/opencode-cold-inputs'/prior
check=subprocess.run([sys.executable,'-B',str(inputs/'cold.py'),'after',prior],capture_output=True,text=True,timeout=120)
raw=source.read_bytes();d=json.loads(raw)
out={k:v for k,v in d.items() if k not in ('contexts','api_differences','container_log','router_log','freellm_log')}
out.update(operation=prior,readback_exit=check.returncode,full_private_report=str(source),full_private_report_sha256=hashlib.sha256(raw).hexdigest())
out['api_difference_metadata']=[{'context':x['context'],'endpoint':x['endpoint'],
    'expected_sha256':hashlib.sha256(json.dumps(x['expected'],sort_keys=True).encode()).hexdigest(),
    'actual_sha256':hashlib.sha256(json.dumps(x['actual'],sort_keys=True).encode()).hexdigest()} for x in d.get('api_differences',[])]
out['context_checks']=[]
for context,row in d.get('contexts',{}).items():
    item={'context':json.loads(context),'pty_empty':row.get('/pty')==[],'command_count':len(row.get('/command',[])),
          'session_status_idle':all(v.get('type')=='idle' for v in row.get('/session/status',{}).values())}
    if '/skill' in row:item['skills']=sorted(x['name'] for x in row['/skill'])
    if '/agent' in row:item['agents']=sorted(x['name'] for x in row['/agent'])
    if '/mcp' in row:item['mcp']={k:v.get('status') for k,v in row['/mcp'].items()}
    out['context_checks'].append(item)
out['native_startup_log_checks']={name:{'bytes':len(d.get(name,'')),'sha256':hashlib.sha256(d.get(name,'').encode()).hexdigest()} for name in ('container_log','router_log','freellm_log')}
folder=home/'.local/state/opencode-archive-diagnostics'/run;folder.mkdir(mode=0o700,exist_ok=True)
p=folder/'report.json';p.write_text(json.dumps(out));p.chmod(0o600)
print(json.dumps({'status':d.get('status'),'readback_exit':check.returncode,'report_sha256':hashlib.sha256(p.read_bytes()).hexdigest()}))

sys.exit(check.returncode)
