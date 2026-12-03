import importlib.util,os,shutil,subprocess,sys,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def module(name,file):
 s=importlib.util.spec_from_file_location(name,file);v=importlib.util.module_from_spec(s);sys.modules[name]=v;s.loader.exec_module(v);return v
scope=module('scope',ROOT/'scripts/opencode-skill-backup-scope.py')
class SkillScope(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name);self.skill=self.root/'skills/real';self.skill.mkdir(parents=True);self.file=self.skill/'SKILL.md';self.file.write_text('preserve skill')
 def tearDown(self):self.temp.cleanup()
 def item(self,path):return {'name':'physical','location':str(path)}
 def test_builtin_exact_and_physical_preserved(self):
  items=[{'name':'customize-opencode','location':'<built-in>'},self.item(self.file)]
  before=[dict(v) for v in items];self.assertEqual(scope.physical_roots(items),{self.skill});self.assertEqual(items,before)
 def test_invalid_markers_and_relative_paths(self):
  for v in (' <built-in>','<BUILT-IN>','<built-in>/SKILL.md','SKILL.md','../SKILL.md','',None,3):
   with self.subTest(value=v),self.assertRaises((ValueError,TypeError)):scope.physical_roots([self.item(v) if v is not None else {}])
 def test_missing_directory_and_traversal(self):
  for v in (self.skill/'missing',self.skill,self.root/'skills/../skills/real/SKILL.md'):
   with self.subTest(path=v),self.assertRaises((ValueError,OSError)):scope.physical_roots([self.item(v)])
 def test_internal_alias_preserves_source(self):
  (self.skill/'alias.md').symlink_to(self.file);self.assertEqual(scope.physical_roots([self.item(self.file)]),{self.skill})
 def test_safe_directory_alias_remains_in_manifest_scope(self):
  alias=self.root/'alias-root';alias.symlink_to(self.skill,target_is_directory=True)
  self.assertEqual(scope.physical_roots([self.item(alias/'SKILL.md')]),{alias})
 def test_escaping_file_and_tree_links_refused(self):
  other=self.root/'outside';other.write_text('not inside skill');link=self.skill/'external';link.symlink_to(other)
  with self.assertRaises(ValueError):scope.physical_roots([self.item(link)])
  with self.assertRaises(ValueError):scope.physical_roots([self.item(self.file)])
 def test_recursive_symlink_refused(self):
  (self.skill/'loop').symlink_to(self.skill,target_is_directory=True)
  with self.assertRaises((ValueError,RuntimeError)):scope.physical_roots([self.item(self.file)])
 def test_fifo_refused(self):
  os.mkfifo(self.skill/'pipe')
  with self.assertRaises(ValueError):scope.physical_roots([self.item(self.file)])
 def test_controller_overlap_both_directions(self):
  controller=self.root/'controller';controller.mkdir();child=controller/'child';child.mkdir()
  for paths in ({'skills':[self.root]},{'memory':[child]}):
   with self.assertRaises(ValueError):scope.check_boundaries(paths,controller)
  scope.check_boundaries({'skills':[self.skill]},controller)
 def test_actual_project_inventory_retains_virtual(self):
  controller=module('approved',ROOT/'scripts/opencode-bootstrap-approved.py')
  items=[{'name':'customize-opencode','location':'<built-in>'},self.item(self.file)]
  class Server:
   def get(_,route,query):return 200, items if route=='/skill' else [] if route in ('/session','/agent') else {}
  inventory,roots=controller.project_state(Server(),[(str(self.root),None)])
  self.assertEqual(roots,{self.skill});entry=next(iter(inventory.values()))['/skill'];self.assertEqual(entry['customize-opencode']['location'],'<built-in>');self.assertIn('physical',entry)
if __name__=='__main__':unittest.main()
