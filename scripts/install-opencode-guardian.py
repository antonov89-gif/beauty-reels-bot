#!/usr/bin/env python3
"""Back up and atomically replace only the existing guardian; never restart OpenCode."""
import hashlib,os,shutil,subprocess,sys,tempfile
from pathlib import Path
os.umask(0o077)
def main():
 home=Path.home();source=Path(sys.argv[1]);target=home/'.local/bin/opencode-guardian.sh';root=Path('/workspaces')
 if root.is_symlink() or not root.is_dir() or target.is_symlink() or not target.is_file() or target.stat().st_uid!=os.getuid() or source.is_symlink() or not source.is_file():raise RuntimeError('unsafe_paths')
 candidate=source.read_bytes();old=target.read_bytes();r=subprocess.run(['bash','-n',str(source)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=5)
 if r.returncode:raise RuntimeError('syntax')
 # Only a healthy server is eligible; candidate exits without writing or restarting.
 r=subprocess.run(['bash',str(source)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=20)
 if r.returncode:raise RuntimeError('candidate_check_failed')
 backup=Path(tempfile.mkdtemp(prefix='.opencode-startup-backup-',dir=root))
 for name,p in [('guardian.sh',target),('server.env',home/'.config/opencode-server.env'),('bashrc',home/'.bashrc'),('unit.service',home/'.config/systemd/user/opencode-guardian.service')]:
  if p.is_symlink():raise RuntimeError('symlinked_backup_source')
  if p.is_file():shutil.copyfile(p,backup/name);os.chmod(backup/name,0o600)
 if (backup/'guardian.sh').read_bytes()!=old:raise RuntimeError('backup_verify_failed')
 tmp=target.with_name(target.name+'.arena-'+os.urandom(8).hex());fd=os.open(tmp,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o700)
 try:
  with os.fdopen(fd,'wb') as f:f.write(candidate);f.flush();os.fsync(f.fileno())
  if target.is_symlink() or hashlib.sha256(target.read_bytes()).digest()!=hashlib.sha256(old).digest():raise RuntimeError('guardian_changed_concurrently')
  os.replace(tmp,target)
 finally:
  if tmp.exists():tmp.unlink()
 result=subprocess.run(['bash',str(target)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=20)
 print('startup_backup_created=True');print('backup_id='+backup.name.replace('.',''));print('guardian_installed=True');print('guardian_existing_server_check_passed='+str(result.returncode==0));print('server_restart_attempted=False')
 if result.returncode:raise RuntimeError('postcheck_failed')
if __name__=='__main__':
 try:main()
 except Exception as e:print('install_error='+str(e) if str(e) in {'unsafe_paths','syntax','candidate_check_failed','symlinked_backup_source','backup_verify_failed','guardian_changed_concurrently','postcheck_failed'} else 'install_error=other');sys.exit(1)
