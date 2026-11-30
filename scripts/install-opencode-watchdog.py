#!/usr/bin/env python3
"""Install a user-login watchdog with private backup, without restarting the server."""
import hashlib,os,shutil,subprocess,sys,tempfile,time
from pathlib import Path
os.umask(0o077)
def main():
 home=Path.home();src=Path(sys.argv[1]);target=home/'.local/bin/opencode-safe-watchdog.py';bashrc=home/'.bashrc';root=Path('/workspaces');marker='# >>> opencode-safe-watchdog >>>'
 if not root.is_dir() or root.is_symlink() or target.exists() or target.is_symlink() or bashrc.is_symlink() or not bashrc.is_file() or bashrc.stat().st_uid!=os.getuid():raise RuntimeError('unsafe_or_existing_target')
 original=bashrc.read_bytes()
 if marker.encode() in original:raise RuntimeError('hook_already_present')
 if subprocess.run([sys.executable,str(src),'--check'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=12).returncode:raise RuntimeError('server_check_failed')
 backup=Path(tempfile.mkdtemp(prefix='.opencode-watchdog-backup-',dir=root));(backup/'bashrc').write_bytes(original);os.chmod(backup/'bashrc',0o600)
 for name,path in [('guardian.sh',home/'.local/bin/opencode-guardian.sh'),('server.env',home/'.config/opencode-server.env')]:
  if path.is_symlink():raise RuntimeError('symlinked_backup_source')
  if path.is_file():shutil.copyfile(path,backup/name);os.chmod(backup/name,0o600)
 candidate=src.read_bytes(); fd=os.open(target,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o700)
 with os.fdopen(fd,'wb') as f:f.write(candidate);f.flush();os.fsync(f.fileno())
 # The hook is additive and starts at login; the singleton lock suppresses duplicates.
 hook=('\n'+marker+'\n[ -f "$HOME/.local/bin/opencode-safe-watchdog.py" ] && nohup python3 "$HOME/.local/bin/opencode-safe-watchdog.py" --watch >> "$HOME/.opencode-safe-watchdog.log" 2>&1 < /dev/null &\n# <<< opencode-safe-watchdog <<<\n').encode()
 tmp=bashrc.with_name('.bashrc.arena-'+os.urandom(8).hex());fd=os.open(tmp,os.O_CREAT|os.O_EXCL|os.O_WRONLY,bashrc.stat().st_mode & 0o777)
 try:
  with os.fdopen(fd,'wb') as f:f.write(original+hook);f.flush();os.fsync(f.fileno())
  if bashrc.is_symlink() or hashlib.sha256(bashrc.read_bytes()).digest()!=hashlib.sha256(original).digest():raise RuntimeError('bashrc_changed_concurrently')
  os.replace(tmp,bashrc)
 finally:
  if tmp.exists():tmp.unlink()
 log=home/'.opencode-safe-watchdog.log'
 if log.is_symlink():raise RuntimeError('log_symlink')
 with log.open('ab') as f:
  proc=subprocess.Popen([sys.executable,str(target),'--watch'],stdin=subprocess.DEVNULL,stdout=f,stderr=f,start_new_session=True,close_fds=True,cwd=str(home))
 time.sleep(2)
 print('watchdog_backup_created=True');print('backup_id='+backup.name.replace('.',''));print('watchdog_installed=True');print('shell_login_hook_added=True');print('watchdog_process_alive='+str(proc.poll() is None));print('server_restart_attempted=False')
 if proc.poll() is not None:raise RuntimeError('watchdog_not_alive')
if __name__=='__main__':
 try:main()
 except Exception as e:print('watchdog_install_error='+str(e) if str(e) in {'unsafe_or_existing_target','hook_already_present','server_check_failed','symlinked_backup_source','bashrc_changed_concurrently','log_symlink','watchdog_not_alive'} else 'watchdog_install_error=other');sys.exit(1)
