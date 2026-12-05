#!/usr/bin/env python3
"""Register the already verified original MCPs using official installed CLIs."""
import asyncio,hashlib,json,os,pathlib,shutil,stat,subprocess,sys,time
P=pathlib.Path;HOME=P.home();TB=P('/workspaces/.factory-toolbox');STATE=HOME/'.local/state/factory-toolbox-transfer-30c5f606'

def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def run(args,home,timeout=40):
 env={k:v for k,v in os.environ.items() if k in ['PATH','LANG','TMPDIR']}
 env.update(HOME=str(home),XDG_CONFIG_HOME=str(home/'.config'),HEADROOM_OFFLINE='1',PYTHONDONTWRITEBYTECODE='1')
 p=subprocess.Popen(args,env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=True)
 try:out,err=p.communicate(timeout=timeout)
 except subprocess.TimeoutExpired:
  import signal
  os.killpg(p.pid,signal.SIGTERM);out,err=p.communicate(timeout=5);raise RuntimeError('bounded official CLI timeout')
 if p.returncode:raise RuntimeError('official CLI failed: '+args[0]+' '+str(p.returncode)+' '+(out+err).decode(errors='replace')[-3000:])
 return (out+err).decode(errors='replace')

def config(p):return json.loads(p.read_text()) if p.exists() else {}
def assert_preserved(before,after,defs):
 for k,v in before.items():
  if k=='mcpServers':
   if any(after.get(k,{}).get(name)!=entry for name,entry in v.items()):raise ValueError('existing MCP entry changed')
  elif after.get(k)!=v:raise ValueError('existing agent setting changed')
 for name,expected in defs.items():
  actual=after.get('mcpServers',{}).get(name,{})
  if actual.get('command')!=expected['command'] or actual.get('args',[])!=expected['args']:raise ValueError('registered MCP command differs')

def add(agent,name,row,home):
 exe=shutil.which(agent)
 if not exe:raise ValueError('required installed CLI absent')
 if agent=='agy':args=[exe,'mcp','add','--type','stdio',name,'--',row['command'],*row['args']]
 else:args=[exe,'mcp','add','--scope','user','--transport','stdio',name,row['command'],'--',*row['args']]
 return run(args,home)

async def probe(defs):
 from mcp import ClientSession,StdioServerParameters
 from mcp.client.stdio import stdio_client
 out={}
 for name,entry in defs.items():
  env={k:v for k,v in os.environ.items() if k in ['HOME','PATH','LANG']}
  params=StdioServerParameters(command=entry['command'],args=entry['args'],env=env)
  async with stdio_client(params) as (r,w):
   async with ClientSession(r,w,read_timeout_seconds=120) as c:
    await c.initialize();names={t.name for t in (await c.list_tools()).tools}
    if name=='factory-memory':
     if names!={'palace_query'}:raise ValueError('read-only tool boundary')
     result=await c.call_tool('palace_query',{'target':'search','query':'OpenCode shared memory','wing':'factory_shared','limit':2})
     payload=json.loads(result.content[0].text)
     if result.is_error or not payload.get('results'):raise ValueError('actual recall failed')
     out[name]={'handshake':True,'read_only':True,'hits':len(payload['results'])}
    else:
     result=await c.call_tool('headroom_compress',{'content':'INFO offline fixture\n'*100+'FATAL retained marker\n'})
     payload=json.loads(result.content[0].text)
     if result.is_error or payload.get('tokens_saved',0)<=0 or 'FATAL retained marker' not in payload.get('compressed',''):raise ValueError('actual compression failed')
     out[name]={'handshake':True,'tokens_saved':payload['tokens_saved']}
 return out


