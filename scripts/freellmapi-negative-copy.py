#!/usr/bin/env python3
"""Negative DB trigger tests on an online SQLite copy; no service/API calls."""
import sqlite3,tempfile
from pathlib import Path
def emit(k,v):print(k+'='+str(v),flush=True)
p=Path('/home/codespace/youtube-factory/vendor/freellmapi/server/data/freeapi.db')
try:
 if p.is_symlink() or not p.is_file():raise ValueError('database_unavailable')
 with tempfile.TemporaryDirectory(prefix='arena-freeapi-negative-') as d:
  src=sqlite3.connect('file:'+str(p)+'?mode=ro',uri=True,timeout=10);dst=sqlite3.connect(str(Path(d)/'copy.db'),timeout=10)
  try:src.backup(dst);emit('copy_quick_check_ok',dst.execute('PRAGMA quick_check').fetchone()[0]=='ok')
  finally:src.close()
  def blocked(label,sql,args=()):
   dst.execute('SAVEPOINT test_negative')
   try:
    try:dst.execute(sql,args);emit(label,False)
    except sqlite3.IntegrityError as e:emit(label,'blocked by narrow risk policy' in str(e))
   finally:dst.execute('ROLLBACK TO test_negative');dst.execute('RELEASE test_negative')
  mid=dst.execute('SELECT id FROM models WHERE enabled=1 LIMIT 1').fetchone();kid=dst.execute('SELECT id FROM api_keys WHERE enabled=1 LIMIT 1').fetchone()
  emit('enabled_model_fixture_found',bool(mid));emit('enabled_key_fixture_found',bool(kid))
  if mid:
   blocked('enabled_model_to_kimi_blocked','UPDATE models SET model_id=?, enabled=1 WHERE id=?',('kimi-negative-fixture',mid[0]))
   blocked('enabled_model_to_aihorde_blocked','UPDATE models SET platform=?, enabled=1 WHERE id=?',('aihorde',mid[0]))
  if kid:
   blocked('enabled_key_to_horde_endpoint_blocked','UPDATE api_keys SET base_url=?, enabled=1 WHERE id=?',('https://aihorde.example.invalid',kid[0]))
   blocked('enabled_key_to_moonshot_blocked','UPDATE api_keys SET platform=?, enabled=1 WHERE id=?',('moonshot',kid[0]))
  emit('runtime_allowlist_proven',False);dst.close()
except Exception as e:emit('negative_test_error',type(e).__name__)
