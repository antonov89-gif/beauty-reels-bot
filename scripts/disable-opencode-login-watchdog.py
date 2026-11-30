#!/usr/bin/env python3
"""Disable only our exact login watchdog hook, with private backup; no server restart."""
import fcntl,hashlib,os,shutil,subprocess,sys,tempfile
from pathlib import Path
os.umask(0o077)
H=Path.home();bashrc=H/'.bashrc';target=H/'.local/bin/opencode-safe-watchdog.py';lock=H/'.config/opencode-guardian.lock'
hook=(b'\n# >>> opencode-safe-watchdog >>>\n[ -f "$HOME/.local/bin/opencode-safe-watchdog.py" ] && nohup python3 "$HOME/.local/bin/opencode-safe-watchdog.py" --watch >> "$HOME/.opencode-safe-watchdog.log" 2>&1 < /dev/null &\n# <<< opencode-safe-watchdog <<<\n')
def live_watchdog():
 for p in Path('/proc').iterdir():
  if not p.name.isdigit():continue
  try:
   if p.stat().st_uid!=os.getuid():continue
   args=(p/'cmdline').read_bytes().split(b'\0');
   if len(args)>=3 and os.path.basename(args[0]).startswith(b'python') and args[1]==os.fsencode(str(target)) and args[2]==b'--watch':return True
  except OSError:pass
 return False
def main():
 if bashrc.is_symlink() or not bashrc.is_file() or bashrc.stat().st_uid!=os.getuid() or target.is_symlink() or lock.is_symlink():raise RuntimeError('unsafe_path')
 original=bashrc.read_bytes()
 if b'# >>> opencode-safe-watchdog >>>' not in original:
  if live_watchdog():raise RuntimeError('live_watchdog_manual_review_required')
  print('login_hook=ABSENT');print('watchdog_running=NO');return
 if original.count(hook)!=1 or original.count(b'# >>> opencode-safe-watchdog >>>')!=1 or original.count(b'# <<< opencode-safe-watchdog <<<')!=1:raise RuntimeError('unexpected_hook')
 with lock.open('a') as f:
  try:fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
  except BlockingIOError:raise RuntimeError('guardian_busy')
  if live_watchdog():raise RuntimeError('live_watchdog_manual_review_required')
  if bashrc.read_bytes()!=original:raise RuntimeError('bashrc_changed')
  backup=Path(tempfile.mkdtemp(prefix='.opencode-watchdog-disable-backup-',dir='/workspaces'));(backup/'bashrc').write_bytes(original);os.chmod(backup/'bashrc',0o600)
  if target.is_file():shutil.copyfile(target,backup/'watchdog.py');os.chmod(backup/'watchdog.py',0o600)
  tmp=bashrc.with_name('.bashrc.arena-'+os.urandom(8).hex());fd=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_EXCL,bashrc.stat().st_mode & 0o777)
  try:
   with os.fdopen(fd,'wb') as out:out.write(original.replace(hook,b'',1));out.flush();os.fsync(out.fileno())
   if bashrc.is_symlink() or hashlib.sha256(bashrc.read_bytes()).digest()!=hashlib.sha256(original).digest():raise RuntimeError('bashrc_changed')
   os.replace(tmp,bashrc)
  finally:
   if tmp.exists():tmp.unlink()
  if live_watchdog():raise RuntimeError('watchdog_started_concurrently')
 print('login_hook=DISABLED');print('private_backup=CREATED');print('watchdog_running=NO');print('server_restart=NOT_ATTEMPTED')
if __name__=='__main__':
 try:main()
 except Exception as e:
  reason=str(e) if str(e) in {'unsafe_path','live_watchdog_manual_review_required','unexpected_hook','guardian_busy','bashrc_changed','watchdog_started_concurrently'} else 'other'
  print('disable_watchdog_error='+reason);sys.exit(1)
