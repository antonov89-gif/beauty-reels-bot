import importlib.util, json, subprocess, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
PACKAGE=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('v87install',PACKAGE/'install.py')
mod=importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
class InstallerTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup); self.root=Path(self.temp.name)
    def fake_git(self, head=mod.EXPECTED):
        def run(cmd,**kw):
            return subprocess.CompletedProcess(cmd,0,str(self.root)+'\n' if '--show-toplevel' in cmd else head+'\n','')
        return patch.object(mod.subprocess,'run',side_effect=run)
    def test_additive_repeat_and_conflict(self):
        original=self.root/'AGENTS.md'; original.write_bytes(b'original\n')
        with self.fake_git():
            self.assertIn('INSTALLED',mod.install(self.root))
            self.assertIn('UNCHANGED',mod.install(self.root))
            self.assertEqual(original.read_bytes(),b'original\n')
            target=self.root/'.unified-v87'/'doctor.py'; target.write_text('preserve user change')
            with self.assertRaises(ValueError): mod.install(self.root)
            self.assertEqual(target.read_text(),'preserve user change')
    def test_bad_head_does_not_write(self):
        with self.fake_git('a'*40):
            with self.assertRaises(ValueError): mod.install(self.root)
        self.assertFalse((self.root/'.unified-v87').exists())
    def test_symlink_refused(self):
        other=self.root/'elsewhere'; other.mkdir(); (self.root/'.unified-v87').symlink_to(other,target_is_directory=True)
        with self.fake_git():
            with self.assertRaises(ValueError): mod.install(self.root)
        self.assertEqual(list(other.iterdir()),[])
    def test_manifest_hashes(self):
        data=json.loads((PACKAGE/'manifest.json').read_text())
        for name in mod.FILES: self.assertEqual(mod.digest(PACKAGE/'payload'/name),data['payload_sha256'][name])
    def test_real_git_head_mismatch(self):
        subprocess.run(['git','init','-q',str(self.root)],check=True)
        subprocess.run(['git','-C',str(self.root),'-c','user.name=Test','-c','user.email=test@example.invalid','commit','--allow-empty','-qm','test'],check=True)
        with self.assertRaises(ValueError): mod.install(self.root)
        self.assertFalse((self.root/'.unified-v87').exists())
if __name__ == '__main__': unittest.main()
