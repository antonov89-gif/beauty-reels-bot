#!/usr/bin/env python3
"""Back up selected existing configuration and the live SQLite snapshot locally only."""
import os, sqlite3, subprocess, tempfile, shutil, urllib.parse, sys
from pathlib import Path
os.umask(0o077)
HOME=Path.home(); PIN='6a5705a844b689d7138c5ca7891d7233de1fdce6'

def find_tree():
    skip={'.git','.ssh','.gnupg','.aws','.azure','.kube','.npm','.cache','node_modules','.venv','venv','__pycache__'}
    stack=[(HOME,0)]; found=[]; examined=0
    while stack:
        p,depth=stack.pop();examined+=1
        if examined>100000:raise RuntimeError('scan_limit')
        try: entries=list(os.scandir(p))
        except OSError:continue
        names={e.name for e in entries}
        if {'package.json','server','client'} <= names and 'freellmapi' in str(p).lower():found.append(p)
        for e in entries:
            if depth>=6 or e.name in skip:continue
            if e.name.startswith('.') and e.name not in {'.config','.local','.opencode','.claude','.agents','.github'}:continue
            try:
                if e.is_dir(follow_symlinks=False):stack.append((Path(e.path),depth+1))
            except OSError:pass
    if len(found)!=1:raise RuntimeError('ambiguous_tree')
    p=found[0]
    result=subprocess.run(['git','-C',str(p),'rev-parse','HEAD'],capture_output=True,text=True,timeout=5)
    if result.returncode or result.stdout.strip()!=PIN:raise RuntimeError('unexpected_git_revision')
    return p

def main():
    root=Path('/workspaces')
    if root.is_symlink() or not root.is_dir():raise RuntimeError('workspace_unavailable')
    tree=find_tree();data=tree/'server'/'data'
    dbs=[p for p in data.iterdir() if p.suffix in {'.db','.sqlite','.sqlite3'} and p.is_file() and not p.is_symlink()]
    if len(dbs)!=1:raise RuntimeError('ambiguous_database')
    out=Path(tempfile.mkdtemp(prefix='.freellmapi-recovery-',dir=str(root)))
    dst=out/'database.sqlite3'
    source=sqlite3.connect('file:'+urllib.parse.quote(str(dbs[0]),safe='/')+'?mode=ro',uri=True,timeout=5)
    target=sqlite3.connect(dst,timeout=5)
    try:
        source.backup(target, pages=128, sleep=0.05)
        check=target.execute('PRAGMA quick_check').fetchone()[0]
        if check!='ok':raise RuntimeError('database_integrity_failed')
    finally:target.close();source.close()
    os.chmod(dst,0o600)
    files={
      'freeapi.env':tree/'.env',
      'freeapi-server.env':tree/'server'/'.env',
      'freeapi-encryption-key':data/'.encryption-key',
      'freeapi-config.json':tree/'config.json',
      'freeapi-config.yaml':tree/'config.yaml',
      'freeapi-server-config.json':tree/'server'/'config.json',
      'opencode.json':HOME/'.config'/'opencode'/'opencode.json',
      'opencode.jsonc':HOME/'.config'/'opencode'/'opencode.jsonc',
      'opencode-server.env':HOME/'.config'/'opencode-server.env',
      'opencode-auth.json':HOME/'.local'/'share'/'opencode'/'auth.json',
      'mcp.json':HOME/'.mcp.json',
    }
    copied=0
    for name,path in files.items():
        if path.is_symlink():raise RuntimeError('symlinked_config')
        if path.is_file():
            if path.stat().st_size>20*1024*1024:raise RuntimeError('config_too_large')
            with path.open('rb') as src,(out/name).open('xb') as dest:shutil.copyfileobj(src,dest)
            os.chmod(out/name,0o600);copied+=1
    # Record only local metadata. No secret-bearing content or arbitrary paths leave the Codespace.
    (out/'README.txt').write_text('Private backup: SQLite online backup includes committed WAL data; selected config copies only. Not a full system backup. Do not commit or publish.\n',encoding='utf8')
    print('backup_created=True');print('backup_sqlite_quick_check=PASS');print('backup_config_files='+str(copied));print('backup_id='+out.name.replace('.',''))
if __name__=='__main__':
    try:main()
    except Exception as e:
        print('backup_created=False');print('backup_error='+type(e).__name__)
        sys.exit(1)
