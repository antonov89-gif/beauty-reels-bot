import runpy,unittest
from pathlib import Path
m=runpy.run_path(str(Path(__file__).resolve().parents[1]/'scripts/codespace-model-production-benchmark.py'))
class Tests(unittest.TestCase):
 def test_correct(self):
  code='''def schedule(durations, overlap, fps):
 starts=[]
 end=0
 for x in durations:
  if starts: end-=overlap
  starts.append(end)
  end+=x
 return {'starts':starts,'total_frames':end,'seconds':end/fps}
'''
  self.assertEqual(m['check'](code),(7,'ok'))
 def test_forbidden(self):self.assertEqual(m['check']('import os\ndef schedule(a,b,c): return {}')[1],'rejected_or_error')
 def test_edl_and_captions(self):
  edl=[{'id':i+1,'start':i*36,'duration':48,'end':i*36+47} for i in range(3)]
  d={'code':'','edl':edl,'captions':[{'start':0,'end':59,'text':'A'},{'start':60,'end':119,'text':'B'}],'security':['anonymous_gateway','explicit_free_model','live_zero_price']}
  r=m['evaluate']('x',d);self.assertTrue(r['edl_correct']);self.assertTrue(r['captions_correct']);self.assertTrue(r['security_correct'])
if __name__=='__main__':unittest.main()
