#!/usr/bin/env python3
"""Read-only Codespace secret-presence diagnostic. Never print secret values."""
import json,os,shutil,sqlite3,sys

def report(env):
 return {'schema':'gemini-codespace-preflight/1',
  'codespaces_marker':env.get('CODESPACES')=='true',
  'secret_present':bool(env.get('GEMINI_API_KEY','').strip()),
  'source_repository':env.get('GITHUB_REPOSITORY') or None,
  'opencode_on_path':bool(shutil.which('opencode')),
  'python_version':'.'.join(map(str,sys.version_info[:3])),
  'sqlite_version':sqlite3.sqlite_version,
  'scope':'read-only metadata only; no inference, billing verification, setup or OpenCode compatibility test'}
if __name__=='__main__':
 r=report(os.environ);print(json.dumps(r));sys.exit(0 if r['codespaces_marker'] else 2)
