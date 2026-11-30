import hashlib, json, subprocess, sys, tempfile, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from reference import analyze
from fetch_models import main as fetch_main
from audio import make_music,digest

class Safety(unittest.TestCase):
    def test_model_fetch_requires_opt_in(self):
        with tempfile.TemporaryDirectory() as d:
            target=Path(d)/'absent'
            result=subprocess.run([sys.executable,str(ROOT/'fetch_models.py'),'--target',str(target)],capture_output=True,text=True)
            self.assertEqual(result.returncode,2);self.assertFalse(target.exists())
    def test_reference_refuses_missing_and_unverified_source(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/'video').write_bytes(b'x');(p/'analyze.py').write_text('print(1)')
            with self.assertRaises(ValueError):analyze(p/'video',p/'analyze.py','/bin/false',p/'output')
            self.assertFalse((p/'output').exists())
    def test_music_no_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/'music.wav';make_music(.1,f);h=digest(f)
            with self.assertRaises(ValueError):make_music(.1,f)
            self.assertEqual(h,digest(f))
    def test_remotion_disabled(self):
        result=subprocess.run(['node',str(ROOT/'remotion_test.mjs')],capture_output=True,text=True)
        self.assertNotEqual(result.returncode,0);self.assertIn('BLOCKED',result.stderr)
if __name__=='__main__':unittest.main()
