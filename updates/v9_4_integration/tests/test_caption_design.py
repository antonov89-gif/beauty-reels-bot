import sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import caption_design as d
class CaptionsTests(unittest.TestCase):
 def test_animated_word_cues_and_injection_escaping(self):
  with tempfile.TemporaryDirectory() as tmp:
   p=Path(tmp)/'s.srt';p.write_text('1\n00:00:00,000 --> 00:00:00,500\n{\\pos(1,2)}Hello\n\n2\n00:00:00,500 --> 00:00:01,000\nWorld\n')
   s=d.convert(p,1);self.assertEqual(s.count('Dialogue:'),2);self.assertIn('\\fscx85',s);self.assertNotIn('{\\pos(1,2)}',s);self.assertIn('Hello',s)
 def test_invalid_time_refused(self):
  with tempfile.TemporaryDirectory() as tmp:
   p=Path(tmp)/'s.srt';p.write_text('1\n00:00:00,000 --> 00:00:03,000\nHello\n')
   with self.assertRaises(ValueError):d.convert(p,1)
if __name__=='__main__':unittest.main()
