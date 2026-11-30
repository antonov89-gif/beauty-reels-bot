#!/usr/bin/env python3
"""Privately preserve orphan commit plus live state, without modifying either."""
import os,shutil,subprocess,tempfile,sqlite3,sys
from pathlib import Path
os.umask(0o077);R=Path('/workspaces/codespaces-blank');F=Path('/home/codespace/youtube-factory');W=Path('/workspaces');expected='c691ae877ee1426a4f2171147ffc77fd697eb8cb'
def git(*a):return subprocess.run(['git','-C',str(R),*a],capture_output=True,timeout=30)
def main():
 if W.is_symlink() or not W.is_dir():raise RuntimeError('unsafe_workspace')
 if git('rev-parse','HEAD').stdout.decode().strip()!=expected:raise RuntimeError('unexpected_head')
 state=F/'state/project_state.json';repo_state=R/'state/project_state.json';db=F/'vendor/freellmapi/server/data/freeapi.db'
 for p in (state,repo_state,db):
  if p.is_symlink() or not p.is_file():raise RuntimeError('unsafe_source')
 out=Path(tempfile.mkdtemp(prefix='.opencode-local-audit-backup-',dir=W))
 for name,p in [('factory-project-state.json',state),('repo-project-state.json',repo_state)]:
  shutil.copyfile(p,out/name);os.chmod(out/name,0o600)
 bundle=out/'local-history.bundle';r=git('bundle','create',str(bundle),'HEAD')
 if r.returncode or git('bundle','verify',str(bundle)).returncode:raise RuntimeError('bundle_failed')
 os.chmod(bundle,0o600)
 source=sqlite3.connect('file:'+str(db)+'?mode=ro',uri=True,timeout=5);target=sqlite3.connect(str(out/'freeapi.sqlite3'),timeout=5)
 try:
  source.backup(target,pages=128,sleep=0.05)
  if target.execute('pragma quick_check').fetchone()[0]!='ok':raise RuntimeError('sqlite_check_failed')
 finally:target.close();source.close()
 os.chmod(out/'freeapi.sqlite3',0o600)
 print('checkpoint_created=True');print('backup_id='+out.name.lstrip('.'));print('commit_bundle_verified=True');print('distinct_state_files_backed_up=True');print('live_sqlite_snapshot_quick_check=PASS');print('existing_files_changed=False')
if __name__=='__main__':
 try:main()
 except Exception as e:print('checkpoint_error='+str(e) if str(e) in {'unsafe_workspace','unexpected_head','unsafe_source','bundle_failed','sqlite_check_failed'} else 'checkpoint_error=other');sys.exit(1)
