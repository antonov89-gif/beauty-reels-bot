import hashlib, sqlite3, subprocess, sys, tempfile, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from engine import frames
from sound import build

class ProductionTests(unittest.TestCase):
    def test_corrupt_frame_reported_without_affecting_neighbors(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);db=sqlite3.connect(':memory:');db.execute('create table frames (n integer,sha256 text)')
            for n in range(3):
                data=str(n).encode();(p/f'frame-{n:06}.png').write_bytes(data)
                db.execute('insert into frames values (?,?)',(n,hashlib.sha256(data).hexdigest()))
            (p/'frame-000001.png').write_bytes(b'damaged')
            self.assertEqual(frames(db,p,0,3),[1])
    def test_bed_is_deterministic_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            a=Path(d)/'a.wav';b=Path(d)/'b.wav';build(a,.1);build(b,.1)
            self.assertEqual(a.read_bytes(),b.read_bytes())
            with self.assertRaises(ValueError):build(a,.1)
    def test_assembly_refuses_existing_output(self):
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/'exists.mp4';f.write_bytes(b'keep')
            args=['--frames',d,'--voice','none','--bed','none','--subtitles','none','--output',str(f)]
            r=subprocess.run([sys.executable,str(ROOT/'assemble.py'),*args],capture_output=True,text=True)
            self.assertNotEqual(r.returncode,0);self.assertEqual(f.read_bytes(),b'keep')
    def test_assembly_refuses_missing_ledger(self):
        with tempfile.TemporaryDirectory() as d:
            args=['--frames',d,'--voice','none','--bed','none','--subtitles','none','--output',str(Path(d)/'out.mp4')]
            r=subprocess.run([sys.executable,str(ROOT/'assemble.py'),*args],capture_output=True,text=True)
            self.assertNotEqual(r.returncode,0);self.assertFalse((Path(d)/'out.mp4').exists())
if __name__=='__main__':unittest.main()
