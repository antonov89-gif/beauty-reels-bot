#!/usr/bin/env python3
"""Private seven-beat voice production using the existing OpenCode Voice Director.

Run in a network namespace with an empty credential environment. The input is
an encrypted envelope on stdin; only aggregate status leaves the Codespace.
"""
import base64,hashlib,hmac,importlib.util,json,os,re,subprocess,sys,tempfile,wave
from pathlib import Path
root=Path('/workspaces/.arena-lantern-film');source=Path('/home/codespace/youtube-factory/assets/catalog/voice_director.py')
expected='921cab17af0660842c7212a7f754c6e5dae55f54d1059223a73a39453be1c7ca'
def emit(k,v):print(f'{k}={v}',flush=True)
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(1048576),b''):h.update(b)
 return h.hexdigest()
def srt(t):
 n=round(t*1000);return f'{n//3600000:02}:{n//60000%60:02}:{n//1000%60:02},{n%1000:03}'
def main():
 if root.is_symlink() or not root.is_dir() or source.is_symlink() or sha(source)!=expected:raise ValueError('source_or_project_changed')
 envelope=json.loads(sys.stdin.read(50000));key=base64.b64decode(envelope['key'],validate=True);data=base64.b64decode(envelope['data'],validate=True)
 private=root/'inbox-private.pem'
 if private.is_symlink() or not private.is_file():raise ValueError('private_inbox_unavailable')
 with tempfile.TemporaryDirectory(prefix='decode-',dir=root) as temp:
  p=Path(temp);(p/'key.enc').write_bytes(key);(p/'payload.enc').write_bytes(data)
  env={'PATH':'/usr/bin:/bin','HOME':temp}
  subprocess.run(['openssl','pkeyutl','-decrypt','-inkey',str(private),'-pkeyopt','rsa_padding_mode:oaep','-pkeyopt','rsa_oaep_md:sha256','-in',str(p/'key.enc'),'-out',str(p/'key')],env=env,capture_output=True,check=True,timeout=15)
  if not hmac.compare_digest(hmac.new((p/'key').read_bytes(),data,'sha256').hexdigest(),envelope.get('mac','')):raise ValueError('encrypted_input_integrity_failure')
  r=subprocess.run(['openssl','enc','-d','-aes-256-cbc','-pbkdf2','-iter','200000','-pass','file:'+str(p/'key'),'-in',str(p/'payload.enc')],env=env,capture_output=True,check=True,timeout=15)
  plan=json.loads(r.stdout)
 beats=plan.get('beats');fps=plan.get('fps')
 if plan.get('schema')!='factory-editorial/1' or fps!=30 or plan.get('total_frames')!=990 or not isinstance(beats,list) or len(beats)!=7:raise ValueError('unexpected_editorial_plan')
 cursor=0
 for b in beats:
  if not isinstance(b,dict) or type(b.get('start_frame')) is not int or type(b.get('end_frame')) is not int or b['start_frame']!=cursor or b['end_frame']<=cursor or not isinstance(b.get('narration'),str) or not 0<len(b['narration'])<=300 or '\n' in b['narration'] or '\r' in b['narration']:raise ValueError('invalid_beat')
  cursor=b['end_frame']
 if cursor!=990:raise ValueError('invalid_timeline')
 work=None
 for i in range(1,11):
  candidate=root/f'voice-run-{i:02}'
  try:candidate.mkdir(mode=0o700);work=candidate;break
  except FileExistsError:continue
 if work is None:raise ValueError('voice_revision_limit')
 with (work/'editorial.json').open('x') as f:json.dump(plan,f,ensure_ascii=False,indent=2)
 os.chmod(work/'editorial.json',0o600)
 module_spec=importlib.util.spec_from_file_location('existing_voice_director',source);mod=importlib.util.module_from_spec(module_spec);module_spec.loader.exec_module(mod)
 model_hashes={'model':sha(mod.KOKORO_MODEL),'voices':sha(mod.KOKORO_VOICES)}
 inputs=[];cues=[];durations=[];cached=0
 cache=Path('/home/codespace/youtube-factory/assets/voice_cache').resolve()
 for index,b in enumerate(beats,1):
  result=mod.synthesize(b['narration'],provider='kokoro',voice='af_bella',prefer_free=True,enable_elevenlabs_spend=False)
  if result.get('provider')!='kokoro':raise ValueError('unexpected_voice_provider')
  audio=Path(result['path'])
  if audio.is_symlink() or not audio.is_file() or not audio.resolve().is_relative_to(cache):raise ValueError('unsafe_voice_artifact')
  with wave.open(str(audio),'rb') as w:
   if w.getnframes()<1 or w.getframerate()<1:raise ValueError('empty_voice_clip')
   duration=w.getnframes()/w.getframerate()
  emit('beat_'+str(index)+'_seconds',round(duration,3));emit('beat_'+str(index)+'_budget',round((b['end_frame']-b['start_frame'])/fps,3))
  start=b['start_frame']/fps;inputs.append(audio.resolve());durations.append(duration);cached+=bool(result.get('cached'));cues.append((start,start+duration,b['narration']))
 if any(duration>(beat['end_frame']-beat['start_frame'])/fps-.05 for duration,beat in zip(durations,beats)):raise ValueError('voice_exceeds_beat')
 ffmpeg='/usr/bin/ffmpeg'
 if not Path(ffmpeg).is_file():raise ValueError('ffmpeg_unavailable')
 cmd=[ffmpeg,'-v','error','-nostdin','-n']
 for file in inputs:cmd+=['-i',str(file)]
 filters=[];labels=[]
 for i,b in enumerate(beats):
  label='v'+str(i);delay=round(1000*b['start_frame']/fps);filters.append(f'[{i}:a]aresample=48000,adelay={delay}:all=1,apad[{label}]');labels.append('['+label+']')
 filters.append(''.join(labels)+f'amix=inputs={len(labels)}:duration=longest:normalize=0,alimiter=limit=0.95[m]')
 wav=work/'voice.wav';cmd+=['-filter_complex',';'.join(filters),'-map','[m]','-t','33','-ar','48000','-ac','1','-c:a','pcm_s16le',str(wav)]
 subprocess.run(cmd,capture_output=True,stdin=subprocess.DEVNULL,timeout=180,check=True)
 with wave.open(str(wav),'rb') as w:
  if abs(w.getnframes()/w.getframerate()-33)>0.02:raise ValueError('voice_mix_duration_mismatch')
 with (work/'subtitles.srt').open('x',encoding='utf8') as f:
  for i,(a,z,text) in enumerate(cues,1):f.write(f'{i}\n{srt(a)} --> {srt(z)}\n{text}\n\n')
 if sha(mod.KOKORO_MODEL)!=model_hashes['model'] or sha(mod.KOKORO_VOICES)!=model_hashes['voices']:raise ValueError('voice_model_changed')
 report={'source_sha256':expected,'model_sha256':model_hashes,'provider':'kokoro','voice':'af_bella','clips':len(inputs),'cached_clips':cached,'clip_durations':durations,'wav_sha256':sha(wav),'srt_sha256':sha(work/'subtitles.srt'),'duration_seconds':33,'subtitle_scope':'script phrases aligned to actual individual clip lengths; no Whisper or word alignment','listening_review':'NOT_REVIEWED'}
 with (work/'voice_report.json').open('x') as f:json.dump(report,f,indent=2)
 emit('voice_status','CREATED');emit('voice_run',work.name);emit('provider','kokoro');emit('clips',len(inputs));emit('duration_seconds',33);emit('cached_clips',cached);emit('subtitle_cues',len(cues));emit('listening_review','NOT_REVIEWED')
if __name__=='__main__':
 try:main()
 except Exception as e:
  emit('voice_status','BLOCKED');emit('failure_category',re.sub('[^A-Za-z0-9_]','_',str(e))[:80] if isinstance(e,ValueError) else type(e).__name__)
  if isinstance(e,ModuleNotFoundError):emit('missing_module',re.sub('[^A-Za-z0-9_]','_',e.name or 'unknown')[:60])
  sys.exit(2)
