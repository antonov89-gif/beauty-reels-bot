#!/usr/bin/env python3
"""Narrow persistent DB deny for AI Horde and Kimi; NOT a complete free-only boundary."""
import os,re,sqlite3,sys,tempfile
from pathlib import Path
DENY_MODEL="(lower(coalesce(platform,'')) IN ('aihorde','ai-horde','moonshot','moonshotai') OR lower(coalesce(model_id,'')) LIKE '%kimi%' OR lower(coalesce(model_id,'')) LIKE '%moonshot%' OR lower(coalesce(model_id,'')) LIKE '%aihorde%' OR lower(coalesce(model_id,'')) LIKE '%ai-horde%')"
DENY_KEY="(lower(coalesce(platform,'')) IN ('aihorde','ai-horde','moonshot','moonshotai') OR lower(coalesce(base_url,'')) LIKE '%aihorde%' OR lower(coalesce(base_url,'')) LIKE '%ai-horde%' OR lower(coalesce(base_url,'')) LIKE '%moonshot%')"
TRIGGERS=('arena_risk_models_insert','arena_risk_models_update','arena_risk_keys_insert','arena_risk_keys_update','arena_risk_fallback_insert','arena_risk_fallback_update','arena_risk_profiles_insert','arena_risk_profiles_update')
def apply(dbpath,workspace):
 dbpath=Path(dbpath);workspace=Path(workspace)
 if dbpath.is_symlink() or not dbpath.is_file() or workspace.is_symlink() or not workspace.is_dir():raise RuntimeError('unsafe_path')
 c=sqlite3.connect(dbpath,timeout=12)
 try:
  c.execute('BEGIN IMMEDIATE')
  for table,needed in {'models':{'id','enabled','platform','model_id'},'api_keys':{'enabled','platform','base_url'},'fallback_config':{'enabled','model_db_id'},'profile_models':{'enabled','model_db_id'}}.items():
   cols={row[1] for row in c.execute('PRAGMA table_info('+table+')')}
   if not needed<=cols:raise RuntimeError('unexpected_schema')
  if c.execute("SELECT count(*) FROM sqlite_master WHERE type='trigger' AND name LIKE 'arena_risk_%'").fetchone()[0]:raise RuntimeError('existing_guard')
  before={}
  before['models']=c.execute('SELECT count(*) FROM models WHERE enabled=1 AND '+DENY_MODEL).fetchone()[0]
  before['keys']=c.execute('SELECT count(*) FROM api_keys WHERE enabled=1 AND '+DENY_KEY).fetchone()[0]
  root=Path(tempfile.mkdtemp(prefix='.freeapi-risk-before-',dir=workspace));dest=root/'database.sqlite3'
  reader=sqlite3.connect('file:'+str(dbpath)+'?mode=ro',uri=True,timeout=5);target=sqlite3.connect(dest,timeout=5)
  try:
   reader.backup(target,pages=128,sleep=0.05)
   if target.execute('PRAGMA quick_check').fetchone()[0]!='ok':raise RuntimeError('backup_failed')
   if target.execute('SELECT count(*) FROM models WHERE enabled=1 AND '+DENY_MODEL).fetchone()[0]!=before['models'] or target.execute('SELECT count(*) FROM api_keys WHERE enabled=1 AND '+DENY_KEY).fetchone()[0]!=before['keys']:raise RuntimeError('backup_mismatch')
  finally:target.close();reader.close()
  os.chmod(dest,0o600)
  c.execute('UPDATE models SET enabled=0 WHERE enabled=1 AND '+DENY_MODEL)
  c.execute('UPDATE api_keys SET enabled=0 WHERE enabled=1 AND '+DENY_KEY)
  for t in ('fallback_config','profile_models'):
   c.execute('UPDATE '+t+' SET enabled=0 WHERE enabled=1 AND model_db_id IN (SELECT id FROM models WHERE '+DENY_MODEL+')')
  model_new=DENY_MODEL.replace('platform','NEW.platform').replace('model_id','NEW.model_id')
  key_new=DENY_KEY.replace('platform','NEW.platform').replace('base_url','NEW.base_url')
  model_lookup='EXISTS (SELECT 1 FROM models WHERE id=NEW.model_db_id AND '+DENY_MODEL+')'
  for table,prefix,pred in [('models','models',model_new),('api_keys','keys',key_new),('fallback_config','fallback',model_lookup),('profile_models','profiles',model_lookup)]:
   for action in ('INSERT','UPDATE'):
    name='arena_risk_'+prefix+'_'+action.lower()
    c.execute('CREATE TRIGGER '+name+' BEFORE '+action+' ON '+table+' WHEN NEW.enabled=1 AND '+pred+" BEGIN SELECT RAISE(ABORT, 'blocked by narrow risk policy'); END")
  if c.execute('SELECT count(*) FROM models WHERE enabled=1 AND '+DENY_MODEL).fetchone()[0] or c.execute('SELECT count(*) FROM api_keys WHERE enabled=1 AND '+DENY_KEY).fetchone()[0]:raise RuntimeError('verify_failed')
  c.commit()
  return root.name,before
 except BaseException:
  c.rollback();raise
 finally:c.close()
