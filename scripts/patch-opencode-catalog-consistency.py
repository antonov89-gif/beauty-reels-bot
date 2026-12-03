"""Minimal staged extension after the existing State Diff patch. No gate removed."""
from pathlib import Path
import sys
def patch(path):
 text=path.read_text()
 edits=[("state_diff=mod('opencode-state-diff')","state_diff=mod('opencode-state-diff')\ncatalog_consistency=mod('opencode-catalog-consistency')"),
 ('    fence=None\n    try:','    fence=None\n    catalog=None\n    try:'),
 ('        fence.quiesce();m.idle(server,contexts,missing,True)',
  "        fence.quiesce();m.idle(server,contexts,missing,True)\n        catalog=catalog_consistency.Lease(server.env,folder)\n        catalog_consistency.preflight(catalog,m,server,contexts,folder)"),
 ('        m.graceful_stop(server)', '        catalog.check()\n        m.graceful_stop(server)'),
 ("        actual,_=state_diff.capture(m,current,contexts,folder/'state-after-api.json')", "        actual,_=state_diff.capture(m,current,contexts,folder/'state-after-api.json')\n        catalog.check()"),
 ("        journal['committed']=True;save(folder/'journal.json',journal)", "        catalog.check();catalog.release();catalog=None\n        journal['committed']=True;save(folder/'journal.json',journal)"),
 ('            fence.release();fence=None','            if catalog:catalog.release();catalog=None\n            fence.release();fence=None'),
 ('    finally:\n        if fence:fence.process.stdin.close();fence.process.wait(timeout=100)',
  '    finally:\n        try:\n            if catalog:catalog.release()\n        finally:\n            if fence:fence.process.stdin.close();fence.process.wait(timeout=100)')]
 for old,new in edits:
  if text.count(old)!=1:raise ValueError('Reviewed controller differs; catalog patch not applied')
  text=text.replace(old,new)
 compile(text,str(path),'exec');path.write_text(text)
if __name__=='__main__':patch(Path(sys.argv[1]))
