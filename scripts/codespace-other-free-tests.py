#!/usr/bin/env python3
"""Anonymous explicit free model smoke tests; no secrets, redirects or retries."""
import decimal,json,re,urllib.request,urllib.error
BASE='https://ai-gateway.kilo.ai/api/v1'
class NoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,req,fp,code,msg,headers,newurl):return None
client=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
def fetch(path,payload=None):
 data=json.dumps(payload).encode() if payload is not None else None
 req=urllib.request.Request(BASE+path,data=data,headers={'Content-Type':'application/json'} if data else {},method='POST' if data else 'GET')
 with client.open(req,timeout=55) as r:
  raw=r.read(8000001)
  if len(raw)>8000000:raise RuntimeError('oversize')
  return json.loads(raw)
def emit(k,v):print(k+'='+str(v),flush=True)
def main():
 cat=fetch('/models').get('data',[])
 specs={'nvidia_ultra':r'nvidia/nemotron-3-ultra-550b-a55b:free','nvidia_lightning':r'nvidia/nemotron-3\.5-lightning:free','deepseek':r'deepseek/deepseek-[a-z0-9._-]+:free','qwen':r'qwen/qwen[a-z0-9._-]+:free','glm':r'z-ai/glm-[a-z0-9._-]+:free'}
 for family,pattern in specs.items():
  ids=[]
  for x in cat:
   mid=x.get('id','');price=x.get('pricing')
   if not isinstance(mid,str) or not re.fullmatch(pattern,mid) or 'kimi' in mid:continue
   if not isinstance(price,dict) or not {'prompt','completion'}.issubset(price):continue
   try:
    if not all(decimal.Decimal(str(v))==0 for v in price.values()):continue
   except (ValueError,TypeError,decimal.InvalidOperation):continue
   ids.append(mid)
  emit(family+'_zero_price_candidates',len(ids))
  if not ids:continue
  mid=sorted(ids)[0];emit(family+'_model',mid)
  try:
   r=fetch('/chat/completions',{'model':mid,'messages':[{'role':'user','content':'Reply with the single word READY.'}],'max_tokens':120,'temperature':0,'stream':False})
   choices=r.get('choices',[]);m=choices[0].get('message',{}) if choices else {};emit(family+'_real_text_nonempty',bool(m.get('content')))
   if family.startswith('nvidia_'):
    tool={'type':'function','function':{'name':'add_numbers','description':'Add two numbers','parameters':{'type':'object','properties':{'a':{'type':'integer'},'b':{'type':'integer'}},'required':['a','b'],'additionalProperties':False}}}
    msgs=[{'role':'user','content':'Call add_numbers with a=2 and b=3, then report the result.'}]
    r=fetch('/chat/completions',{'model':mid,'messages':msgs,'max_tokens':200,'temperature':0,'stream':False,'tools':[tool],'tool_choice':{'type':'function','function':{'name':'add_numbers'}}})
    choices=r.get('choices',[]);m=choices[0].get('message',{}) if choices else {};calls=m.get('tool_calls') or [];ok=False
    if len(calls)==1 and calls[0].get('function',{}).get('name')=='add_numbers':
     try:ok=json.loads(calls[0]['function']['arguments'])=={'a':2,'b':3} and isinstance(calls[0].get('id'),str)
     except (ValueError,KeyError,TypeError):pass
    emit(family+'_real_tool_args_correct',ok)
    if ok:
     msgs.extend([m,{'role':'tool','tool_call_id':calls[0]['id'],'content':'5'}])
     r=fetch('/chat/completions',{'model':mid,'messages':msgs,'max_tokens':200,'temperature':0,'stream':False});choices=r.get('choices',[]);emit(family+'_real_tool_roundtrip_nonempty',bool(choices and choices[0].get('message',{}).get('content')))
  except urllib.error.HTTPError as e:emit(family+'_http_status',e.code)
  except Exception as e:emit(family+'_error',type(e).__name__)
if __name__=='__main__':
 try:main()
 except urllib.error.HTTPError as e:emit('catalog_http_status',e.code)
 except Exception as e:emit('catalog_error',type(e).__name__)
