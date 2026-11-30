#!/usr/bin/env python3
"""Bounded ACP handshake and empty session: no prompt, login, or secret output."""
import json,os,re,select,shutil,signal,subprocess,tempfile,time

def emit(k,v):print(k+'='+str(v),flush=True)
exe=shutil.which('agy')
if not exe:emit('agy_present',False);raise SystemExit(0)
with tempfile.TemporaryDirectory(prefix='agy-acp-probe-') as d:
 env=os.environ.copy();env['CI']='true';env['TERM']='dumb'
 for key in ('GEMINI_API_KEY','GOOGLE_API_KEY','GOOGLE_APPLICATION_CREDENTIALS','ANTHROPIC_API_KEY','OPENAI_API_KEY'):env.pop(key,None)
 p=subprocess.Popen([exe,'acp'],cwd=d,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,start_new_session=True)
 buf=b''
 def rpc(id,method,params,seconds=25):
  global buf
  p.stdin.write((json.dumps({'jsonrpc':'2.0','id':id,'method':method,'params':params})+'\n').encode());p.stdin.flush();end=time.monotonic()+seconds
  while time.monotonic()<end:
   if b'\n' in buf:
    line,buf=buf.split(b'\n',1)
    try:r=json.loads(line)
    except Exception:continue
    if isinstance(r,dict) and r.get('id')==id:return r
    continue
   ready,_,_=select.select([p.stdout],[],[],max(0,end-time.monotonic()))
   if not ready:break
   chunk=os.read(p.stdout.fileno(),65536)
   if not chunk:break
   buf+=chunk
   if len(buf)>1000000:raise ValueError('oversize')
  return None
 try:
  r=rpc(1,'initialize',{'protocolVersion':1,'clientCapabilities':{}})
  emit('acp_initialize_response',r is not None);emit('acp_initialize_success',bool(r and isinstance(r.get('result'),dict)))
  if r and isinstance(r.get('result'),dict):
   methods=r['result'].get('authMethods',[]);emit('acp_auth_methods_count',len(methods) if isinstance(methods,list) else 0)
   r=rpc(2,'session/new',{'cwd':d,'mcpServers':[]},35)
   emit('empty_session_response',r is not None);emit('empty_session_success',bool(r and isinstance(r.get('result'),dict)))
   if r and isinstance(r.get('error'),dict):
    err=r['error'];msg=str(err.get('message','')).lower();code=err.get('code')
    emit('session_auth_required',code==-32000 or 'auth' in msg or 'login' in msg or 'sign in' in msg);emit('session_error_code',code if isinstance(code,int) else 'unknown')
   if r and isinstance(r.get('result'),dict):
    result=r['result'];models=result.get('models',{});available=models.get('availableModels',[]) if isinstance(models,dict) else []
    emit('available_models_count',len(available) if isinstance(available,list) else 0)
    if isinstance(available,list):
     safe=[]
     for x in available:
      value=x.get('modelId','') if isinstance(x,dict) else ''
      if isinstance(value,str) and re.fullmatch(r'gemini-[a-z0-9.-]{1,60}',value):safe.append(value)
     emit('gemini_models_count',len(safe))
     for i,value in enumerate(safe[:20]):emit('gemini_model_'+str(i),value)
    emit('model_prompt_sent',False)
 except Exception as e:emit('acp_probe_error',type(e).__name__)
 finally:
  try:os.killpg(p.pid,signal.SIGTERM);p.wait(timeout=3)
  except Exception:
   try:os.killpg(p.pid,signal.SIGKILL);p.wait(timeout=3)
   except Exception:pass
