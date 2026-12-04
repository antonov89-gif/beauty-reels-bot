import importlib.util,subprocess,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('stage',ROOT/'scripts/stage-opencode-catalog-consistency.py');v=importlib.util.module_from_spec(spec);spec.loader.exec_module(v)
class Tests(unittest.TestCase):
 def test_managed(self):
  self.exercise('managed','python3 scripts/patch-opencode-state-diff.py "$folder/opencode-managed-transition.py"')
 def test_bootstrap(self):
  self.exercise('bootstrap','cp "$source_dir/opencode-skill-backup-scope.py" "$input/"')
 def exercise(self,mode,anchor):
  with tempfile.TemporaryDirectory() as folder:
   path=Path(folder)/'dispatch.sh';path.write_text('#!/bin/bash\n'+anchor+'\n')
   v.stage(path,mode);subprocess.run(['bash','-n',str(path)],check=True)
   self.assertIn('opencode-catalog-preflight',path.read_text())
   with self.assertRaises(ValueError):v.stage(path,mode)
if __name__=='__main__':unittest.main()
