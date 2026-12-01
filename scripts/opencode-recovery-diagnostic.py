#!/usr/bin/env python3
"""Read-only, bounded diagnostics. Emits counts, never log lines or process args."""
import json,os,re,shutil,subprocess,time
from pathlib import Path
H=Path.home();result={}
def put(k,v):result[k]=v
mem={}
try:
 for line in Path('/proc/meminfo').read_text().splitlines():
  m=re.match(r'^(MemTotal|MemAvailable|SwapTotal|SwapFree):\s+(\d+)',line)
  if m:mem[m.group(1)]=int(m.group(2))
except OSError:pass
for k,v in mem.items():put('memory_'+k.lower()+'_kb',v)
for name in ('memory.current','memory.max','memory.events','cpu.max'):
 try:
  s=(Path('/sys/fs/cgroup')/name).read_text().strip()
  if name=='memory.events':
   for line in s.splitlines():
    k,_,v=line.partition(' ')
    if k in ('oom','oom_kill','oom_group_kill') and v.isdigit():put('cgroup_'+k,int(v))
  elif name in ('memory.current','memory.max'):put('cgroup_'+name.replace('.','_'),int(s) if s.isdigit() else 'unlimited')
  else:put('cgroup_cpu_limit_available',True)
 except OSError:put('cgroup_'+name.replace('.','_')+'_available',False)
try:
 total,used,free=shutil.disk_usage(H);put('disk_free_mb',free//1048576);put('disk_total_mb',total//1048576)
except OSError:put('disk_available',False)
def cpu():
 try:return [int(x) for x in Path('/proc/stat').read_text().splitlines()[0].split()[1:]]
 except (OSError,ValueError):return []
a=cpu();time.sleep(1);b=cpu()
if len(a)>=4 and len(a)==len(b):
 d=[y-x for x,y in zip(a,b)];total=sum(d);idle=d[3]+(d[4] if len(d)>4 else 0)
 if total>0:put('cpu_busy_percent',round(100*(total-idle)/total,1))
counts={'opencode_serve':0,'blender':0,'ffmpeg':0,'tunnel':0,'guardian':0}
for p in Path('/proc').iterdir():
 if not p.name.isdigit():continue
 try:
  args=(p/'cmdline').read_bytes().split(b'\0');exe=os.path.basename(args[0]).lower();text=b' '.join(args).lower()
  if b'opencode' in exe and b'serve' in args[1:]:counts['opencode_serve']+=1
  if b'blender' in exe:counts['blender']+=1
  if b'ffmpeg' in exe:counts['ffmpeg']+=1
  if any(x in exe for x in (b'code-tunnel',b'vscode-server',b'codespaces')):counts['tunnel']+=1
  if b'opencode-guardian' in text:counts['guardian']+=1
 except (OSError,IndexError):pass
for k,v in counts.items():put('process_'+k,v)
# Classify only the last 2 MB, never emit file contents or paths.
patterns={'oom':r'out of memory|oom.kill|killed process','provider':r'provider.{0,50}(error|timeout)|rate.limit|too many requests','api':r'\b(500|502|503|504)\b|uncaught exception|unhandled rejection','tunnel':r'tunnel.{0,50}(error|disconnect|fail)|port.forward.{0,50}(error|fail)'}
patterns.update({'sqlite':r'SQLITE_BUSY|SQLITE_LOCKED|database is locked', 'mcp':r'MCP.{0,80}(timeout|disconnect|error|failed)'})
log=H/'.opencode-serve.log'
try:
 if log.is_symlink() or not log.is_file():raise OSError()
 with log.open('rb') as f:
  f.seek(0,2);size=f.tell();f.seek(max(0,size-2000000));text=f.read().decode('utf8','replace')
 put('server_log_available',True);put('server_log_tail_truncated',size>2000000);put('server_log_age_seconds',max(0,int(time.time()-log.stat().st_mtime)))
 for k,p in patterns.items():put('server_log_'+k+'_matches',len(re.findall(p,text,re.I)))
except OSError:put('server_log_available',False)
try:
 r=subprocess.run(['journalctl','-k','--since','24 hours ago','--lines=2000','--no-pager','-q'],stdin=subprocess.DEVNULL,capture_output=True,text=True,timeout=8)
 put('kernel_journal_available',r.returncode==0)
 if r.returncode==0:
  put('kernel_journal_lines',len(r.stdout.splitlines()))
  for k,p in {'oom':patterns['oom'],'tunnel':patterns['tunnel']}.items():put('kernel_journal_'+k+'_matches',len(re.findall(p,r.stdout,re.I)))
except (OSError,subprocess.TimeoutExpired):put('kernel_journal_available',False)
try:
 r=subprocess.run(['journalctl','--user','--since','24 hours ago','--lines=2000','--no-pager','-q'],stdin=subprocess.DEVNULL,capture_output=True,text=True,timeout=8)
 put('user_journal_available',r.returncode==0)
 if r.returncode==0:
  put('user_journal_lines',len(r.stdout.splitlines()))
  put('user_journal_tunnel_matches',len(re.findall(patterns['tunnel'],r.stdout,re.I)))
except (OSError,subprocess.TimeoutExpired):put('user_journal_available',False)
put('diagnostic_scope','counts_only_no_root_cause_claim')
for k,v in result.items():print(f'{k}={v}',flush=True)
