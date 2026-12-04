"""Read-only adapter to the existing functional inventory after native testing."""
import importlib.util,json,os,sys,time
from pathlib import Path
os.umask(0o077);run,install=sys.argv[1:3]
assert run.isascii() and run.isdigit() and install.isascii() and install.isdigit()
def load(name):
 spec=importlib.util.spec_from_file_location(name,Path(__file__).with_name(name+'.py'));m=importlib.util.module_from_spec(spec);sys.modules[name]=m;spec.loader.exec_module(m);return m
m=load('opencode-bootstrap-maintenance');e=load('e2e_provider');reporter=load('opencode-catalog-run-report')
root=Path.home()/'.local/state/opencode-rollout'/install
folder=Path.home()/'.local/state/opencode-archive-diagnostics'/run;folder.mkdir(mode=0o700)
out={'mode':'candidate-read-only-postflight','paid_inference_calls':0,'writes_to_live_database':False}
try:
 journal=json.loads((root/'journal.json').read_text());assert journal['committed'] is True
 sums=json.loads((root/'backup-checksums.json').read_text());assert set(sums)=={'opencode.db','private-files.tar','private-files-index.json'}
 assert all(m.r.digest(root/name)==value for name,value in sums.items())
 server=m.r.Server.discover();server.health();m.upgrade.verify_selection(m,server,journal)
 assert m.record_server(server)['env']==journal['server']['env'] and str(server.cwd)==journal['server']['cwd'] and server.argv==journal['server']['argv']
 paths={key:list(map(Path,values)) for key,values in journal['paths'].items()}
 assert m.r.files_state(m.audit,paths)==m.upgrade.expected_files(journal['files'],journal)
 native_path=Path.home()/'.local/state/opencode-archive-diagnostics'/(install+'9')/'report.json'
 native=json.loads(native_path.read_text());assert native['status']=='passed' and native['original_session_history_preserved'] is True
 import sqlite3
 with sqlite3.connect((root/'opencode.db').as_uri()+'?mode=ro',uri=True) as db:original={x[0] for x in db.execute('select id from session')}
 with sqlite3.connect(server.database().as_uri()+'?mode=ro',uri=True) as db:current={x[0] for x in db.execute('select id from session')}
 assert e.original_rows(root/'opencode.db',original)==e.original_rows(server.database(),original)
 assert current==original|{native['test_session_id']},'New user state since test; preserve and inspect, never overwrite'
 out.update(backup_checksums_verified=True,original_sessions=len(original),current_sessions=len(current),all_original_history_equal=True,protected_files_equal=True)
 functional=reporter.functional(server);out['functional']=functional
 assert functional['unfinished_tools']==0 and functional['sqlite_quick_check']==[('ok',)]
 assert functional['opencode_server_pids']==[server.pid] and len(functional['skills'])>=17 and len(functional['agents'])>=7
 assert len(functional['memory_snapshots'])>=7
 expected=m.upgrade.expected_projects(m,root,m.upgrade.storage.read(root/'catalog-approved-expected.json')['baseline_projects'])
 for key,row in expected.items():assert functional['mcp'][json.loads(key)[0]]=={name:value['status'] for name,value in row['/mcp'].items()}
 assert all(row[endpoint]['status']==200 for row in functional['contexts'] for endpoint in ('/pty','/command','/session/status'))
 assert all(row['status']==200 and row['data_received'] for row in functional['sse_connections'])
 out['browser_gateway']=e.gateway_audit()
 out['catalog_lease']=json.loads((root/'catalog-manifest.json').read_text())
 assert out['catalog_lease']['phase']=='released' and out['catalog_lease']['flags_overridden'] is False
 core_services={str(port):functional['services'][port] for port in (3001,20128)}
 out['router_availability']=core_services
 out['status']='passed' if all(row.get('status') in (200,401,403) for row in core_services.values()) else 'core-passed-router-degraded'
except Exception as error:out.update(status='stopped-preserving-evidence',error_class=type(error).__name__,private_error=str(error))
out['finished_ns']=time.time_ns();m.catalog_consistency.d.private_save(folder/'report.json',out)
print(json.dumps({'status':out['status'],'report_sha256':m.r.digest(folder/'report.json'),'original_sessions':out.get('original_sessions'),'current_sessions':out.get('current_sessions')}))
sys.exit(0 if out['status']=='passed' else 1)
