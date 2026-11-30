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
OUT=Path('deliverables/creative-signal-v2');OUT.mkdir(parents=True,exist_ok=True)
VOICE=Path('deliverables/shorts-voiceover.wav')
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
 # Edited camera shots: orbital macro, architectural reveal, energetic network,
 # and a quiet hero outro. Everything is still one continuous audio track.
 beats=[0.0,2.99,6.29,10.65,13.2]
 scene=max(i for i,x in enumerate(beats) if t>=x)
 local=t-beats[scene]
 camera_zoom=[1.13,.90,1.08,.93,1.00][scene]+.06*math.sin(local*.9)
 # Gradient background with evolving light and vignette.
 yy,xx=np.mgrid[0:H,0:W]; glow=np.exp(-(((xx-(340+90*math.sin(t*.34)))/350)**2+((yy-570)/450)**2)*1.7)
 bg=np.empty((H,W,3),np.uint8);bg[:,:,0]=(5+10*glow).astype('uint8');bg[:,:,1]=(9+24*glow).astype('uint8');bg[:,:,2]=(23+42*glow).astype('uint8')
 im=Image.fromarray(bg);draw=ImageDraw.Draw(im,'RGBA')
 for x,y,phase,r in stars:
  a=int(55+65*(.5+.5*math.sin(t*1.3+phase*9)));draw.ellipse((x-r,y-r,x+r,y+r),fill=(180,220,255,a))
 # Camera orbit, pitch and gentle push-in.
 yaw=t*.6+scene*.9;pitch=.25*math.sin(t*.49)+[.25,-.15,.38,.08,.12][scene]
 ry=np.array([[math.cos(yaw),0,math.sin(yaw)],[0,1,0],[-math.sin(yaw),0,math.cos(yaw)]])
 rx=np.array([[1,0,0],[0,math.cos(pitch),-math.sin(pitch)],[0,math.sin(pitch),math.cos(pitch)]])
 q=v.copy()
 if scene==1:
  # Sculptural multi-lobed deformation, retaining the mesh topology.
  q[:,0]*=1+.18*np.cos(q[:,1]*9+t*.8);q[:,2]*=1+.18*np.cos(q[:,1]*9+t*.8)
 elif scene==2:
  # Breathing crystalline form with moving radial displacement.
  radius=1+.20*np.sin(np.arctan2(q[:,2],q[:,0])*5+q[:,1]*4-t*2)
  q*=radius[:,None]
 elif scene==3:
  q[:,1]*=.73;q[:,0]*=1.15
 q=q@ry.T@rx.T;scale=camera_zoom;q*=scale
 z=q[:,2]+3.7;xp=W/2+q[:,0]/z*775;yp=570-q[:,1]/z*775
 faces=q[tri];norm=np.cross(faces[:,1]-faces[:,0],faces[:,2]-faces[:,0]);norm/=np.maximum(np.linalg.norm(norm,axis=1)[:,None],1e-8)
 depths=faces[:,:,2].mean(axis=1);order=np.argsort(depths)[::-1]
 for k in order:
  nrm=norm[k];lum=max(0,float(nrm@light));rim=(1-abs(nrm[2]))**2; shade=.13+.67*lum+.30*rim
  facet=.86+.14*math.sin(float(k)*3.7)
  palettes=[(32,85,155),(80,52,150),(18,116,151),(110,65,120),(32,85,155)]
  rr,gg,bb=palettes[scene]
  color=(int(min(255,rr+shade*80*facet)),int(min(255,gg+shade*125*facet)),int(min(255,bb+shade*100*facet)),255)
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
 titles=[('IDEA','IN MOTION'),('LIGHT','BECOMES FORM'),('MOTION','TELLS STORIES'),('THE SPARK','BECOMES REAL'),('IDEA','IN MOTION')]
 top,bottom=titles[scene];rise=max(0,1-local*2.8)*24
 draw.text((44,106+rise),top,font=fonts[58],fill=(245,251,255,255));draw.text((44,171+rise),bottom,font=fonts[46],fill=(104,216,235,255))
 draw.text((44,240),'A DIGITAL MOTION STUDY',font=small,fill=(171,194,212,220))
 # Perspective-projected 3D shards orbit the central object.
 for shard in range(12):
  a=t*(.55+.02*shard)+shard*math.tau/12
  center=np.array([math.cos(a)*1.5,math.sin(a*1.7)*.95,math.sin(a)*1.1])@ry.T@rx.T
  zz=center[2]+3.7;cx=W/2+center[0]/zz*775;cy=570-center[1]/zz*775
  size=max(4,24/zz);tip=size*(1.4+.3*math.sin(t*3+shard))
  points=[(cx,cy-tip),(cx+size,cy),(cx,cy+tip),(cx-size,cy)]
  draw.polygon(points,fill=(100,210,238,130));draw.line(points+[points[0]],fill=(210,250,255,180),width=1)
 labels=['01  /  THE INITIAL SPARK','02  /  LIGHT AND FORM','03  /  MOTION AND STORY','04  /  CURIOSITY IN FOCUS','05  /  THE CREATIVE SIGNAL']
 draw.text((44,895),labels[scene],font=fonts[18],fill=(105,207,225,245))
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
subprocess.run([ff,'-y','-loglevel','error','-i',str(tmp),'-i',str(VOICE),'-i',str(OUT/'shorts-sfx.wav'),'-filter_complex','[1:a]volume=1.0,apad=pad_dur=2[voice];[2:a]volume=0.7[sfx];[voice][sfx]amix=inputs=2:duration=longest:normalize=0,alimiter=limit=0.92[a]','-map','0:v','-map','[a]','-t',str(DURATION),'-c:v','copy','-c:a','aac','-b:a','192k','-movflags','+faststart',str(OUT/'creative-signal-short-v2.mp4')],check=True)
tmp.unlink()
print('render_complete='+str(OUT/'creative-signal-short-v2.mp4'))
