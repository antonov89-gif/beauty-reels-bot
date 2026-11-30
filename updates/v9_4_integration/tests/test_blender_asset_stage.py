import json,struct,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import blender_asset_stage as b
import scene_director as d

def glb(doc):
 j=json.dumps(doc).encode();j+=b' '*((-len(j))%4)
 return struct.pack('<4sIIII',b'glTF',2,20+len(j),len(j),0x4E4F534A)+j
class AssetTests(unittest.TestCase):
 def test_valid_and_external_uri_refusal(self):
  with tempfile.TemporaryDirectory() as tmp:
   p=Path(tmp)/'asset.glb';p.write_bytes(glb({'asset':{'version':'2.0'},'buffers':[]}));self.assertIn('asset',b.validate_glb(p))
   p.write_bytes(glb({'asset':{'version':'2.0'},'images':[{'uri':'https://example.invalid/p.png'}]}))
   with self.assertRaisesRegex(ValueError,'external'):b.validate_glb(p)
 def test_missing_plan_does_not_execute(self):
  with tempfile.TemporaryDirectory() as tmp:
   with self.assertRaises(ValueError):b.run(Path(tmp),{'stages':{}},lambda:None,'scene','/bin/true','/bin/true','/bin/true')
 def test_real_asset_preset_is_selectable_but_unknown_properties_block(self):
  s={'id':'fox','kind':'character','start_frame':0,'end_frame':12,'preset':'trusted_glb','assets':[{'format':'glb','reference':'assets/Fox.glb','sha256':'a'*64}],'animation':[{'action':'Walk'}]}
  p={'schema':'v94-scenes/1','fps':12,'width':160,'height':284,'scenes':[s]}
  r=d.compile_plan(p)['scenes'][0];self.assertEqual(r['selected_engine'],'blender');self.assertEqual(r['blockers'],[])
  s['lighting']=[{'type':'area'}];self.assertIn('lighting_not_mapped_to_renderer',d.compile_plan(p)['scenes'][0]['blockers'])
if __name__=='__main__':unittest.main()
