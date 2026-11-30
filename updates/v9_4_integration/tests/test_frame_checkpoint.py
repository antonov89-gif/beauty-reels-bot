import json,os,struct,sys,tempfile,unittest,zlib
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import frame_checkpoint as c

def png(width=2,height=2):
 def chunk(k,b):return struct.pack('>I',len(b))+k+b+struct.pack('>I',zlib.crc32(k+b)&0xffffffff)
 return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',width,height,8,2,0,0,0))+chunk(b'IDAT',zlib.compress((b'\0'+b'\x20\x30\x40'*width)*height))+chunk(b'IEND',b'')
class FrameCheckpointTests(unittest.TestCase):
 def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)/'frames';self.contract=c.initialize(self.root,'a'*64,2,2,4)
 def tearDown(self):self.tmp.cleanup()
 def pending(self):
  p=self.root/('pending_'+'1'*32+'.png');p.write_bytes(png());return p
 def test_valid_register_resume_and_skip(self):
  self.assertFalse(c.verify(self.root,1,self.contract));h=c.register(self.root,1,self.contract,self.pending());self.assertEqual(h,c.digest(self.root/'frame_0001.png'));self.assertTrue(c.verify(self.root,1,self.contract));self.assertFalse(c.verify(self.root,2,self.contract))
 def test_different_contract_and_changed_frame_refused(self):
  c.register(self.root,1,self.contract,self.pending())
  with self.assertRaises(ValueError):c.initialize(self.root,'b'*64,2,2,4)
  (self.root/'frame_0001.png').write_bytes(b'changed')
  with self.assertRaises(ValueError):c.verify(self.root,1,self.contract)
 def test_interruption_after_marker_recovers_by_hash(self):
  p=self.pending();marker=self.root/'frame_0001.json';marker.write_text(json.dumps({'identity':'a'*64,'frame':1,'sha256':c.digest(p),'pending':p.name}))
  self.assertTrue(c.verify(self.root,1,self.contract));self.assertEqual(c.digest(self.root/'frame_0001.png'),c.digest(p))
 def test_changed_pending_and_untracked_frame_refused(self):
  p=self.pending();(self.root/'frame_0001.json').write_text(json.dumps({'identity':'a'*64,'frame':1,'sha256':'0'*64,'pending':p.name}))
  with self.assertRaises(ValueError):c.verify(self.root,1,self.contract)
  (self.root/'frame_0002.png').write_bytes(png())
  with self.assertRaises(ValueError):c.verify(self.root,2,self.contract)
 def test_bad_png_and_symlink_refused(self):
  p=self.pending();p.write_bytes(png()[:-5])
  with self.assertRaises(ValueError):c.register(self.root,1,self.contract,p)
  p.unlink();p.symlink_to('/etc/passwd')
  with self.assertRaises(ValueError):c.register(self.root,1,self.contract,p)
 def test_crc_and_dimensions(self):
  p=self.pending();data=bytearray(p.read_bytes());data[-1]^=1;p.write_bytes(data)
  with self.assertRaises(ValueError):c.inspect_png(p,2,2)
  p.write_bytes(png())
  with self.assertRaises(ValueError):c.inspect_png(p,3,2)
if __name__=='__main__':unittest.main()
