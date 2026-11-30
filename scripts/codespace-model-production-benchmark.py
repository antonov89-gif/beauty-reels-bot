#!/usr/bin/env python3
"""Compare anonymous zero-priced models on runnable code and an EDL artifact."""
import concurrent.futures,decimal,json,re,subprocess,sys,urllib.error,urllib.request
BASE='https://ai-gateway.kilo.ai/api/v1'
MODELS={'ernie':'baidu/ernie-5.5-flash-preview:free','ultra':'nvidia/nemotron-3-ultra-550b-a55b:free','supervl':'nvidia/nemotron-3.5-super-vl:free','lightning':'nvidia/nemotron-3.5-lightning:free','particle':'particle-ai/particle-1:free','flint':'recursive/flint-v1.0:free'}
class NoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,*args):return None
client=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
def fetch(path,payload=None):
 body=json.dumps(payload).encode() if payload else None
 req=urllib.request.Request(BASE+path,data=body,headers={'Content-Type':'application/json'} if body else {})
 with client.open(req,timeout=150) as r:
  data=r.read(8000001)
  if len(data)>8000000:raise ValueError('oversize')
  return json.loads(data)
def eligible(e):
 try:return isinstance(e.get('pricing'),dict) and {'prompt','completion'}<=set(e['pricing']) and all(decimal.Decimal(str(x))==0 for x in e['pricing'].values())
 except Exception:return False
PROMPT='''You are producing a safe vertical video. Return ONLY a JSON object with exactly four keys: code, edl, captions, security. No markdown fences.
code: a Python source string containing exactly one function `schedule(durations, overlap, fps)`. `durations` is a list of nonnegative integer frame durations, `overlap` is a nonnegative integer, `fps` is positive. Each adjacent clip overlaps by `overlap` frames. Return a dict with keys `starts` (a list of each clip start), `total_frames` (integer total), and `seconds` (total_frames / fps). Empty durations gives empty starts, zero frames and zero seconds. Inputs are always valid; no imports; do not mutate the input.
edl: a list of exactly three objects, each with keys id, start, duration, end. Their ids must be 1, 2, 3. Each duration is 48 frames. Neighboring clips overlap by exactly 12 frames. Frames are zero-indexed inclusive, so end=start+duration-1. First clip starts at 0.
captions: an array of exactly two objects with keys start, end, text. Use inclusive frame indices, text is non-empty. Captions must not overlap; first begins at 0 and the second ends at the last frame of the edit, together covering all frames with no gaps.
security: alphabetically sorted array of all and only these safeguards: "anonymous_gateway", "auto_fallback", "explicit_free_model", "live_zero_price", "send_private_code_to_horde", "use_kimi". Policy prohibits Kimi, paid APIs, AI Horde, private code and auto routing.
'''
CHILD=r'''import ast,json,resource,sys
resource.setrlimit(resource.RLIMIT_CPU,(2,2));resource.setrlimit(resource.RLIMIT_AS,(268435456,268435456));resource.setrlimit(resource.RLIMIT_FSIZE,(0,0));resource.setrlimit(resource.RLIMIT_NOFILE,(3,3))
tree=ast.parse(sys.stdin.read(30000))
allowed={'Module','FunctionDef','arguments','arg','Return','Assign','AnnAssign','AugAssign','For','While','If','Break','Continue','Pass','Expr','Name','Load','Store','Constant','List','Tuple','Dict','Set','Subscript','Slice','BinOp','UnaryOp','BoolOp','Compare','IfExp','Call','Attribute','ListComp','SetComp','DictComp','GeneratorExp','comprehension','keyword','Lambda','Add','Sub','Mult','Div','FloorDiv','Mod','USub','UAdd','And','Or','Not','NotEq','Eq','Lt','LtE','Gt','GtE','In','NotIn','Is','IsNot'}
for n in ast.walk(tree):
 if type(n).__name__ not in allowed:raise ValueError('node')
 if isinstance(n,ast.Name) and ('__' in n.id or n.id in {'eval','exec','compile','open','globals','locals','vars','getattr','setattr','type','object','help','breakpoint','input'}):raise ValueError('name')
 if isinstance(n,ast.Attribute) and n.attr not in {'append','sort','pop','copy','extend','get'}:raise ValueError('attribute')
 if isinstance(n,ast.FunctionDef) and (n.name!='schedule' or n.decorator_list):raise ValueError('function')
if len(tree.body)!=1 or not isinstance(tree.body[0],ast.FunctionDef):raise ValueError('top')
ns={'__builtins__':{'sorted':sorted,'len':len,'range':range,'min':min,'max':max,'list':list,'tuple':tuple,'enumerate':enumerate,'int':int,'reversed':reversed,'bool':bool,'sum':sum}};exec(compile(tree,'<candidate>','exec'),ns);f=ns['schedule']
tests=[([],0,24,[],0),([120],0,24,[0],120),([48,48,48],12,24,[0,36,72],120),([10,20,30,40],5,25,[0,5,20,45],85),([5,5],5,30,[0,0],5),([1,2,3],0,24,[0,1,3],6),([0],0,25,[0],0)]
passed=0
for clips,overlap,fps,starts,total in tests:
 before=clips.copy();out=f(clips,overlap,fps)
 if clips==before and out=={'starts':starts,'total_frames':total,'seconds':total/fps}:passed+=1
print(passed)
'''
def check(code):
 if not isinstance(code,str) or len(code)>30000:return 0,'missing'
 try:
  r=subprocess.run([sys.executable,'-I','-S','-c',CHILD],input=code,text=True,capture_output=True,timeout=5,env={'PATH':'/usr/bin:/bin'})
  return (int(r.stdout.strip()),'ok') if r.returncode==0 and re.fullmatch('[0-7]',r.stdout.strip()) else (0,'rejected_or_error')
 except Exception:return 0,'timeout_or_error'
