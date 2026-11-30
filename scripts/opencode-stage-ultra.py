#!/usr/bin/env python3
"""Stage one anonymously tested zero-priced model in existing config, without restarting server."""
import hashlib,json,os,shutil,tempfile,sys
from pathlib import Path
P='kilo-anon-nvidia';SUPER='nvidia/nemotron-3.5-super-vl:free';ULTRA='nvidia/nemotron-3-ultra-550b-a55b:free'
def main():
 os.umask(0o077);p=Path.home()/'.config/opencode/opencode.json';root=Path('/workspaces')
 if p.is_symlink() or not p.is_file() or p.stat().st_uid!=os.getuid() or root.is_symlink() or not root.is_dir():raise RuntimeError('unsafe_path')
 raw=p.read_bytes();obj=json.loads(raw);prov=obj.get('provider',{}).get(P,{})
 if prov.get('npm')!='@ai-sdk/openai-compatible' or prov.get('options')!={'baseURL':'https://ai-gateway.kilo.ai/api/v1'} or set(prov.get('models',{}))!={SUPER}:raise RuntimeError('unexpected_provider')
 backup=Path(tempfile.mkdtemp(prefix='.opencode-ultra-backup-',dir=root));dest=backup/'opencode.json'
 with dest.open('xb') as f:f.write(raw);f.flush();os.fsync(f.fileno())
 if dest.read_bytes()!=raw:raise RuntimeError('backup_verify_failed')
 prov['models'][ULTRA]={'name':'Nemotron 3 Ultra free','tool_call':True}
 tmp=p.with_name(p.name+'.arena-'+os.urandom(8).hex());fd=os.open(tmp,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
 try:
  with os.fdopen(fd,'w') as f:json.dump(obj,f,indent=2);f.write('\n');f.flush();os.fsync(f.fileno())
  if p.is_symlink() or hashlib.sha256(p.read_bytes()).digest()!=hashlib.sha256(raw).digest():raise RuntimeError('config_changed_concurrently')
  os.replace(tmp,p)
 finally:
  if tmp.exists():tmp.unlink()
 print('backup_created=True');print('backup_id='+backup.name.replace('.',''));print('ultra_staged=True');print('super_model_preserved=True');print('server_restart_or_cache_refresh=False')
if __name__=='__main__':
 try:main()
 except Exception as e:print('stage_complete=False');print('error_type='+type(e).__name__);print('error_condition='+str(e) if str(e) in {'unsafe_path','unexpected_provider','backup_verify_failed','config_changed_concurrently'} else 'error_condition=other');sys.exit(1)
