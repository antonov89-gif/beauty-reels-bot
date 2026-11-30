import hashlib,json,sys,tempfile,unittest,wave
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import scene_audio as a
class SceneAudioTests(unittest.TestCase):
 def test_subtitle_timing(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'words.srt';p.write_text('1\n00:00:00,000 --> 00:00:00,500\nHello\n\n2\n00:00:00,500 --> 00:00:01,000\nworld\n')
   self.assertEqual(a.validate_subtitles(p,1),2)
   p.write_text('1\n00:00:00,000 --> 00:00:02,000\nHello\n')
   with self.assertRaises(ValueError):a.validate_subtitles(p,1)
 def test_preflight_requires_valid_timed_artifacts(self):
  with tempfile.TemporaryDirectory() as d:
   job=Path(d);voice=job/'voice.wav'
   with wave.open(str(voice),'wb') as w:w.setnchannels(1);w.setsampwidth(2);w.setframerate(8000);w.writeframes(b'\0\0'*8000)
   captions=job/'whisper.srt';captions.write_text('1\n00:00:00,000 --> 00:00:00,800\nHello\n')
   def entry(p):return {'artifact':p.name,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()}
   state={'stages':{'voice':entry(voice),'whisper':entry(captions)}};plan={'audio_blockers':[],'audio_requirements':{'voice':{'stage':'voice'},'subtitles':{'stage':'whisper'}},'total_frames':24,'fps':24}
   self.assertEqual(a.preflight(job,state,plan)[5],1)
   state['stages']['subtitles']=state['stages'].pop('whisper');plan['audio_requirements']['subtitles']={'stage':'subtitles'}
   self.assertEqual(a.preflight(job,state,plan)[5],1)
   voice.write_bytes(b'changed')
   with self.assertRaisesRegex(ValueError,'changed'):a.preflight(job,state,plan)
 def test_unknown_requirements_block(self):
  with self.assertRaises(ValueError):a.preflight(Path('/tmp'),{'stages':{}},{'audio_blockers':['unknown']})
if __name__=='__main__':unittest.main()
