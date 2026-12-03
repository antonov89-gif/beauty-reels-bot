import importlib.util,json,os,tempfile,unittest,sqlite3
from types import SimpleNamespace
from unittest.mock import patch
from pathlib import Path
spec=importlib.util.spec_from_file_location('diff',Path(__file__).resolve().parents[1]/'scripts/opencode-state-diff.py')
d=importlib.util.module_from_spec(spec);spec.loader.exec_module(d)
class Tests(unittest.TestCase):
 def test_no_dropped_fields(self):
  changes=list(d.differences({'x':None,'token':'private','a':[1,2]},{'x':False,'token':'changed','a':[2,1],'new':0}))
  self.assertEqual(len(changes),5)
  self.assertIn(('/x',None,False,'type-change'),changes)
 def test_identity(self):self.assertEqual(list(d.differences({'a':[1,2]},{'a':[1,2]})),[])
 def test_context_ids(self):
  c=json.dumps(('/project',None));v=d.project_diff({c:{'/mcp':{'x':{'status':'connected'}}}},{c:{'/mcp':{'x':{'status':'failed'}}}},{c:['p']},{c:['s']})
  self.assertEqual(v[0]['endpoint'],'/mcp');self.assertEqual(v[0]['field'],'/x/status');self.assertEqual(v[0]['project_id'],['p']);self.assertEqual(v[0]['session_id'],['s'])
 def test_private_durable_record(self):
  with tempfile.TemporaryDirectory() as folder:
   root=Path(folder);root.chmod(0o700)
   report=d.record(root,{}, {},{'session':1},{'session':2},{},{},cause='fixture')
   self.assertEqual(json.loads((root/'state-diff.json').read_text()),json.loads(json.dumps(report)))
   self.assertEqual((root/'state-diff.json').stat().st_mode&0o777,0o600)
 def test_symlink_rejected(self):
  with tempfile.TemporaryDirectory() as folder:
   root=Path(folder);(root/'target').write_text('retain');(root/'state-diff.json').symlink_to(root/'target')
   with self.assertRaises(ValueError):d.private_save(root/'state-diff.json',{})
   self.assertEqual((root/'target').read_text(),'retain')
 def test_nonprivate_parent_rejected(self):
  with tempfile.TemporaryDirectory() as folder:
   root=Path(folder);root.chmod(0o755)
   with self.assertRaises(ValueError):d.private_save(root/'state-diff.json',{})
 def test_arrays_remain_order_sensitive(self):self.assertTrue(list(d.differences(['a','b'],['b','a'])))
 def test_missing_field(self):self.assertEqual(list(d.differences({'x':1},{}))[0][3],'missing-field')
 def test_failed_endpoint_capture_survives_recovery(self):
  with tempfile.TemporaryDirectory() as folder:
   target=Path(folder)/'api.json'
   def get(*args,**kwargs):raise TimeoutError('fixture deadline')
   server=SimpleNamespace(get=get)
   module=SimpleNamespace(project_state=lambda s,contexts:s.get('/mcp',{'directory':'/project'}))
   with patch.object(d,'launch_state',lambda _:{}):
    with self.assertRaises(TimeoutError):d.capture(module,server,[],target)
   observed=json.loads(target.read_text())
   self.assertEqual(observed['responses'][0]['endpoint'],'/mcp')
   self.assertEqual(observed['responses'][0]['error_class'],'TimeoutError')
   self.assertIs(server.get,get)
 def test_database_row_identity_and_original_data_retained(self):
  with tempfile.TemporaryDirectory() as folder:
   files=[Path(folder)/x for x in ('before.db','after.db')]
   for path,status in zip(files,('running','error')):
    with sqlite3.connect(path) as db:
     db.execute('create table part (id text, session_id text, data text)')
     db.execute('insert into part values (?,?,?)',('part-one','session-one',json.dumps({'callID':'call-one','state':{'status':status}})))
   changes=d.database_rows(*files,{'part':'id'})
   self.assertEqual(changes[0]['session_id'],'session-one');self.assertEqual(changes[0]['tool_call_id'],'call-one')
   self.assertEqual(json.loads(changes[0]['expected'])['state']['status'],'running')
   self.assertEqual(json.loads(changes[0]['actual'])['state']['status'],'error')
 def test_patcher_preserves_strict_gate_and_saves_before_recovery(self):
  spec=importlib.util.spec_from_file_location('patcher',Path(__file__).resolve().parents[1]/'scripts/patch-opencode-state-diff.py')
  p=importlib.util.module_from_spec(spec);spec.loader.exec_module(p)
  with tempfile.TemporaryDirectory() as folder:
   target=Path(folder)/'controller.py';target.write_text((Path(__file__).resolve().parents[1]/'scripts/opencode-managed-transition.py').read_text());p.patch(target);text=target.read_text()
   self.assertIn("if actual!=projects or actual_database!=baseline['database'] or actual_files!=expected:",text)
   self.assertLess(text.index('evidence=state_diff.record'),text.index("raise r.Gate('Managed copy does not preserve"))
   self.assertLess(text.index("state_diff.private_save(folder/'state-diff-failure.json'"),text.index('            recover(folder)'))
   with self.assertRaises(ValueError):p.patch(target)
if __name__=='__main__':unittest.main()
