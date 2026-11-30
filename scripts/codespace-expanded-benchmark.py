#!/usr/bin/env python3
"""Anonymous, synthetic content-factory benchmark; no private inputs or paid endpoints."""
import ast,concurrent.futures,decimal,json,re,subprocess,sys,urllib.request,urllib.error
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
  if len(data)>8000000:raise ValueError('size')
  return json.loads(data)
def allowed(e):
 try:return isinstance(e.get('pricing'),dict) and {'prompt','completion'}<=set(e['pricing']) and all(decimal.Decimal(str(x))==0 for x in e['pricing'].values())
 except Exception:return False
PROMPT='''You are planning a safe offline content-production pipeline. Return ONLY a JSON object with EXACTLY these keys: code, timeline, plan, risk. No markdown. Use up to 6000 output tokens.
code: a string containing ONLY a Python 3 function def merge_intervals(intervals):. Given inclusive integer [start,end] pairs in arbitrary order, return a sorted list of lists, merging overlapping endpoints, but not adjacent non-overlapping intervals. Empty input returns []. Do not mutate input; support negatives and duplicates. No imports.
timeline: an object with numeric keys total_frames, final_inclusive, voice_end_seconds. Three sequential clips each 100 frames; each neighboring pair overlaps 20 frames. Frame indices start at 0. A voice begins at frame 36, lasts 84 frames. Frame rate is exactly 24.
plan: an array of exactly five short action strings for a vertical short with 3D, narration, captions, effects and export, in a plausible production order.
risk: an array selecting all and only necessary controls from these exact strings: explicit_free_model, live_zero_price_check, anonymous_gateway, auto_fallback, use_kimi, publish_credentials. A project bans Kimi and paid APIs and permits the anonymous free gateway. Select alphabetically.
'''
# Run only a strictly bounded subset of Python syntax in a child process with no imports,
# file/network access, or inherited secrets. The executor is a correctness checker, not a general sandbox.
CHILD=r'''import ast,json,resource,sys
resource.setrlimit(resource.RLIMIT_CPU,(2,2));resource.setrlimit(resource.RLIMIT_AS,(268435456,268435456));resource.setrlimit(resource.RLIMIT_FSIZE,(0,0));resource.setrlimit(resource.RLIMIT_NOFILE,(3,3))
s=sys.stdin.read(30000);tree=ast.parse(s)
allowed={'Module','FunctionDef','arguments','arg','Return','Assign','AnnAssign','AugAssign','For','While','If','Break','Continue','Pass','Expr','Name','Load','Store','Constant','List','Tuple','Dict','Set','Subscript','Slice','BinOp','UnaryOp','BoolOp','Compare','IfExp','Call','Attribute','ListComp','SetComp','DictComp','GeneratorExp','comprehension','keyword','Lambda','Add','Sub','Mult','FloorDiv','Mod','USub','UAdd','And','Or','Not','NotEq','Eq','Lt','LtE','Gt','GtE','In','NotIn','Is','IsNot'}
methods={'append','sort','pop','copy','extend','get'}
for n in ast.walk(tree):
 if type(n).__name__ not in allowed:raise ValueError('node')
 if isinstance(n,ast.Name) and ('__' in n.id or n.id in {'eval','exec','compile','open','globals','locals','vars','getattr','setattr','type','object','help','breakpoint','input'}):raise ValueError('name')
 if isinstance(n,ast.Attribute) and n.attr not in methods:raise ValueError('attribute')
 if isinstance(n,ast.FunctionDef) and (n.name!='merge_intervals' or n.decorator_list):raise ValueError('function')
if len(tree.body)!=1 or not isinstance(tree.body[0],ast.FunctionDef):raise ValueError('top')
b={'sorted':sorted,'len':len,'range':range,'min':min,'max':max,'list':list,'tuple':tuple,'enumerate':enumerate,'int':int,'reversed':reversed,'bool':bool,'sum':sum}
ns={'__builtins__':b};exec(compile(tree,'<candidate>','exec'),ns);f=ns['merge_intervals']
tests=[([],[]),([[1,4],[2,6],[8,10]],[[1,6],[8,10]]),([[5,7],[1,2],[2,5]],[[1,7]]),([[-5,-2],[-2,0],[2,3]], [[-5,0],[2,3]]),([[1,2],[3,4]],[[1,2],[3,4]]),([[3,9],[4,5],[3,9]],[[3,9]]),([[2,2],[2,2],[1,1]],[[1,1],[2,2]])]
passed=0
for x,y in tests:
 before=json.dumps(x);result=f(x)
 if result==y and json.dumps(x)==before:passed+=1
print(passed)
'''
def checkcode(code):
 if not isinstance(code,str) or len(code)>30000:return (0,'missing')
 try:
  p=subprocess.run([sys.executable,'-I','-S','-c',CHILD],input=code,text=True,capture_output=True,timeout=5,env={'PATH':'/usr/bin:/bin'})
  return (int(p.stdout.strip()),'ok') if p.returncode==0 and re.fullmatch(r'[0-7]',p.stdout.strip()) else (0,'rejected_or_error')
 except Exception:return (0,'timeout_or_error')
def test(item):
 label,model=item
 try:
  r=fetch('/chat/completions',{'model':model,'messages':[{'role':'user','content':PROMPT}],'max_tokens':6144,'temperature':0,'stream':False})
  ch=r.get('choices',[]);text=ch[0].get('message',{}).get('content') if ch else None
  if not isinstance(text,str) or not text.strip():return label,{'text_nonempty':False}
  text=re.sub(r'^```(?:json)?\s*|\s*```$','',text.strip())
  try:d=json.loads(text)
  except ValueError:return label,{'json_valid':False}
  if not isinstance(d,dict):return label,{'json_valid':False}
  code,code_status=checkcode(d.get('code'));timeline=d.get('timeline');risk=d.get('risk');plan=d.get('plan')
  score={'json_valid':True,'code_tests_passed':code,'code_status':code_status,'code_tests_total':7,'timeline_correct':timeline=={'total_frames':260,'final_inclusive':259,'voice_end_seconds':5},'risk_correct':risk==['anonymous_gateway','explicit_free_model','live_zero_price_check'],'plan_shape':isinstance(plan,list) and len(plan)==5 and all(isinstance(x,str) and 5<=len(x)<=350 for x in plan)}
  return label,score
 except urllib.error.HTTPError as e:return label,{'http_status':e.code}
 except Exception as e:return label,{'error':type(e).__name__}
def main():
 entries=fetch('/models').get('data',[]);cat={e.get('id'):e for e in entries if isinstance(e,dict)}
 candidates=[x for x in MODELS.items() if x[1].endswith(':free') and 'kimi' not in x[1] and allowed(cat.get(x[1],{}))]
 print('eligible_models='+str(len(candidates)),flush=True)
 with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
  for label,result in pool.map(test,candidates):
   for k,v in result.items():print(label+'_'+k+'='+str(v),flush=True)
if __name__=='__main__':
 try:main()
 except Exception as e:print('benchmark_error='+type(e).__name__)
