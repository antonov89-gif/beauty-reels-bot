#!/usr/bin/env python3
"""Fail closed on an offline FreeLLMAPI DB. Backup under a write lock; never delete rows."""
import os, sys, sqlite3, tempfile, socket
from pathlib import Path
os.umask(0o077)

def disable(database, workspace):
    if database.is_symlink() or not database.is_file():raise RuntimeError('database_missing')
    conn=sqlite3.connect(database,timeout=10)
    try:
        conn.execute('BEGIN IMMEDIATE')
        tables=('models','api_keys','fallback_config')
        before={t:conn.execute('SELECT count(*) FROM '+t+' WHERE enabled=1').fetchone()[0] for t in tables}
        backup_dir=Path(tempfile.mkdtemp(prefix='.freellmapi-pre-disable-',dir=workspace))
        backup=backup_dir/'database.sqlite3'
        reader=sqlite3.connect('file:'+str(database)+'?mode=ro',uri=True,timeout=5)
        dest=sqlite3.connect(backup,timeout=5)
        try:
            reader.backup(dest,pages=128,sleep=0.05)
            if dest.execute('PRAGMA quick_check').fetchone()[0]!='ok':raise RuntimeError('backup_failed')
            for t in tables:
                if dest.execute('SELECT count(*) FROM '+t+' WHERE enabled=1').fetchone()[0]!=before[t]:raise RuntimeError('snapshot_mismatch')
        finally:dest.close();reader.close()
        os.chmod(backup,0o600)
        for t in tables:conn.execute('UPDATE '+t+' SET enabled=0 WHERE enabled<>0')
        for t in tables:
            if conn.execute('SELECT count(*) FROM '+t+' WHERE enabled<>0').fetchone()[0]!=0:raise RuntimeError('disable_failed')
        conn.commit()
        # Read back from a separate connection after commit.
        verify=sqlite3.connect('file:'+str(database)+'?mode=ro',uri=True,timeout=5)
        try:
            after={t:verify.execute('SELECT count(*) FROM '+t+' WHERE enabled<>0').fetchone()[0] for t in tables}
        finally:verify.close()
        return backup_dir.name,before,after
    except BaseException:
        conn.rollback();raise
    finally:conn.close()

def main():
    import runpy
    # The backup module was sent in the same SSH invocation, so it is imported locally.
    from codespace_safe_backup import find_tree
    root=Path('/workspaces')
    if root.is_symlink() or not root.is_dir():raise RuntimeError('workspace_unavailable')
    tree=find_tree()
    # Refuse ambiguous configuration; no arbitrary .env value is printed.
    for key in ('FREEAPI_DB_PATH','FREEAPI_ENV_PATH','FREEAPI_CONFIG_PATH','FREEAPI_CONFIG_JSON'):
        if os.environ.get(key):raise RuntimeError('config_override')
        for p in (tree/'.env',tree/'server'/'.env'):
            try:
                if any(line.lstrip().removeprefix('export ').startswith(key+'=') for line in p.read_text(errors='replace').splitlines()):raise RuntimeError('config_override')
            except FileNotFoundError:pass
    with socket.socket() as sock:
        sock.settimeout(2)
        if sock.connect_ex(('127.0.0.1',3001))==0:raise RuntimeError('server_running')
    db=tree/'server'/'data'/'freeapi.db'
    name,before,after=disable(db,root)
    print('all_unverified_routes_disabled=True')
    for t in before:print('previous_'+t+'_enabled='+str(before[t]))
    for t in after:print('remaining_'+t+'_enabled='+str(after[t]))
    print('snapshot_quick_check=PASS')
    print('snapshot_id='+name.lstrip('.'))
    print('server_started=False')
if __name__=='__main__':
    try:main()
    except Exception as e:
        print('disable_complete=False');print('error_type='+type(e).__name__)
        sys.exit(1)
