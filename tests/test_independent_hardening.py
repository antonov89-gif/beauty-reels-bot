import importlib.util, json, subprocess, tempfile, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def load(name,path):
 spec=importlib.util.spec_from_file_location(name,ROOT/path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
m=load('merge','scripts/shared-memory-three-way.py')
q=load('qc','updates/v9_4_integration/final_video_qc.py')
class MemoryTests(unittest.TestCase):
 def test_nested_boolean_not_integer(self):
  result,conflicts=m.merge({'x':{'n':1,'b':2}},{'x':{'n':True,'b':2}},{'x':{'n':1,'b':3}})
  self.assertFalse(conflicts);self.assertIs(result['x']['n'],True);self.assertEqual(result['x']['b'],3)
 def test_array_conflict_types(self):
  _,c=m.merge({'x':[0]},{'x':[True]},{'x':[1]});self.assertEqual(c,[('x',)])
 def test_nested_float_not_int(self):
  v,c=m.merge({'x':[1]},{'x':[1.0]},{'x':[1]});self.assertFalse(c);self.assertIs(type(v['x'][0]),float)
 def test_duplicate_and_nonfinite(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'input.json'
   for content in ['{"a":1,"a":2}','{"a":NaN}','{"a":1e999}','{"a":[Infinity]}']:
    with self.subTest(content=content):
     p.write_text(content)
     with self.assertRaises(ValueError):m.read(p)
 def test_conflict_no_publication(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d);paths=[]
   for i,value in enumerate([{'a':[0]},{'a':[True]},{'a':[1]}]):
    f=p/str(i);f.write_text(json.dumps(value));paths.append(str(f))
   out=p/'out';self.assertEqual(m.main(paths+[str(out)]),2);self.assertFalse(out.exists())
class QCTests(unittest.TestCase):
 def fixture(self,root,video,audio):
  src=root/'in.mp4';subprocess.run(['ffmpeg','-v','error','-y','-f','lavfi','-i',f'testsrc2=size=96x160:rate=15:duration={video}','-f','lavfi','-i',f'sine=frequency=440:sample_rate=48000:duration={audio}','-c:v','libx264','-threads','1','-pix_fmt','yuv420p','-c:a','aac',str(src)],check=True,timeout=30);return src
 def check(self,video,audio,minimum,maximum):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d);src=self.fixture(p,video,audio);before=q.sha(src);r=q.inspect(src,p/'qc',width=96,height=160,fps=15,min_duration=minimum,max_duration=maximum,samples=1,timeout=30);self.assertEqual(q.sha(src),before);return r
 def test_short_video_long_audio(self):
  r=self.check(2,31,30,45);self.assertEqual(r['technical_status'],'FAIL');self.assertIn('audio_video_duration_mismatch',r['failures']);self.assertIn('video_duration_out_of_range',r['failures'])
 def test_short_audio(self):
  r=self.check(3,1,2,4);self.assertEqual(r['technical_status'],'FAIL');self.assertIn('audio_video_duration_mismatch',r['failures'])
 def test_matching_streams(self):
  r=self.check(2,2,1,3);self.assertNotEqual(r['technical_status'],'FAIL');self.assertNotIn('audio_video_duration_mismatch',r['failures'])
if __name__=='__main__':unittest.main()
