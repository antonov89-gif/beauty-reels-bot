import runpy,unittest
from pathlib import Path
m=runpy.run_path(str(Path(__file__).resolve().parents[1]/'scripts/codespace-expanded-benchmark.py'))
class Tests(unittest.TestCase):
 def test_good_implementation(self):
  code='''def merge_intervals(intervals):
 result = []
 for a,b in sorted(intervals,key=lambda x:x[0]):
  if result and a <= result[-1][1]: result[-1][1] = max(result[-1][1],b)
  else: result.append([a,b])
 return result'''
  self.assertEqual(m['checkcode'](code),(7,'ok'))
 def test_import_refused(self):
  self.assertEqual(m['checkcode']('import os\ndef merge_intervals(x): return []')[1],'rejected_or_error')
 def test_dunder_refused(self):
  self.assertEqual(m['checkcode']('def merge_intervals(x): return x.__class__')[1],'rejected_or_error')
 def test_infinite_loop_bounded(self):
  self.assertEqual(m['checkcode']('def merge_intervals(x):\n while True: pass')[0],0)
if __name__=='__main__':unittest.main()