def main():
 tree_value=os.environ.get('FREELLMAPI_TREE');workspace_value=os.environ.get('FREELLMAPI_WORKSPACE')
 if not tree_value or not workspace_value:raise RuntimeError('runtime_path_not_configured')
 tree=Path(tree_value);db=tree/'server/data/freeapi.db';workspace=Path(workspace_value)
 import subprocess
 r=subprocess.run(['git','-C',str(tree),'rev-parse','HEAD'],capture_output=True,text=True,timeout=5)
 if r.returncode or r.stdout.strip()!='6a5705a844b689d7138c5ca7891d7233de1fdce6':raise RuntimeError('unexpected_revision')
 # Ensure no database path overrides are configured in the normal env files.
 for p in (tree/'.env',tree/'server/.env'):
  if p.is_symlink():raise RuntimeError('env_symlink')
  if p.is_file() and any(re.match(r'^\s*(?:export\s+)?FREEAPI_DB_PATH\s*=',x) for x in p.read_text(errors='replace').splitlines()):raise RuntimeError('db_override')
 # Bind the database decision to the actual live 3001 process; no values are printed.
 inodes=set()
 for f in ('/proc/net/tcp','/proc/net/tcp6'):
  try:
   for line in Path(f).read_text().splitlines()[1:]:
    cols=line.split()
    if cols[1].split(':')[-1].upper()=='0BB9' and cols[3]=='0A':inodes.add(cols[9])
  except OSError:pass
 owners=[]
 for p in Path('/proc').iterdir():
  if not p.name.isdigit():continue
  try:
   if any(os.readlink(fd).startswith('socket:[') and os.readlink(fd)[8:-1] in inodes for fd in (p/'fd').iterdir()):owners.append(p)
  except OSError:pass
 if len(owners)!=1:raise RuntimeError('listener_ambiguous')
 try:
  cmd=(owners[0]/'cmdline').read_bytes().split(b'\0');cwd=Path(os.readlink(owners[0]/'cwd')).resolve()
  def matches(arg):
   try:
    text=arg.decode()
    if not text.endswith('/index.js') and text!='index.js':return False
    path=Path(text) if os.path.isabs(text) else cwd/text
    return path.resolve()==(tree/'server/dist/index.js').resolve()
   except (UnicodeDecodeError,OSError):return False
  if cwd not in {tree.resolve(),(tree/'server').resolve()} or not any(matches(x) for x in cmd):raise RuntimeError('unexpected_listener')
  env=(owners[0]/'environ').read_bytes().split(b'\0')
  if any(x.startswith(b'FREEAPI_DB_PATH=') and x.split(b'=',1)[1].strip() for x in env):raise RuntimeError('db_override')
 except OSError:raise RuntimeError('listener_unreadable')
 name,counts=apply(db,workspace)
 print('risk_db_guard_installed=True');print('previous_risky_model_count='+str(counts['models']));print('previous_risky_key_count='+str(counts['keys']));print('backup_id='+name.lstrip('.'));print('full_free_only_boundary_verified=False')
if __name__=='__main__':
 try:main()
 except Exception as e:
  allowed={'unsafe_path','unexpected_schema','existing_guard','backup_failed','backup_mismatch','verify_failed','unexpected_revision','env_symlink','db_override','listener_ambiguous','unexpected_listener','listener_unreadable','runtime_path_not_configured'}
  print('guard_error='+str(e) if str(e) in allowed else 'guard_error=other');sys.exit(1)
