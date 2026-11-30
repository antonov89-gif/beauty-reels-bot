#!/usr/bin/env python3
"""Two bounded personal-CLI requests with explicit credit-off and no API-key env."""
import json,os,re,shutil,signal,subprocess,sys,tempfile,time
from pathlib import Path
def emit(k,v):print(k+'='+str(v),flush=True)
exe=shutil.which('agy');home=Path.home()
if not exe:emit('agy_present',False);raise SystemExit(0)
# Fail closed if non-personal Google Cloud/API selection or credit use is explicit.
for p in (home/'.gemini/antigravity-cli/settings.json',home/'.gemini/config/config.json'):
 if p.is_symlink():emit('preflight_refused_symlink',True);raise SystemExit(0)
 if p.exists():
  try:cfg=json.loads(p.read_bytes())
  except (OSError,ValueError):emit('preflight_refused_invalid_config',True);raise SystemExit(0)
  def risky(x):
   if isinstance(x,dict):
    for k,v in x.items():
     if k=='gcp' and v not in (None,{},''):return True
     if k in ('useG1Credits','useAiCredits') and v is not False:return True
     if k=='modelProvider' and isinstance(v,str) and v not in ('','antigravity'):return True
     if k in ('selectedAuthType','authType') and isinstance(v,str) and any(y in v.lower() for y in ('api-key','gemini-api','vertex','enterprise','google-cloud','cloud-project')):return True
     if risky(v):return True
   elif isinstance(x,list):return any(risky(y) for y in x)
   return False
  if risky(cfg):emit('preflight_refused_config',True);raise SystemExit(0)
settings={'useG1Credits':False,'disableSlashCommands':False,'modelProvider':'','toolPermission':'strict','agentMode':'plan'}
env={k:os.environ[k] for k in ('HOME','PATH','LANG','TERM','USER','XDG_RUNTIME_DIR','DBUS_SESSION_BUS_ADDRESS','XDG_CONFIG_HOME','XDG_DATA_HOME','XDG_CACHE_HOME') if k in os.environ};env['CI']='true';env['TERM']='dumb'
emit('no_credit_override_set',True);emit('api_credentials_in_child_env',False);emit('synthetic_prompt_only',True)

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
with tempfile.TemporaryDirectory(prefix='agy-production-test-') as d:
 for label,model in [('hydrogen_xhigh','gemini-4-hydrogen-xhigh'),('hydrogen_high','gemini-4-hydrogen-high')]:
  schema={'type':'object','properties':{'code':{'type':'string'},'edl':{'type':'array','items':{'type':'object','properties':{'id':{'type':'integer'},'start':{'type':'integer'},'duration':{'type':'integer'},'end':{'type':'integer'}},'required':['id','start','duration','end']}},'captions':{'type':'array','items':{'type':'object','properties':{'start':{'type':'integer'},'end':{'type':'integer'},'text':{'type':'string'}},'required':['start','end','text']}},'security':{'type':'array','items':{'type':'string'}}},'required':['code','edl','captions','security']}
  cmd=[exe,'--settings',json.dumps(settings),'--model',model,'-p',PROMPT,'--json-schema',json.dumps(schema),'--output-format','json','--print-timeout','110s']
  start=time.monotonic();p=subprocess.Popen(cmd,cwd=d,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=True)
  try:out,err=p.communicate(timeout=120);emit(label+'_exit',p.returncode)
  except subprocess.TimeoutExpired:
   os.killpg(p.pid,signal.SIGTERM)
   try:out,err=p.communicate(timeout=3)
   except subprocess.TimeoutExpired:os.killpg(p.pid,signal.SIGKILL);out,err=p.communicate()
   emit(label+'_timeout',True)
  emit(label+'_elapsed_seconds',round(time.monotonic()-start,1))
  text=(out+err).decode(errors='replace').lower()
  for k,markers in {'auth_required':('authentication required','not authenticated','sign in','login required'),'quota_exhausted':('usage limit reached','quota exhausted','quota exceeded','resource_exhausted','rate limit'),'api_key_mode':('api key authentication','using api key','gemini_api_key'),'config_error':('invalid settings','invalid configuration','unknown option')}.items():emit(label+'_'+k,any(x in text for x in markers))
  try:
   obj=json.loads(out);answer=obj.get('response') if isinstance(obj,dict) else None;structured=obj.get('structured_output') if isinstance(obj,dict) else None;emit(label+'_status_success',isinstance(obj,dict) and obj.get('status')=='SUCCESS')
   if isinstance(structured,dict):
    for k,v in evaluate(label,structured).items():emit(label+'_'+k,v)
   elif isinstance(answer,str):
    answer=re.sub(r'^```(?:json)?\s*|\s*```$','',answer.strip())
    try:
     artifact=json.loads(answer)
     if isinstance(artifact,dict):
      for k,v in evaluate(label,artifact).items():emit(label+'_'+k,v)
     else:emit(label+'_json_valid',False)
    except ValueError:emit(label+'_json_valid',False)
   else:emit(label+'_text_nonempty',False)
  except ValueError:emit(label+'_envelope_valid',False)
