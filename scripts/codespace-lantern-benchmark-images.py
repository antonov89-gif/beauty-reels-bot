#!/usr/bin/env python3
"""Stream only three hash-verified private benchmark frames as small JPEGs."""
import io,json,os,subprocess,sys,tarfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'updates/v9_4_integration'))
import frame_checkpoint as cp
job=Path('/workspaces/.arena-lantern-film/film-draft-v02');result=io.BytesIO()
with tarfile.open(fileobj=result,mode='w:gz') as tar:
 for scene in ('hook','river','meeting'):
  root=job/'director_scenes'/scene/'frames';contract=json.loads((root/'contract.json').read_text())
  if not cp.verify(root,1,contract):raise SystemExit('frame_missing')
  jpg=subprocess.run(['/usr/bin/ffmpeg','-v','error','-nostdin','-i',str(root/'frame_0001.png'),'-vf','scale=270:480','-frames:v','1','-q:v','7','-f','image2pipe','-vcodec','mjpeg','-'],stdin=subprocess.DEVNULL,capture_output=True,timeout=60,check=True).stdout
  if not 0<len(jpg)<25000:raise SystemExit('image_size_invalid')
  info=tarfile.TarInfo(scene+'.jpg');info.size=len(jpg);info.mode=0o600;tar.addfile(info,io.BytesIO(jpg))
if result.tell()>50000:raise SystemExit('package_too_large')
sys.stdout.buffer.write(result.getvalue())
