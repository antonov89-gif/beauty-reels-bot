#!/usr/bin/env python3
"""Offline CPU 3D motion study, using an externally supplied English voiceover.
No music or network; writes a local MP4 and subtitle file, never publishes.
"""
import math,random,subprocess,wave
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw,ImageFont,ImageFilter
import imageio_ffmpeg

W,H,FPS=720,1280,24
DURATION=15.2
OUT=Path('deliverables');OUT.mkdir(exist_ok=True)
VOICE=OUT/'shorts-voiceover.wav'
if not VOICE.is_file():raise SystemExit('Voiceover missing')
BOLD='/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
REG='/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'
fonts={n:ImageFont.truetype(BOLD,n) for n in (18,23,30,36,46,58,72)}
small=ImageFont.truetype(REG,18)
rng=random.Random(4828)
stars=[(rng.randrange(W),rng.randrange(H),rng.random(),rng.choice([1,1,2])) for _ in range(130)]
# Closed triangulated parametric sphere, shaded in 3D and projected with a moving camera.
vertices=[]
for i in range(17):
 theta=math.pi*i/16
 for j in range(32):
  phi=math.tau*j/32
  vertices.append((math.sin(theta)*math.cos(phi),math.cos(theta),math.sin(theta)*math.sin(phi)))
tri=[]
for i in range(16):
 for j in range(32):
  a=i*32+j;b=i*32+(j+1)%32;c=(i+1)*32+j;d=(i+1)*32+(j+1)%32
  if i:tri.append((a,b,c))
  if i<15:tri.append((b,d,c))
v=np.array(vertices);tri=np.array(tri)
light=np.array([-0.5,0.7,-1.0]);light/=np.linalg.norm(light)
subs=[(0.0,2.61,'BEYOND THE HORIZON,','AN IDEA TAKES SHAPE.'),(2.99,5.86,'LIGHT BECOMES MOTION,','AND MOTION BECOMES A STORY.'),(6.29,8.70,'IN EVERY FRAME,','TECHNOLOGY AND IMAGINATION'),(8.70,10.65,'WORK TOGETHER TO TURN','A SPARK OF CURIOSITY'),(10.65,12.70,'INTO SOMETHING','WORTH SHARING.')]
def stamp(t):
 ms=round(t*1000);return f'{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02},{ms%1000:03}'
(OUT/'shorts-captions.srt').write_text('\n\n'.join(f'{i}\n{stamp(a)} --> {stamp(b)}\n{x}\n{y}' for i,(a,b,x,y) in enumerate(subs,1))+'\n')
# Procedural sound design: subtle filtered noise swells and short impacts, no music.
sr=48000;n=int(sr*DURATION);audio=np.zeros(n,dtype=np.float64);gen=np.random.default_rng(823)
for at in (0.15,2.55,5.05,8.12,10.25,13.2):
 length=int(.48*sr);tt=np.arange(length)/sr;noise=gen.standard_normal(length);sm=np.convolve(noise,np.ones(31)/31,mode='same');en=np.sin(np.pi*np.minimum(tt/.48,1))**2
 start=int(at*sr);audio[start:start+length]+=sm*en*.075
for at in (.1,2.5,5,8.1,10.2,13.2):
 length=int(.20*sr);tt=np.arange(length)/sr;start=int(at*sr);audio[start:start+length]+=np.sin(2*np.pi*(95*tt-160*tt*tt))*np.exp(-tt*22)*.09
with wave.open(str(OUT/'shorts-sfx.wav'),'wb') as f:
 f.setnchannels(1);f.setsampwidth(2);f.setframerate(sr);f.writeframes((np.clip(audio,-1,1)*32767).astype('<i2').tobytes())
