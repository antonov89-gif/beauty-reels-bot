"""Original local Kokoro ONNX synthesis and faster-whisper word timestamps; no downloads."""
import hashlib, json, os, re, tempfile, wave
from pathlib import Path
MODEL_SHA='fbae9257e1e05ffc727e951ef9b9c98418e6d79f1c9b6b13bd59f5c9028a1478'
VOICE_SHA='d583ccff3cdca2f7fae535cb998ac07e9fcb90f09737b9a41fa2734ec44a8f0b'
WHISPER={'model.bin':'ca732cb1379efc49417d028465f543d83a39de2c61f3027678de103dc404ce73','config.json':'b55496ac7940a7ae47d2c01eab40edfd8701feec1229d9cce3b40014383fb828','tokenizer.json':'27fc476bfe7f17299480be2273fc0608e4d5a99aba2ab5dec5374b4482d1a566','preprocessor_config.json':'9b5cd03a36fbb8a627c64d98a5b5b126ead95a77720723944487311f0110b666','vocabulary.json':'5ad28279db5e546349708b9a74736e2c018737ac5a600f1048f1f26c99b85b47'}
def digest(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()
def check(path,expected):
    if not Path(path).is_file() or digest(path)!=expected: raise ValueError('model or config checksum mismatch: '+Path(path).name)
def synthesize(text,model,voice,out):
    import numpy as np
    from kokoro_onnx import Kokoro
    if not text.strip(): raise ValueError('script empty')
    check(model,MODEL_SHA);check(voice,VOICE_SHA)
    out=Path(out)
    if out.exists() or out.is_symlink(): raise ValueError('voice output already exists')
    style=np.fromfile(voice,dtype='<f4')
    if style.size!=510*256: raise ValueError('unexpected voice tensor size')
    with tempfile.TemporaryDirectory(prefix='v92-voice-') as d:
        v=Path(d)/'voices.npz';np.savez(v,af_heart=style.reshape(510,1,256))
        engine=Kokoro(str(model),str(v)); samples,rate=engine.create(text,voice='af_heart',speed=1.0,lang='en-us')
    with out.open('xb') as f, wave.open(f,'wb') as w:
        w.setnchannels(1);w.setsampwidth(2);w.setframerate(rate);w.writeframes((np.clip(samples,-1,1)*32767).astype('<i2').tobytes())
    return {'sha256':digest(out),'seconds':len(samples)/rate,'rate':rate,'voice':'Kokoro af_heart, English, AI synthesized'}
def srt_time(sec):
    ms=round(sec*1000);return f'{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02},{ms%1000:03}'
def transcribe(wav,model_dir,srt,expected):
    from faster_whisper import WhisperModel
    model_dir=Path(model_dir)
    for name,sha in WHISPER.items(): check(model_dir/name,sha)
    target=Path(srt)
    if target.exists() or target.is_symlink(): raise ValueError('subtitle output already exists')
    os.environ['HF_HUB_OFFLINE']='1'
    model=WhisperModel(str(model_dir),device='cpu',compute_type='int8',local_files_only=True,cpu_threads=4)
    segments,info=model.transcribe(str(wav),language='en',beam_size=5,word_timestamps=True)
    words=[]
    for s in segments:
        for w in (s.words or []):
            if w.end>w.start and w.word.strip(): words.append({'start':w.start,'end':w.end,'word':w.word.strip()})
    def tokens(x):return re.findall(r"[a-z0-9']+",x.lower())
    from difflib import SequenceMatcher
    ratio=SequenceMatcher(None,tokens(expected),tokens(' '.join(w['word'] for w in words))).ratio()
    if not words or ratio<.85: raise ValueError('Whisper transcription differs from script; human correction required')
    content='\n'.join(f'{i}\n{srt_time(w["start"])} --> {srt_time(w["end"])}\n{w["word"]}\n' for i,w in enumerate(words,1))
    with target.open('x',encoding='utf8') as f:f.write(content)
    return {'word_count':len(words),'script_match_ratio':round(ratio,3),'sha256':digest(target),'note':'automatic Whisper timestamps; manual alignment and legibility review still required'}

def make_music(seconds,out):
    """Original quiet procedural underscore, released CC0; no third-party recording."""
    import numpy as np
    out=Path(out)
    if out.exists() or out.is_symlink(): raise ValueError('music output already exists')
    rate=24000;t=np.arange(round(seconds*rate),dtype=np.float32)/rate
    notes=(110.0,130.81,164.81,196.0);music=np.zeros(len(t),dtype=np.float32)
    for hz in notes:
        ph=(t*hz)%1;music+=(2*np.abs(2*ph-1)-1)*.025
    fade=np.minimum(1,np.minimum(t/.5,(seconds-t)/.7)).clip(0,1)
    with out.open('xb') as f, wave.open(f,'wb') as w:
        w.setnchannels(1);w.setsampwidth(2);w.setframerate(rate);w.writeframes((music*fade*32767).astype('<i2').tobytes())
    return {'sha256':digest(out),'license':'CC0 1.0; original procedural underscore'}
