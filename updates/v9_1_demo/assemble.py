#!/usr/bin/env python3
"""Render the local astronomy explainer: original Three.js stills + eSpeak + authored synth bed.
Requires numpy, Pillow and imageio-ffmpeg; no external APIs. Outputs are never overwritten.
"""
import argparse, json, math, subprocess, wave
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import imageio_ffmpeg

FONT='/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
REG='/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'

def wrap(draw, text, font, width):
    lines=[]; line=''
    for word in text.split():
        test=(line+' '+word).strip()
        if draw.textbbox((0,0),test,font=font)[2] > width and line: lines.append(line); line=word
        else: line=test
    if line: lines.append(line)
    return lines

def clock(t):
    ms=round(t*1000); return f'{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02},{ms%1000:03}'

def execute(cmd): subprocess.run(cmd,check=True,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,timeout=600)

def main():
    p=argparse.ArgumentParser(); p.add_argument('--scenes',required=True); p.add_argument('--visuals',required=True); p.add_argument('--voices',required=True); p.add_argument('--out',required=True); a=p.parse_args()
    out=Path(a.out).absolute()
    if out.exists() or out.is_symlink(): p.error('output directory must be new')
    out.mkdir(parents=False)
    scenes=json.loads(Path(a.scenes).read_text()); visual=Path(a.visuals); voices=Path(a.voices); ff=imageio_ffmpeg.get_ffmpeg_exe()
    durations=[]; voice_chunks=[]; rate=22050
    for i,scene in enumerate(scenes):
        img=Image.open(visual/f'scene{i}.png').convert('RGB'); draw=ImageDraw.Draw(img,'RGBA')
        title=ImageFont.truetype(FONT,64); sub=ImageFont.truetype(FONT,40); mini=ImageFont.truetype(REG,25)
        draw.rounded_rectangle((65,80,1015,165),radius=18,fill=(12,22,42,210))
        draw.text((90,105),'NIGHT SCIENCE   /   01',font=mini,fill=(161,217,229,255))
        y=220
        for line in wrap(draw,scene['title'],title,900): draw.text((80,y),line,font=title,fill=(245,245,242,255),stroke_width=1,stroke_fill=(0,0,0,255)); y+=80
        draw.rectangle((80,y+15,220,y+21),fill=(255,192,107,255))
        lines=wrap(draw,scene['text'],sub,880); height=len(lines)*60+56; top=1570-height
        draw.rounded_rectangle((65,top,1015,1575),radius=22,fill=(5,11,25,225))
        for j,line in enumerate(lines): draw.text((95,top+24+j*60),line,font=sub,fill=(251,250,243,255))
        draw.text((80,1805),'AI VOICE  •  THREE.JS VISUALS',font=mini,fill=(172,195,210,255))
        scene_file=out/f'scene{i}.png'; img.save(scene_file)
        with wave.open(str(voices/f'voice{i}.wav'),'rb') as w:
            if (w.getnchannels(),w.getsampwidth(),w.getframerate())!=(1,2,rate): raise ValueError('unexpected eSpeak WAV format')
            samples=np.frombuffer(w.readframes(w.getnframes()),dtype='<i2').astype(np.float32)/32768
        frames=math.ceil(len(samples)/rate*30); samples=np.pad(samples,(0,round(frames*rate/30)-len(samples)))
        voice_chunks.append(samples); duration=frames/30; durations.append(duration)
        target=out/f'clip{i}.mp4'
        # Genuine Three-rendered 3D still, with 2D camera push applied by FFmpeg.
        zoom="min(zoom+0.00025,1.08)" if i%2==0 else "max(1.08-on*0.00025,1.0)"
        execute([ff,'-hide_banner','-loglevel','error','-n','-loop','1','-framerate','30','-i',str(scene_file),'-vf',f"zoompan=z='{zoom}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s=1080x1920:fps=30,eq=contrast=1.02:saturation=1.03",'-frames:v',str(frames),'-c:v','libx264','-preset','ultrafast','-crf','20','-pix_fmt','yuv420p','-an',str(target)])
    voice=np.concatenate(voice_chunks); n=len(voice); t=np.arange(n,dtype=np.float32)/rate
    # Original procedural ambient composition: four triad pads + seeded filtered noise / transition whooshes.
    # This is newly generated audio, not a downloaded recording or imitation of a known track.
    chords=[[130.81,155.56,196.00],[103.83,155.56,207.65],[116.54,146.83,174.61],[98.00,146.83,196.00]]
    bed=np.zeros(n,dtype=np.float32)
    for k,notes in enumerate(chords):
        mask=((t//6).astype(np.int32)%4)==k
        for hz in notes:
            ph=(t[mask]*hz)%1.0; bed[mask]+=(2*np.abs(2*ph-1)-1)*0.012
    rng=np.random.default_rng(91); noise=rng.standard_normal(n).astype(np.float32)
    # Noise-smoothed low ambience and breath-like sweeps at cuts.
    noise=np.convolve(noise,np.ones(80,dtype=np.float32)/80,mode='same'); bed+=noise*.015
    cuts=np.cumsum([0]+durations[:-1])
    for c in cuts[1:]:
        env=np.maximum(0,1-np.abs(t-c)/0.32); bed+=noise*env*.04
    fade=np.minimum(1,np.minimum(t/1.5,(n/rate-t)/2)).clip(0,1); mixed=np.clip(voice*.65+bed*fade,-.97,.97)
    wav=out/'mix.wav'
    with wave.open(str(wav),'wb') as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate); w.writeframes((mixed*32767).astype('<i2').tobytes())
    srt=out/'captions.srt'; start=0; blocks=[]
    for i,(scene,dur) in enumerate(zip(scenes,durations)):
        blocks.append(f'{i+1}\n{clock(start)} --> {clock(start+dur)}\n{scene["text"]}\n'); start+=dur
    srt.write_text('\n'.join(blocks),encoding='utf8')
    lst=out/'concat.txt'; lst.write_text(''.join(f"file 'clip{i}.mp4'\n" for i in range(len(scenes))))
    # concat paths are local fixed names; no user-controlled shell interpolation.
    final=out/'night-science.mp4'
    execute([ff,'-hide_banner','-loglevel','error','-n','-f','concat','-safe','1','-i',str(lst),'-i',str(wav),'-i',str(srt),'-map','0:v:0','-map','1:a:0','-map','2:0','-c:v','copy','-c:a','aac','-b:a','192k','-c:s','mov_text','-movflags','+faststart','-t',str(start),str(final)])
    print(json.dumps({'video':str(final),'duration_sec':round(start,3),'resolution':'1080x1920','fps':30,'subtitles':'scene-level timed, NOT Whisper-aligned','music':'original procedural synthesis, CC0','voice':'local eSpeak NG, synthetic','reference':'none supplied; not analyzed'},indent=2))
if __name__=='__main__': main()