ff=imageio_ffmpeg.get_ffmpeg_exe();tmp=OUT/'shorts-silent.mp4'
cmd=[ff,'-y','-loglevel','error','-f','rawvideo','-pix_fmt','rgb24','-s',f'{W}x{H}','-r',str(FPS),'-i','-','-an','-c:v','libx264','-preset','veryfast','-crf','18','-pix_fmt','yuv420p',str(tmp)]
p=subprocess.Popen(cmd,stdin=subprocess.PIPE)
for frame in range(round(DURATION*FPS)):
 t=frame/FPS
 # Gradient background with evolving light and vignette.
 yy,xx=np.mgrid[0:H,0:W]; glow=np.exp(-(((xx-(340+90*math.sin(t*.34)))/350)**2+((yy-570)/450)**2)*1.7)
 bg=np.empty((H,W,3),np.uint8);bg[:,:,0]=(5+10*glow).astype('uint8');bg[:,:,1]=(9+24*glow).astype('uint8');bg[:,:,2]=(23+42*glow).astype('uint8')
 im=Image.fromarray(bg);draw=ImageDraw.Draw(im,'RGBA')
 for x,y,phase,r in stars:
  a=int(55+65*(.5+.5*math.sin(t*1.3+phase*9)));draw.ellipse((x-r,y-r,x+r,y+r),fill=(180,220,255,a))
 # Camera orbit, pitch and gentle push-in.
 yaw=t*.36;pitch=.24*math.sin(t*.29)+.2
 ry=np.array([[math.cos(yaw),0,math.sin(yaw)],[0,1,0],[-math.sin(yaw),0,math.cos(yaw)]])
 rx=np.array([[1,0,0],[0,math.cos(pitch),-math.sin(pitch)],[0,math.sin(pitch),math.cos(pitch)]])
 q=v@ry.T@rx.T;scale=1+.08*math.sin(t*.44);q*=scale
 z=q[:,2]+3.7;xp=W/2+q[:,0]/z*775;yp=570-q[:,1]/z*775
 faces=q[tri];norm=np.cross(faces[:,1]-faces[:,0],faces[:,2]-faces[:,0]);norm/=np.maximum(np.linalg.norm(norm,axis=1)[:,None],1e-8)
 depths=faces[:,:,2].mean(axis=1);order=np.argsort(depths)[::-1]
 for k in order:
  nrm=norm[k];lum=max(0,float(nrm@light));rim=(1-abs(nrm[2]))**2; shade=.18+.62*lum+.27*rim
  color=(int(min(255,22+shade*50)),int(min(255,72+shade*125)),int(min(255,115+shade*135)),255)
  ids=tri[k];poly=[(float(xp[i]),float(yp[i])) for i in ids];draw.polygon(poly,fill=color);draw.line(poly+[poly[0]],fill=(110,210,245,52),width=1)
 # 3D orbit arcs move across the object.
 for ring in range(3):
  points=[]
  for j in range(121):
   a=math.tau*j/120+t*(.20+ring*.04);p3=np.array([math.cos(a)*1.48,math.sin(a)*1.48,0.0]);tilt=.9+ring*.43
   p3=np.array([p3[0],p3[1]*math.cos(tilt),p3[1]*math.sin(tilt)])@ry.T@rx.T
   points.append((W/2+p3[0]/(p3[2]+3.7)*775,570-p3[1]/(p3[2]+3.7)*775))
  draw.line(points,fill=(121,226,252,100 if ring else 175),width=2)
  idx=int((t*13+ring*40)%120);x,y=points[idx];draw.ellipse((x-5,y-5,x+5,y+5),fill=(210,250,255,255))
 draw.text((44,55),'THE CREATIVE SIGNAL',font=fonts[18],fill=(150,225,240,255),stroke_width=0)
 draw.line((44,89,676,89),fill=(130,201,220,100),width=1)
 draw.text((44,106),'IDEA',font=fonts[58],fill=(245,251,255,255));draw.text((44,171),'IN MOTION',font=fonts[46],fill=(104,216,235,255))
 draw.text((44,240),'A DIGITAL MOTION STUDY',font=small,fill=(171,194,212,220))
 draw.text((44,895),'01  /  IMAGINATION × TECHNOLOGY',font=fonts[18],fill=(105,207,225,245))
 for a,b,x,y in subs:
  if a<=t<b:
   draw.rounded_rectangle((28,946,692,1084),radius=8,fill=(4,12,24,220),outline=(75,150,174,150),width=1)
   for k,line in enumerate((x,y)):
    font=fonts[30] if draw.textlength(line,font=fonts[30])<620 else fonts[23]
    draw.text((W/2,970+k*48),line,font=font,anchor='mt',fill=(248,252,255,255))
   break
 if t>=13.2:
  draw.rounded_rectangle((90,940,630,1080),radius=12,fill=(6,20,34,235),outline=(113,223,238,210),width=2)
  draw.text((W/2,966),'MAKE IT MEAN SOMETHING',font=fonts[30],anchor='mt',fill=(245,253,255,255))
  draw.text((W/2,1024),'CREATED WITH AI',font=fonts[18],anchor='mt',fill=(105,213,228,255))
 draw.line((44,1165,676,1165),fill=(120,192,211,80),width=2);draw.line((44,1165,44+632*min(t/DURATION,1),1165),fill=(124,228,241,230),width=3)
 draw.text((44,1180),'MOTION STUDY  /  AI-GENERATED',font=small,fill=(160,185,202,220))
 p.stdin.write(im.tobytes())
p.stdin.close()
if p.wait():raise SystemExit('render failed')
subprocess.run([ff,'-y','-loglevel','error','-i',str(tmp),'-i',str(VOICE),'-i',str(OUT/'shorts-sfx.wav'),'-filter_complex','[1:a]volume=1.0,apad=pad_dur=2[voice];[2:a]volume=0.7[sfx];[voice][sfx]amix=inputs=2:duration=longest:normalize=0,alimiter=limit=0.92[a]','-map','0:v','-map','[a]','-t',str(DURATION),'-c:v','copy','-c:a','aac','-b:a','192k','-movflags','+faststart',str(OUT/'creative-signal-short.mp4')],check=True)
tmp.unlink()
print('render_complete='+str(OUT/'creative-signal-short.mp4'))
