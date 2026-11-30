#!/usr/bin/env python3
"""Opt-in, single-request Google Gemini probe. Reads key from stdin, never prints it."""
import argparse,datetime,json,os,sqlite3,sys,time,urllib.error,urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo

ALLOWED={'gemini-4-hydrogen','gemini-3.8-flash'}
LIMIT_RPM=5
LIMIT_RPD=20
ENDPOINT='https://generativelanguage.googleapis.com/v1beta/models/'
class NoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,req,fp,code,msg,headers,newurl):return None

def reserve(db,model,now):
 if model not in ALLOWED:raise ValueError('model not allowed')
 pacific=datetime.datetime.fromtimestamp(now,ZoneInfo('America/Los_Angeles')).date().isoformat()
 db.execute('BEGIN IMMEDIATE')
 try:
  db.execute('CREATE TABLE IF NOT EXISTS calls (model TEXT NOT NULL, epoch REAL NOT NULL, pacific_day TEXT NOT NULL)')
  daily=db.execute('SELECT COUNT(*) FROM calls WHERE model=? AND pacific_day=?',(model,pacific)).fetchone()[0]
  # Clock rollback or future timestamps: fail closed, rather than undercounting.
  if db.execute('SELECT 1 FROM calls WHERE epoch>? LIMIT 1',(now+1,)).fetchone():raise ValueError('clock rollback detected')
  minute=db.execute('SELECT COUNT(*) FROM calls WHERE model=? AND epoch>?',(model,now-60)).fetchone()[0]
  if daily>=LIMIT_RPD or minute>=LIMIT_RPM:raise ValueError('local reservation limit reached')
  db.execute('INSERT INTO calls VALUES (?,?,?)',(model,now,pacific));db.commit()
 except BaseException:
  db.rollback();raise

def run(model,key,db,opener=None):
 if model not in ALLOWED:raise ValueError('model not allowed')
 if not key or len(key)>8192 or any(c in key for c in '\r\n'):raise ValueError('invalid secret input')
 reserve(db,model,time.time()) # count every attempt, including errors and timeouts
 body={'contents':[{'role':'user','parts':[{'text':'Reply with the single word OK.'}]}],'generationConfig':{'maxOutputTokens':256}}
 req=urllib.request.Request(ENDPOINT+model+':generateContent',data=json.dumps(body).encode(),headers={'x-goog-api-key':key,'Content-Type':'application/json'},method='POST')
 opener=opener or urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
 try:
  with opener.open(req,timeout=45) as res:
   if res.status!=200:raise ValueError('unexpected HTTP status')
   data=json.loads(res.read(262145));texts=[part.get('text','') for cand in data.get('candidates',[]) for part in cand.get('content',{}).get('parts',[]) if not part.get('thought')]
   answer=' '.join(texts).strip()
   return {'status':'PASS' if answer.upper().strip('.! ')=='OK' else 'INCONCLUSIVE','http':200,'model':model,'expected_response':answer.upper().strip('.! ')=='OK','scope':'direct text probe only; no tool calling or router test'}
 except urllib.error.HTTPError as e:
  return {'status':'BLOCKED','http':e.code,'model':model,'scope':'direct request failed; no retries'}
 except (urllib.error.URLError,TimeoutError,OSError,json.JSONDecodeError):
  return {'status':'BLOCKED','model':model,'scope':'network or malformed response; no retries'}

def main():
 p=argparse.ArgumentParser();p.add_argument('--model',required=True,choices=sorted(ALLOWED));p.add_argument('--codespaces-secret',action='store_true');a=p.parse_args()
 if os.environ.get('FREE_PROJECT_CONFIRMED')!='yes':raise ValueError('free-tier/no-billing confirmation required')
 if a.codespaces_secret:
  if os.environ.get('CODESPACES')!='true':raise ValueError('Codespaces environment required')
  key=os.environ.pop('GEMINI_API_KEY','').strip()
 else:key=sys.stdin.read(8194).strip()
 if not key or len(key)>8192 or any(c in key for c in '\r\n'):raise ValueError('invalid secret input')
 home=Path.home();d=home/'.local'/'share'/'freellmapi-gemini-probe'
 for parent in (home/'.local',home/'.local'/'share',d):
  if parent.is_symlink():raise ValueError('unsafe state directory')
 d.mkdir(parents=True,exist_ok=True,mode=0o700)
 if d.stat().st_uid!=os.getuid():raise ValueError('state directory ownership mismatch')
 os.chmod(d,0o700);file=d/'quota.sqlite3'
 if file.is_symlink():raise ValueError('unsafe state file')
 fd=os.open(file,os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600);os.close(fd);os.chmod(file,0o600)
 with sqlite3.connect(file,timeout=10) as db:result=run(a.model,key,db)
 print(json.dumps(result));return 0 if result['status']=='PASS' else 2
if __name__=='__main__':
 try:sys.exit(main())
 except (ValueError,OSError,sqlite3.Error):
  print(json.dumps({'status':'BLOCKED','scope':'invalid configuration or local quota'}),file=sys.stderr);sys.exit(2)
