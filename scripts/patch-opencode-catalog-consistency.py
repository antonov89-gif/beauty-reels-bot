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
def bootstrap(path):
 text=path.read_text()
 edits=[('audit = module("opencode-state-audit")','audit = module("opencode-state-audit")\ncatalog_consistency = module("opencode-catalog-consistency")'),
 ('    fence = None\n    changed = False','    fence = None\n    catalog = None\n    changed = False'),
 ('        fence.quiesce()\n        idle(server, contexts, missing, not rollback_source)',
  '        fence.quiesce()\n        idle(server, contexts, missing, not rollback_source)\n        catalog = catalog_consistency.Lease(server.env, folder)\n        catalog_consistency.preflight(catalog, sys.modules[__name__], server, contexts, folder)'),
 ('        projects, skills = project_state(server, contexts)',
  '        projects, skills = catalog_consistency.d.capture(sys.modules[__name__], server, contexts, folder / "state-before-api.json")\n        catalog_consistency.d.private_save(folder / "state-before-launch.json", catalog_consistency.d.launch_state(server))'),
 ('        graceful_stop(server)','        catalog.check()\n        graceful_stop(server)'),
 ('        after, _ = project_state(current, contexts)',
  '''        after, _ = catalog_consistency.d.capture(sys.modules[__name__], current, contexts, folder / "state-after-api.json")
        catalog.check()
        project_ids, session_ids = catalog_consistency.d.context_ids(current.database(), contexts)
        catalog_consistency.d.record(folder, projects, after, baseline["database"], audit.database_snapshot(current.database(), None),
                                     baseline["files"], r.files_state(audit, paths), project_ids=project_ids, session_ids=session_ids,
                                     launch_before=json.loads((folder / "state-before-launch.json").read_text()),
                                     launch_after=catalog_consistency.d.launch_state(current))'''),
 ('        journal["committed"] = True','        catalog.check(); catalog.release(); catalog = None\n        journal["committed"] = True'),
 ('            fence.release(); fence = None','            if catalog: catalog.release(); catalog = None\n            fence.release(); fence = None'),
 ('    finally:\n        if fence:\n            fence.process.stdin.close()\n            fence.process.wait(timeout=100)',
  '    finally:\n        try:\n            if catalog: catalog.release()\n        finally:\n            if fence:\n                fence.process.stdin.close()\n                fence.process.wait(timeout=100)')]
 for old,new in edits:
  if text.count(old)!=1:raise ValueError('Approved bootstrap source differs; catalog patch not applied')
  text=text.replace(old,new)
 compile(text,str(path),'exec');path.write_text(text)
if __name__=='__main__':
 if len(sys.argv)>2 and sys.argv[1]=='bootstrap':bootstrap(Path(sys.argv[2]))
 else:patch(Path(sys.argv[1]))
