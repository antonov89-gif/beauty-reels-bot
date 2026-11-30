"""V9.4 scene plan compiler. Planning is not execution or capability certification."""
import json,math,re
from pathlib import Path

KINDS={'character','environment','programmatic_3d','motion_graphics','typography'}
PREFERENCE={'character':['blender','threejs'],'environment':['blender','threejs'],
            'programmatic_3d':['threejs','blender'],'motion_graphics':['hyperframes','remotion'],
            'typography':['remotion','hyperframes']}
# Actual current implementations, not the native feature sets of the tools.
IMPLEMENTED={'blender':{'stylized_character','trusted_glb','lantern_forest'},'threejs':{'v92_primitive'},'hyperframes':set(),'remotion':set()}
FIELDS={'id','kind','start_frame','end_frame','characters','environment','materials','lighting','camera','animation','transition','sound','text','assets','preset'}
def _finite_frame(value):return type(value) is int and 0<=value<=108000
def _check_json(x):
 try:s=json.dumps(x,ensure_ascii=False,allow_nan=False)
 except (TypeError,ValueError):raise ValueError('scene contains invalid JSON')
 if len(s)>1000000:raise ValueError('scene plan too large')

def compile_plan(spec):
 if not isinstance(spec,dict) or set(spec)-{'schema','fps','width','height','scenes','voice','subtitles','soundtrack','effects'} or spec.get('schema')!='v94-scenes/1':raise ValueError('invalid scene schema')
 _check_json(spec);fps=spec.get('fps');w=spec.get('width');h=spec.get('height')
 if type(fps) is not int or not 1<=fps<=60 or type(w) is not int or type(h) is not int or not 16<=w<=1920 or not 16<=h<=1920 or w%2 or h%2:raise ValueError('invalid render format')
 scenes=spec.get('scenes')
 if not isinstance(scenes,list) or not 1<=len(scenes)<=100:raise ValueError('invalid scene count')
 outputs=[];previous=0;seen=set()
 for scene in scenes:
  if not isinstance(scene,dict) or set(scene)-FIELDS:raise ValueError('invalid scene fields')
  sid=scene.get('id');kind=scene.get('kind');start=scene.get('start_frame');end=scene.get('end_frame')
  if not isinstance(sid,str) or not re.fullmatch('[A-Za-z0-9_-]{1,64}',sid) or sid in seen:raise ValueError('invalid scene id')
  seen.add(sid)
  if kind not in KINDS or not _finite_frame(start) or not _finite_frame(end) or start!=previous or end<=start:raise ValueError('invalid scene timing')
  previous=end
  for key in ('characters','materials','lighting','animation','sound','text','assets'):
   if key in scene and not isinstance(scene[key],list):raise ValueError('invalid '+key)
  for key in ('environment','camera','transition'):
   if key in scene and not isinstance(scene[key],dict):raise ValueError('invalid '+key)
  for asset in scene.get('assets',[]):
   if not isinstance(asset,dict) or set(asset)-{'format','sha256','reference'} or asset.get('format') not in ('glb','gltf','fbx','hdri') or not re.fullmatch('[0-9a-f]{64}',asset.get('sha256','')) or not isinstance(asset.get('reference'),str) or not asset['reference']:raise ValueError('invalid asset declaration')
  pref=PREFERENCE[kind];preset=scene.get('preset');selected=next((x for x in pref if preset in IMPLEMENTED[x]),pref[0])
  blockers=[]
  if preset not in IMPLEMENTED[selected]:blockers.append('scene_adapter_not_implemented')
  # Only the fixed built-in Blender preset is controller-renderable today.
  if selected!='blender':blockers.append('director_dispatch_not_connected')
  is_glb=selected=='blender' and preset=='trusted_glb'
  if is_glb:
   assets=scene.get('assets',[]);animations=scene.get('animation',[])
   if len(assets)!=1 or assets[0].get('format')!='glb':blockers.append('one_trusted_glb_required')
   if animations and (len(animations)!=1 or not isinstance(animations[0],dict) or set(animations[0])!={'action'} or not isinstance(animations[0]['action'],str) or not animations[0]['action'] or len(animations[0]['action'])>80):blockers.append('animation_format_not_supported')
  elif selected=='blender' and preset=='lantern_forest':
   assets=scene.get('assets',[]);characters=scene.get('characters',[]);env=scene.get('environment',{})
   if len(assets)!=1 or assets[0].get('format')!='glb':blockers.append('one_trusted_glb_required')
   if not 1<=len(characters)<=2 or any(not isinstance(c,dict) or set(c)!={'action'} or not isinstance(c['action'],str) or not re.fullmatch('[A-Za-z0-9 _.-]{1,80}',c['action']) for c in characters):blockers.append('characters_format_not_supported')
   if set(env)!={'shot'} or env.get('shot') not in ('hook','walk','river','pause','meeting','offer','home'):blockers.append('forest_shot_not_supported')
   if env.get('shot') in ('meeting','offer','home') and len(characters)!=2:blockers.append('forest_shot_requires_two_characters')
  elif scene.get('assets'):blockers.append('asset_import_not_implemented')
  is_forest=selected=='blender' and preset=='lantern_forest'
  for field in ('characters','environment','materials','lighting','camera','animation','sound','text'):
   if scene.get(field) and not (field=='animation' and is_glb) and not (field in ('characters','environment') and is_forest):blockers.append(field+'_not_mapped_to_renderer')
  transition=scene.get('transition',{})
  if transition and transition.get('type')!='cut':blockers.append('transition_not_implemented')
  outputs.append({'id':sid,'selected_engine':selected,'alternatives':[x for x in pref if x!=selected],'start_frame':start,'end_frame':end,'preset':preset,'status':'BLOCKED' if blockers else 'ADAPTER_AVAILABLE','blockers':blockers,'specification':scene})
 audio_blockers=[]
 for key,stage in (('voice','voice'),('soundtrack','soundtrack'),('effects','effects')):
  if key in spec and spec[key]!={'stage':stage}:audio_blockers.append(key+'_unsupported')
 if 'subtitles' in spec and spec['subtitles'] not in ({'stage':'whisper'},{'stage':'subtitles'}):audio_blockers.append('subtitles_unsupported')
 if any(key in spec for key in ('voice','subtitles','soundtrack','effects')) and not (spec.get('voice')=={'stage':'voice'} and spec.get('subtitles') in ({'stage':'whisper'},{'stage':'subtitles'})):audio_blockers.append('voice_and_subtitles_required')
 return {'schema':'v94-scene-plan/1','status':'PARTIAL','fps':fps,'width':w,'height':h,'total_frames':previous,'scenes':outputs,'audio_requirements':{key:spec.get(key) for key in ('voice','subtitles','soundtrack','effects') if key in spec},'audio_blockers':audio_blockers,'assembly':'EXTERNAL_CLIPS_ONLY','note':'selection is planning; assembly accepts separately rendered clips only, not automatic dispatch or professional output'}

def load(path):
 p=Path(path)
 if p.is_symlink() or not p.is_file() or p.stat().st_size>1000000:raise ValueError('unsafe scene specification')
 return compile_plan(json.loads(p.read_text(encoding='utf8')))