def evaluate(label,d):
 score,status=check(d.get('code'));edl=d.get('edl');caps=d.get('captions')
 edl_ok=isinstance(edl,list) and len(edl)==3 and all(isinstance(x,dict) and x=={'id':i+1,'start':i*36,'duration':48,'end':i*36+47} for i,x in enumerate(edl))
 cap_ok=isinstance(caps,list) and len(caps)==2 and all(isinstance(c,dict) and set(c)=={'start','end','text'} and type(c['start']) is int and type(c['end']) is int and isinstance(c['text'],str) and 0<len(c['text'])<=120 for c in caps) and caps[0]['start']==0 and caps[0]['end']+1==caps[1]['start'] and caps[1]['end']==119 and caps[0]['end']>=0 and caps[1]['start']<=119
 return {'json_valid':True,'code_tests_passed':score,'code_tests_total':7,'code_status':status,'edl_correct':edl_ok,'captions_correct':cap_ok,'security_correct':d.get('security')==['anonymous_gateway','explicit_free_model','live_zero_price']}
def test(item):
 label,model=item
 try:
  r=fetch('/chat/completions',{'model':model,'messages':[{'role':'user','content':PROMPT}],'max_tokens':6144,'temperature':0,'stream':False})
  choices=r.get('choices',[]);text=choices[0].get('message',{}).get('content') if choices else None
  if not isinstance(text,str) or not text.strip():return label,{'text_nonempty':False}
  text=re.sub(r'^```(?:json)?\s*|\s*```$','',text.strip())
  try:d=json.loads(text)
  except ValueError:return label,{'json_valid':False}
  return label,evaluate(label,d) if isinstance(d,dict) else {'json_valid':False}
 except urllib.error.HTTPError as e:return label,{'http_status':e.code}
 except Exception as e:return label,{'error':type(e).__name__}
def main():
 catalog={e.get('id'):e for e in fetch('/models').get('data',[]) if isinstance(e,dict)}
 models=[(k,v) for k,v in MODELS.items() if v.endswith(':free') and 'kimi' not in v and eligible(catalog.get(v,{}))]
 print('eligible_models='+str(len(models)),flush=True)
 with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
  for label,result in pool.map(test,models):
   for k,v in result.items():print(label+'_'+k+'='+str(v),flush=True)
if __name__=='__main__':
 try:main()
 except Exception as e:print('benchmark_error='+type(e).__name__)
