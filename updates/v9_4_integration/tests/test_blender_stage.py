import sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import blender_stage
class BlenderStageTests(unittest.TestCase):
 def test_invalid_parameters_do_not_create_output(self):
  with tempfile.TemporaryDirectory() as d:
   job=Path(d);state={'stages':{}}
   with self.assertRaises(ValueError):blender_stage.run(job,state,lambda:None,'/missing','/missing','/missing',160,284,12,12)
   self.assertFalse((job/'blender_scene').exists());self.assertEqual(state['stages'],{})
 def test_no_overwrite_unknown_directory(self):
  with tempfile.TemporaryDirectory() as d:
   job=Path(d);(job/'blender_scene').mkdir();state={'stages':{}}
   with self.assertRaises(ValueError):blender_stage.run(job,state,lambda:None,'/bin/true','/bin/true','/bin/true',160,284,12,12)
   self.assertTrue((job/'blender_scene').is_dir());self.assertEqual(state['stages'],{})
if __name__=='__main__':unittest.main()
