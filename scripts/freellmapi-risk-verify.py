#!/usr/bin/env python3
"""Verify persisted narrow DB trigger against real disabled AI Horde row, rolled back."""
import sqlite3,sys
from pathlib import Path
p=Path('/home/codespace/youtube-factory/vendor/freellmapi/server/data/freeapi.db')
def emit(k,v):print(k+'='+str(v),flush=True)
try:
 c=sqlite3.connect(p,timeout=10);c.execute('BEGIN IMMEDIATE')
 try:
  before=c.execute("SELECT count(*) FROM api_keys WHERE platform='aihorde' AND enabled=0").fetchone()[0]
  emit('disabled_aihorde_keys',before)
  emit('enabled_aihorde_keys',c.execute("SELECT count(*) FROM api_keys WHERE platform='aihorde' AND enabled=1").fetchone()[0])
  emit('enabled_aihorde_models',c.execute("SELECT count(*) FROM models WHERE platform='aihorde' AND enabled=1").fetchone()[0])
  emit('enabled_kimi_models',c.execute("SELECT count(*) FROM models WHERE lower(model_id) LIKE '%kimi%' AND enabled=1").fetchone()[0])
  emit('all_enabled_models',c.execute('SELECT count(*) FROM models WHERE enabled=1').fetchone()[0]);emit('all_enabled_keys',c.execute('SELECT count(*) FROM api_keys WHERE enabled=1').fetchone()[0]);emit('risk_trigger_count',c.execute("SELECT count(*) FROM sqlite_master WHERE type='trigger' AND name LIKE 'arena_risk_%'").fetchone()[0])
  blocked=False
  if before:
   try:c.execute("UPDATE api_keys SET enabled=1 WHERE platform='aihorde' AND enabled=0")
   except sqlite3.IntegrityError:blocked=True
  emit('real_aihorde_reenable_blocked',blocked)
 finally:c.rollback();c.close()
 emit('test_transaction_rolled_back',True);emit('complete_runtime_allowlist_proven',False)
except Exception as e:emit('verification_error',type(e).__name__);sys.exit(1)
