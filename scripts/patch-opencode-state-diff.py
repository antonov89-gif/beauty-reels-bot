"""Add private, durable evidence to the reviewed controller, without changing gates."""
from pathlib import Path
import sys
def patch(path):
 text=path.read_text()
 anchors=[
 ('m=mod(\'opencode-bootstrap-approved\');r=m.r;b=m.b;a=m.audit',"m=mod('opencode-bootstrap-approved');r=m.r;b=m.b;a=m.audit\nstate_diff=mod('opencode-state-diff')"),
 ('        projects,skills=m.project_state(server,contexts)',
  "        projects,skills=state_diff.capture(m,server,contexts,folder/'state-before-api.json')\n        state_diff.private_save(folder/'state-before-launch.json',state_diff.launch_state(server))"),
 ('        actual,_=m.project_state(current,contexts)\n        if actual!=projects or a.database_snapshot(current.database(),None)!=baseline[\'database\'] or r.files_state(a,paths)!=expected:',
  """        actual,_=state_diff.capture(m,current,contexts,folder/'state-after-api.json')
        actual_database=a.database_snapshot(current.database(),None)
        actual_files=r.files_state(a,paths)
        project_ids,session_ids=state_diff.context_ids(current.database(),contexts)
        evidence=state_diff.record(folder,projects,actual,baseline['database'],actual_database,expected,actual_files,
                                   project_ids=project_ids,session_ids=session_ids,
                                   launch_before=json.loads((folder/'state-before-launch.json').read_text()),
                                   launch_after=state_diff.launch_state(current))
        if actual_database!=baseline['database']:
            a.database_snapshot(current.database(),folder/'state-after.db')
            evidence['database_row_differences']=state_diff.database_rows(folder/'opencode.db',folder/'state-after.db',a.SESSION_TABLES)
            state_diff.private_save(folder/'state-diff.json',evidence)
        if actual!=projects or actual_database!=baseline['database'] or actual_files!=expected:"""),
 ('    except Exception:\n        recover(folder)',
  "    except Exception as error:\n        try:\n            state_diff.private_save(folder/'state-diff-failure.json',{'error_class':type(error).__name__,'error':str(error),'before_recovery':True})\n        finally:\n            recover(folder)")]
 for before,after in anchors:
  if text.count(before)!=1:raise ValueError('Reviewed managed controller no longer matches diagnostic anchor')
  text=text.replace(before,after)
 compile(text,str(path),'exec');path.write_text(text)
if __name__=='__main__':
 for path in sys.argv[1:]:patch(Path(path))
