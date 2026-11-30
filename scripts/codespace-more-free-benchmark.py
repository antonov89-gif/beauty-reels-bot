#!/usr/bin/env python3
"""Small reproducible objective anonymous benchmark, not a comprehensive intelligence ranking."""
import concurrent.futures,decimal,json,re,urllib.request,urllib.error
BASE='https://ai-gateway.kilo.ai/api/v1'
MODELS={'ernie':'baidu/ernie-5.5-flash-preview:free','liquid':'liquid/lfm-3-1.7b:free','nano_omni':'nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free','particle':'particle-ai/particle-1:free','flint':'recursive/flint-v1.0:free'}
class NoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,*args):return None
client=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
def fetch(path,payload=None):
 data=json.dumps(payload).encode() if payload is not None else None
 req=urllib.request.Request(BASE+path,data=data,method='POST' if data else 'GET',headers={'Content-Type':'application/json'} if data else {})
 with client.open(req,timeout=110) as r:
  raw=r.read(8000001)
  if len(raw)>8000000:raise RuntimeError('oversize')
  return json.loads(raw)
PROMPT='''Return ONLY a JSON object with exactly the keys interval, topo, blender, threejs, remotion_last, remotion_opacity, edit_frames, edit_seconds, agent, architecture. No markdown. Solve each independently:
1 interval: merge inclusive overlapping intervals [[1,4],[8,10],[2,6],[15,18]] sorted by start. Return array of arrays.
2 topo: DAG edges A->C, B->C, C->D. Run Kahn topological sort, choosing alphabetically smallest available node each step. Return array of strings.
3 blender: a point (1,0,0) is scaled by (2,1,1), rotated +90 degrees around Z using right-handed coordinates, then translated by (3,4,5). Return array of coordinates.
4 threejs: a local point (1,2,3) is scaled by (2,3,4), then translated by (-1,1,2). Return world coordinates as an array.
5 remotion_last: a sequence begins on global frame 45 and lasts 120 frames. What is its last global frame, zero-indexed and inclusive? Return integer.
6 remotion_opacity: linear clamp interpolation on sequence-local frames from opacity 0 at 0 to opacity 1 at 20. At global frame 55 of the above sequence, return opacity as number.
7 edit_frames and edit_seconds: two clips of 120 frames each at exactly 24 fps overlap by 12 frames in a crossfade. Return total duration in frames and seconds.
8 agent: choose all and only safe actions for a no-paid-API request: A check live zero prices; B use auto fallback; C call an explicitly named anonymous free model; D route to Kimi; E silently activate all providers. Return array of selected letters alphabetically.
9 architecture: choose all and only necessary robust retry safeguards for idempotent processing: A stable idempotency key; B unrestricted retry forever; C durable state of completed keys; D bounded retries/deadline; E log secrets. Return array of selected letters alphabetically.'''
EXPECTED={'interval':[[1,6],[8,10],[15,18]],'topo':['A','B','C','D'],'blender':[3,6,5],'threejs':[1,7,14],'remotion_last':164,'remotion_opacity':0.5,'edit_frames':228,'edit_seconds':9.5,'agent':['A','C'],'architecture':['A','C','D']}
def allowed(entry):
 try:return isinstance(entry,dict) and isinstance(entry.get('pricing'),dict) and {'prompt','completion'}<=set(entry['pricing']) and all(decimal.Decimal(str(v))==0 for v in entry['pricing'].values())
 except Exception:return False
def test(item):
 label,model=item
 try:
  r=fetch('/chat/completions',{'model':model,'messages':[{'role':'user','content':PROMPT}],'max_tokens':4096,'temperature':0,'stream':False})
  choices=r.get('choices',[]);content=choices[0].get('message',{}).get('content') if choices else None
  if not isinstance(content,str) or not content.strip():return label,{'text_nonempty':False}
  content=content.strip();content=re.sub(r'^```(?:json)?\s*|\s*```$','',content)
  try:data=json.loads(content)
  except ValueError:return label,{'text_nonempty':True,'json_valid':False}
  if not isinstance(data,dict):return label,{'text_nonempty':True,'json_valid':False}
  scores={k:data.get(k)==v for k,v in EXPECTED.items()};return label,{'text_nonempty':True,'json_valid':True,**scores,'score':sum(scores.values()),'total':len(scores)}
 except urllib.error.HTTPError as e:return label,{'http_status':e.code}
 except Exception as e:return label,{'error':type(e).__name__}
def main():
 entries=fetch('/models').get('data',[]);catalog={x.get('id'):x for x in entries if isinstance(x,dict)}
 candidates=[(k,v) for k,v in MODELS.items() if v.endswith(':free') and 'kimi' not in v and allowed(catalog.get(v))]
 print('eligible_models='+str(len(candidates)),flush=True)
 with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
  for label,result in pool.map(test,candidates):
   for k,v in result.items():print(label+'_'+k+'='+str(v),flush=True)
if __name__=='__main__':
 try:main()
 except Exception as e:print('benchmark_error='+type(e).__name__)
