import importlib.util,tempfile,unittest,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def load(name,path):
 s=importlib.util.spec_from_file_location(name,path);v=importlib.util.module_from_spec(s);s.loader.exec_module(v);return v
stage=load('stage',ROOT/'scripts/stage-opencode-state-diff.py')
scope=load('scope',ROOT/'scripts/patch-opencode-skill-scope.py')
class Tests(unittest.TestCase):
 def test_tested_patch_staged_before_worker(self):
  with tempfile.TemporaryDirectory() as folder:
   path=Path(folder)/'dispatch.sh';path.write_text((ROOT/'scripts/dispatch-managed-transition.sh').read_text());scope.patch_dispatch(path);stage.stage(path)
   text=path.read_text();self.assertLess(text.index('patch-opencode-state-diff.py'),text.index('tar -C'))
   self.assertIn('cp scripts/opencode-state-diff.py "$folder/"',text)
   subprocess.run(['bash','-n',str(path)],check=True)
   with self.assertRaises(ValueError):stage.stage(path)
 def test_unexpected_source_rejected(self):
  with tempfile.TemporaryDirectory() as folder:
   path=Path(folder)/'dispatch.sh';path.write_text('unreviewed')
   with self.assertRaises(ValueError):stage.stage(path)
if __name__=='__main__':unittest.main()
