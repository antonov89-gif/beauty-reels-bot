"""Crash-safe, hash-checked frame checkpoints in an owner-controlled job folder.

Hashes detect changes, not hostile local writers. Broken or ambiguous files are
never overwritten. An interrupted render may leave unreferenced temporary files.
"""
import hashlib,json,os,re,struct,uuid,zlib
from pathlib import Path

def digest(path):
 h=hashlib.sha256()
 with Path(path).open('rb') as f:
  for b in iter(lambda:f.read(1048576),b''):h.update(b)
 return h.hexdigest()

def _safe_file(p):
 if p.is_symlink() or not p.is_file():raise ValueError('unsafe or missing frame file')

def _sync_dir(path):
 fd=os.open(path,os.O_RDONLY|os.O_DIRECTORY)
 try:os.fsync(fd)
 finally:os.close(fd)

def _json_new(path,obj):
 temp=path.parent/('marker_'+uuid.uuid4().hex+'.tmp')
 with temp.open('x',encoding='utf8') as f:
  json.dump(obj,f,sort_keys=True,separators=(',',':'),allow_nan=False);f.write('\n');f.flush();os.fsync(f.fileno())
 os.link(temp,path,follow_symlinks=False);_sync_dir(path.parent);temp.unlink()

def initialize(root,identity,width,height,total):
 root=Path(root)
 if not re.fullmatch('[0-9a-f]{64}',identity or '') or any(type(x) is not int or x<1 for x in (width,height,total)) or width>1920 or height>1920 or total>108000:raise ValueError('invalid frame contract')
 if root.is_symlink():raise ValueError('unsafe checkpoint directory')
 root.mkdir(mode=0o700,parents=False,exist_ok=True)
 contract={'schema':'v94-frame-checkpoint/1','identity':identity,'width':width,'height':height,'total':total}
 path=root/'contract.json'
 if path.is_symlink():raise ValueError('unsafe checkpoint contract')
 if path.exists():
  if not path.is_file() or json.loads(path.read_text())!=contract:raise ValueError('frame contract changed')
 else:_json_new(path,contract)
 return contract

def inspect_png(path,width,height):
 _safe_file(path); data=path.read_bytes()
 if len(data)>100_000_000 or len(data)<45 or data[:8]!=b'\x89PNG\r\n\x1a\n':raise ValueError('invalid PNG')
 pos=8;first=True;has_data=False;ended=False;chunks=[];raw_size=None;row_size=None
 while pos+12<=len(data):
  length=struct.unpack_from('>I',data,pos)[0]
  if length>100_000_000 or pos+12+length>len(data):raise ValueError('truncated PNG')
  kind=data[pos+4:pos+8];body=data[pos+8:pos+8+length];crc=struct.unpack_from('>I',data,pos+8+length)[0]
  if zlib.crc32(kind+body)&0xffffffff!=crc:raise ValueError('PNG CRC mismatch')
  if first:
   if kind!=b'IHDR' or length!=13 or struct.unpack_from('>II',body)!=(width,height):raise ValueError('PNG dimensions mismatch')
   depth,color,compression,filter_method,interlace=body[8:13]
   channels={0:1,2:3,4:2,6:4}.get(color)
   if depth not in (8,16) or not channels or compression or filter_method or interlace:raise ValueError('unsupported PNG encoding')
   row_size=1+width*channels*(depth//8);raw_size=height*row_size
   if raw_size>100_000_000:raise ValueError('PNG decoded size too large')
   first=False
  if kind==b'IDAT':has_data=True;chunks.append(body)
  pos+=12+length
  if kind==b'IEND':
   if length!=0 or not has_data or pos!=len(data):raise ValueError('invalid PNG end')
   ended=True;break
 if not ended:raise ValueError('incomplete PNG')
 try:
  decoder=zlib.decompressobj();pixels=decoder.decompress(b''.join(chunks),raw_size+1)
  if not decoder.eof or decoder.unused_data or decoder.unconsumed_tail or len(pixels)!=raw_size or any(pixels[i*row_size]>4 for i in range(height)):raise ValueError('invalid PNG pixel stream')
 except zlib.error as e:raise ValueError('invalid PNG pixel stream') from e
 return digest(path)

def paths(root,number,contract):
 if type(number) is not int or not 1<=number<=contract['total']:raise ValueError('invalid frame number')
 root=Path(root);stem='frame_'+str(number).zfill(4)
 return root/(stem+'.png'),root/(stem+'.json')

def verify(root,number,contract):
 root=Path(root);frame,marker=paths(root,number,contract)
 if frame.is_symlink() or marker.is_symlink():raise ValueError('unsafe frame checkpoint')
 if not marker.exists():
  if frame.exists():raise ValueError('untracked frame')
  return False
 _safe_file(marker);entry=json.loads(marker.read_text())
 if set(entry)!={'identity','frame','sha256','pending'} or entry['identity']!=contract['identity'] or entry['frame']!=number or not re.fullmatch('[0-9a-f]{64}',entry.get('sha256','')) or not re.fullmatch(r'pending_[0-9a-f]{32}\.png',entry.get('pending','')):raise ValueError('invalid frame marker')
 pending=root/entry['pending']
 if not frame.exists():
  # Marker was durably recorded before promotion; recover only its exact PNG.
  if inspect_png(pending,contract['width'],contract['height'])!=entry['sha256']:raise ValueError('pending frame changed')
  os.link(pending,frame,follow_symlinks=False);_sync_dir(root)
 if inspect_png(frame,contract['width'],contract['height'])!=entry['sha256']:raise ValueError('frame integrity failure')
 return True

def register(root,number,contract,pending):
 root=Path(root);pending=Path(pending);frame,marker=paths(root,number,contract)
 if pending.parent!=root or not re.fullmatch(r'pending_[0-9a-f]{32}\.png',pending.name):raise ValueError('unsafe pending frame')
 if frame.exists() or frame.is_symlink() or marker.exists() or marker.is_symlink():raise ValueError('frame already exists')
 h=inspect_png(pending,contract['width'],contract['height'])
 with pending.open('rb') as f:os.fsync(f.fileno())
 _json_new(marker,{'identity':contract['identity'],'frame':number,'sha256':h,'pending':pending.name})
 os.link(pending,frame,follow_symlinks=False);_sync_dir(root)
 # Temp is ours, and the final link plus durable marker now exist.
 pending.unlink()
 return h
