"""Prepare exact native part.update payloads. No production apply entrypoint."""
import copy,hashlib,json
def sha(v):return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()
def wire(row):
 data=json.loads(row['data']) if isinstance(row['data'],str) else copy.deepcopy(row['data'])
 return {**data,'id':row['id'],'sessionID':row['session_id'],'messageID':row['message_id']}
def entry(before,proof,end):
 if before.get('type')!='tool' or before['state']['status'] not in ('pending','running'):raise ValueError('Not an unfinished tool')
 after=copy.deepcopy(before);old=copy.deepcopy(before['state']);metadata=copy.deepcopy(old.get('metadata',{}))
 metadata.update(interrupted=True,orphan_recovery={'schema':1,'original_state':old,'evidence':proof,'replay_allowed':False,'task_requires_review':True})
 after['state']={'status':'error','input':copy.deepcopy(old['input']),
  'error':'Execution interrupted before the current server instance. Outcome is unconfirmed; preserve artifacts and review before any replay.',
  'metadata':metadata,'time':{'start':old.get('time',{}).get('start',end),'end':end}}
 return {'id':before['id'],'session_id':before['sessionID'],'message_id':before['messageID'],
         'call_id':before['callID'],'before_sha256':sha(before),'after_sha256':sha(after),'before':before,'after':after}
def validate(plan):
 if len(plan)!=7 or len({x['id'] for x in plan})!=7:raise ValueError('Exact seven-call scope required')
 for x in plan:
  if sha(x['before'])!=x['before_sha256'] or sha(x['after'])!=x['after_sha256']:raise ValueError('Plan changed')
  if x['after']['state']['status']!='error' or x['after']['state']['metadata']['orphan_recovery']['original_state']!=x['before']['state']:raise ValueError('History or terminal state mismatch')
  if {k:v for k,v in x['before'].items() if k!='state'}!={k:v for k,v in x['after'].items() if k!='state'}:raise ValueError('Part identity changed')
def reconcile(client,plan):
 """Used only by the isolated harness. Caller must provide exclusive admission.

 A later production controller must add owner authorization, fresh verified
 backup, all-context/process idleness proof, and the existing admission fence.
 """
 validate(plan)
 # Validate all seven before writing any. Already-applied entries are read only.
 for x in plan:
  if sha(client.get_part(x)) not in (x['before_sha256'],x['after_sha256']):raise ValueError('Stale part; no writes authorized')
 completed=[]
 for x in plan:
  current=client.get_part(x)
  if sha(current)==x['after_sha256']:completed.append(x['id']);continue
  if sha(current)!=x['before_sha256']:raise ValueError('Part changed; preserve partial ledger and stop')
  client.patch_part(x,x['after'])
  if sha(client.get_part(x))!=x['after_sha256']:raise ValueError('Native persistence differs; stop')
  completed.append(x['id'])
 return completed
