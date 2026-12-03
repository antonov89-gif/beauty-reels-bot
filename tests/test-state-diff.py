import importlib.util,json,os,tempfile,unittest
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
if __name__=='__main__':unittest.main()
