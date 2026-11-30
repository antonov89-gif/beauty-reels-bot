#!/usr/bin/env python3
"""Create a clearly named private diagnostic session; test async route without inference."""
import base64,http.client,json,os,re,socket,time,urllib.parse
PORT=14096;pwd=os.environ.get('OPENCODE_SERVER_PASSWORD','');directory='/workspaces/codespaces-blank';qs='?directory='+urllib.parse.quote(directory,safe='')
def emit(k,v):print(k+'='+str(v),flush=True)
def req(method,path,payload=None):
 c=http.client.HTTPConnection('127.0.0.1',PORT,timeout=15); h={'Authorization':'Basic '+base64.b64encode(('opencode:'+pwd).encode()).decode()};body=None
 if payload is not None:h['Content-Type']='application/json';body=json.dumps(payload)
 c.request(method,path,body=body,headers=h);r=c.getresponse();s=r.status;b=r.read(4000000);c.close();return s,b
def main():
 if not pwd:raise RuntimeError('auth_missing')
 for _ in range(45):
  try:
   with socket.create_connection(('127.0.0.1',PORT),timeout=1):break
  except OSError:time.sleep(1)
 else:raise RuntimeError('tunnel_timeout')
 status,raw=req('GET','/config'+qs);cfg=json.loads(raw)
 if status!=200 or cfg.get('share')=='auto':raise RuntimeError('share_or_config')
 payload={'title':'Arena private no-inference route diagnostic','permission':[{'permission':'*','pattern':'*','action':'deny'}]}
 status,raw=req('POST','/session'+qs,payload);emit('diagnostic_session_create_status',status)
 if status!=200:return
 data=json.loads(raw);sid=data.get('id','');emit('session_unshared',not bool(data.get('share')))
 if not isinstance(sid,str) or not re.fullmatch(r'[A-Za-z0-9_-]+',sid):raise RuntimeError('invalid_session')
 body={'model':{'providerID':'kilo-anon-nvidia','modelID':'nvidia/nemotron-3.5-super-vl:free'},'noReply':True,'parts':[{'type':'text','text':'Private route check. No model reply requested.'}]}
 status,raw=req('POST','/session/'+sid+'/prompt_async'+qs,body);emit('valid_no_inference_prompt_async_status',status)
 # Give the async handler time to store the synthetic message.
 for _ in range(8):
  time.sleep(1);code,raw=req('GET','/session/'+sid+'/message'+qs)
  if code==200:
   items=json.loads(raw)
   if isinstance(items,list) and items:
    emit('diagnostic_message_stored',True);emit('diagnostic_assistant_message_count',sum(1 for x in items if isinstance(x,dict) and x.get('info',{}).get('role')=='assistant'));return
 emit('diagnostic_message_stored',False)
if __name__=='__main__':
 try:main()
 except Exception as e:emit('route_proof_error',type(e).__name__)