def main():
 os.umask(0o077)
 if str(HOME)!='/home/codespace':raise ValueError('wrong host')
 folder=STATE/('agents-'+sys.argv[1]);folder.mkdir(mode=0o700)
 result={'phase':'starting','model_requests':0,'auth_reset':False}
 def save():
  temp=folder/'result.tmp';temp.write_text(json.dumps(result,sort_keys=True));os.replace(temp,folder/'result.private.json')
 save()
 try:
  plugin=HOME/'.config/opencode/plugins/factory-toolbox.js'
  if digest(plugin)!='036d64fbbbdc376d280f9dc2635c074e92d5c6567b7f2780baa7345cdd2241d3':raise ValueError('plugin identity changed')
  text=plugin.read_text();defs=json.loads(text.split('const entries = ',1)[1].split(';',1)[0])
  defs={name:{'command':row['command'][0],'args':row['command'][1:]} for name,row in defs.items()}
  paths={'agy':HOME/'.gemini/config/mcp_config.json','gemini':HOME/'.gemini/settings.json'}
  originals={a:config(p) for a,p in paths.items()}
  for a,data in originals.items():
   if set(data.get('mcpServers',{}))&set(defs):raise ValueError('agent namespace exists; inspect before replay')
  result['isolated_tests']={}
  for agent,real in paths.items():
   fixture=folder/('fixture-'+agent);(fixture/'.gemini/config').mkdir(mode=0o700,parents=True)
   fp=fixture/real.relative_to(HOME)
   marker={'mcpServers':{'preserve-existing':{'command':'/usr/bin/true','args':[]}}}
   fp.write_text(json.dumps(marker))
   before=digest(real) if real.exists() else None
   # Prove HOME isolation before the first config mutation.
   listed=run([shutil.which(agent),'mcp','list'],fixture,timeout=60)
   if 'preserve-existing' not in listed:raise ValueError('official CLI ignores fixture HOME')
   for name,row in defs.items():add(agent,name,row,fixture)
   assert_preserved(marker,config(fp),defs)
   if (digest(real) if real.exists() else None)!=before:raise ValueError('fixture touched real config')
   result['isolated_tests'][agent]={'preserved_existing':True,'real_config_unchanged':True};save()
  existing=[p for p in paths.values() if p.exists()]
  for p in existing:
   s=p.lstat()
   if not stat.S_ISREG(s.st_mode) or s.st_uid!=os.getuid():raise ValueError('unsafe agent config')
  archive=folder/'agent-configs.private.tar'
  subprocess.run(['tar','--acls','--xattrs','--numeric-owner','-cpf',str(archive),*map(str,existing)],capture_output=True,check=True)
  subprocess.run(['tar','-C','/','--acls','--xattrs','--compare','-f',str(archive)],capture_output=True,check=True)
  result['backup_sha256']=digest(archive);result['agents']={};save()
  for agent,path in paths.items():
   if config(path)!=originals[agent]:raise ValueError('agent config changed concurrently')
   mode=stat.S_IMODE(path.stat().st_mode) if path.exists() else 0o600
   for name,row in defs.items():
    before=config(path)
    result['phase']='before-'+agent+'-'+name;save()
    output=add(agent,name,row,HOME)
    result.setdefault('private_cli_output',[]).append(output);save()
    # Each successful official call must preserve every earlier setting.
    assert_preserved(before,config(path),{name:row})
   os.chmod(path,mode)
   assert_preserved(originals[agent],config(path),defs)
   configured={name:config(path)['mcpServers'][name] for name in defs}
   result['agents'][agent]={'registered':list(configured),'exact_commands_verified':True,'mcp_calls':asyncio.run(probe(configured))};save()
  # Native Gemini connection discovery, with only the actual registered
  # definitions copied into a private no-auth fixture. No model is invoked.
  fixture=folder/'fixture-gemini'
  (fixture/'.gemini/settings.json').write_text(json.dumps({'mcpServers':defs}))
  result['gemini_native_list_private']=run([shutil.which('gemini'),'mcp','list'],fixture,timeout=90)
  result['agy_native_list_private']=run([shutil.which('agy'),'mcp','list'],HOME,timeout=30)
  result['phase']='passed';save()
  print('OFFICIAL_AGENT_REGISTRATION_PASS')
 except Exception as e:
  result['error_class']=type(e).__name__;result['private_error']=str(e);save()
  # Never overwrite newer owner settings or credentials with an older copy.
  print('AGENT_REGISTRATION_BLOCKED:'+type(e).__name__);raise SystemExit(1)

if __name__=='__main__':main()
