"""Local private handoff primitives, not a cross-platform sync or secrets vault.

Use only in an existing owner-only non-Git directory. No network or providers.
Callers must classify data and exclude credentials. Revisions are append-only;
writes require a live lease and compare-and-swap against the current revision.
"""
import hashlib
import json
import os
import re
import secrets
import sqlite3
import stat
import time
from pathlib import Path

NAME = re.compile(r'^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,95}$')
class Conflict(Exception): pass
class LeaseError(Exception): pass

def _name(value):
    if not isinstance(value, str) or not NAME.fullmatch(value): raise ValueError('invalid identifier')
    return value

def _dir(path):
    p = Path(path)
    if not p.is_absolute() or p.is_symlink() or not p.is_dir(): raise ValueError('private directory required')
    p = p.resolve(strict=True)
    st = p.stat()
    if st.st_uid != os.getuid() or stat.S_IMODE(st.st_mode) & 0o077: raise ValueError('private directory permissions required')
    for parent in (p, *p.parents):
        if (parent / '.git').exists(): raise ValueError('git workspace forbidden')
    return p

def _db(path):
    directory = _dir(path)
    db = directory / 'handoff.sqlite3'
    if db.is_symlink() or (db.exists() and (not db.is_file() or db.stat().st_uid != os.getuid() or stat.S_IMODE(db.stat().st_mode) & 0o077)):
        raise ValueError('unsafe database')
    if not db.exists():
        try:
            fd = os.open(db, os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, 'O_NOFOLLOW', 0), 0o600)
            os.close(fd)
        except FileExistsError:
            # Another local participant may have initialized the store first.
            if db.is_symlink() or not db.is_file() or db.stat().st_uid != os.getuid() or stat.S_IMODE(db.stat().st_mode) & 0o077:
                raise ValueError('unsafe database')
    c = sqlite3.connect(db, timeout=10, isolation_level=None)
    c.execute('PRAGMA busy_timeout=10000')
    c.execute('PRAGMA trusted_schema=OFF')
    c.executescript('''CREATE TABLE IF NOT EXISTS revisions(
      task TEXT NOT NULL, revision INTEGER NOT NULL, parent_hash TEXT,
      digest TEXT NOT NULL, payload TEXT NOT NULL, PRIMARY KEY(task,revision));
      CREATE TABLE IF NOT EXISTS leases(
      task TEXT PRIMARY KEY, owner TEXT NOT NULL, token TEXT NOT NULL, expires REAL NOT NULL);''')
    return c

def acquire(path, task, owner, seconds=300, now=None):
    task, owner = _name(task), _name(owner)
    if type(seconds) is not int or not 1 <= seconds <= 3600: raise ValueError('invalid lease duration')
    now = time.time() if now is None else now
    c = _db(path)
    try:
        c.execute('BEGIN IMMEDIATE')
        row = c.execute('SELECT expires FROM leases WHERE task=?', (task,)).fetchone()
        if row and row[0] > now: raise LeaseError('task already leased')
        token = secrets.token_hex(32)
        c.execute('INSERT OR REPLACE INTO leases VALUES(?,?,?,?)',(task,owner,token,now+seconds))
        c.execute('COMMIT')
        return token
    except BaseException:
        if c.in_transaction: c.execute('ROLLBACK')
        raise
    finally: c.close()

def renew(path, task, owner, token, seconds=300, now=None):
    """Extend a live lease; expired or superseded tokens never revive it."""
    task, owner = _name(task), _name(owner)
    if type(seconds) is not int or not 1 <= seconds <= 3600 or not isinstance(token, str): raise ValueError('invalid lease renewal')
    now = time.time() if now is None else now
    c = _db(path)
    try:
        c.execute('BEGIN IMMEDIATE')
        row = c.execute('SELECT owner,token,expires FROM leases WHERE task=?',(task,)).fetchone()
        if not row or row[0]!=owner or not secrets.compare_digest(row[1],token) or row[2]<=now: raise LeaseError('lease missing or expired')
        c.execute('UPDATE leases SET expires=? WHERE task=?',(now+seconds,task))
        c.execute('COMMIT')
        return now+seconds
    except BaseException:
        if c.in_transaction: c.execute('ROLLBACK')
        raise
    finally: c.close()

def release(path, task, owner, token):
    task, owner = _name(task), _name(owner)
    c = _db(path)
    try:
        c.execute('BEGIN IMMEDIATE')
        result = c.execute('DELETE FROM leases WHERE task=? AND owner=? AND token=?',(task,owner,token))
        if result.rowcount != 1: raise LeaseError('lease not owned')
        c.execute('COMMIT')
    except BaseException:
        if c.in_transaction: c.execute('ROLLBACK')
        raise
    finally: c.close()

def read(path, task):
    c = _db(path)
    try:
        row = c.execute('SELECT revision,digest,payload FROM revisions WHERE task=? ORDER BY revision DESC LIMIT 1',(_name(task),)).fetchone()
        if not row: return {'revision':0,'digest':None,'payload':None}
        if hashlib.sha256(row[2].encode()).hexdigest()!=row[1]: raise ValueError('revision integrity failure')
        return {'revision':row[0],'digest':row[1],'payload':json.loads(row[2])}
    finally: c.close()

def commit(path, task, owner, token, expected_revision, payload, now=None, release_after=False):
    task, owner = _name(task), _name(owner)
    if type(expected_revision) is not int or expected_revision < 0 or not isinstance(payload, dict) or type(release_after) is not bool: raise ValueError('invalid revision')
    raw = json.dumps(payload,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False)
    if len(raw.encode()) > 256000: raise ValueError('payload too large')
    digest = hashlib.sha256(raw.encode()).hexdigest()
    now = time.time() if now is None else now
    c = _db(path)
    try:
        c.execute('BEGIN IMMEDIATE')
        lease = c.execute('SELECT owner,token,expires FROM leases WHERE task=?',(task,)).fetchone()
        if not lease or lease[0]!=owner or not secrets.compare_digest(lease[1],token) or lease[2]<=now: raise LeaseError('lease missing or expired')
        last = c.execute('SELECT revision,digest FROM revisions WHERE task=? ORDER BY revision DESC LIMIT 1',(task,)).fetchone()
        revision, previous = last if last else (0,None)
        if expected_revision != revision: raise Conflict('revision changed')
        if previous == digest: raise Conflict('duplicate revision')
        c.execute('INSERT INTO revisions VALUES(?,?,?,?,?)',(task,revision+1,previous,digest,raw))
        if release_after:
            c.execute('DELETE FROM leases WHERE task=? AND owner=? AND token=?',(task,owner,token))
        c.execute('COMMIT')
        return {'revision':revision+1,'digest':digest}
    except BaseException:
        if c.in_transaction: c.execute('ROLLBACK')
        raise
    finally: c.close()
