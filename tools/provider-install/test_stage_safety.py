"""Prove that strict PTY admission does not alter rollback or disk gates."""
import ast,importlib.util,sys,unittest
from pathlib import Path
original=Path(sys.argv.pop(1));staged=Path(sys.argv.pop(1));sys.path.insert(0,str(staged))
spec=importlib.util.spec_from_file_location('stage_safety_bootstrap',staged/'opencode-bootstrap-maintenance.py');m=importlib.util.module_from_spec(spec);sys.modules[spec.name]=m;spec.loader.exec_module(m)
class Safety(unittest.TestCase):
 def test_rollback_decisions_unchanged(self):
  def conditions(path):
   return sorted(ast.dump(n.test,include_attributes=False) for n in ast.walk(ast.parse(path.read_text())) if isinstance(n,(ast.If,ast.IfExp)) and any(isinstance(x,ast.Name) and x.id=='rollback_source' for x in ast.walk(n.test)))
  self.assertEqual(conditions(original),conditions(staged/'opencode-bootstrap-maintenance.py'))
 def test_existing_disk_and_data_gates_retained(self):
  text=(staged/'opencode-bootstrap-maintenance.py').read_text()
  self.assertIn('estimate * 2 + 3 * target.stat().st_size',text)
  self.assertIn('Session database differs from backup',text);self.assertIn('Memory or configuration differs from backup',text)
  self.assertIn('b.rollback(target, folder / "binary")',text)
  self.assertIn('Database changed: preserved for review, never overwritten',text)
 def test_no_legacy_pty_500_exemption(self):
  class Server:
   def health(self):pass
   def get(self,route,*args,**kwargs):return (200,{}) if route=='/session/status' else (500,None)
  with self.assertRaisesRegex(m.r.Gate,'Unexpected PTY HTTP 500'):m.idle(Server(),[('/missing',None)],{'/missing'},legacy=False)
if __name__=='__main__':unittest.main()
