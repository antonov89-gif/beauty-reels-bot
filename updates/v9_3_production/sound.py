"""Deterministic, original CC0 ambient bed and subtle transition effects; no samples."""
import math, wave
from pathlib import Path
import numpy as np

def build(path,seconds,rate=24000):
    path=Path(path)
    if path.exists() or path.is_symlink():raise ValueError('refusing to replace sound bed')
    n=round(seconds*rate);t=np.arange(n,dtype=np.float32)/rate
    # Continuous low-level chord and slow modulation. Levels are set at mix time.
    y=np.zeros(n,dtype=np.float32)
    for hz,amp in [(110,.12),(164.81,.075),(220,.045),(329.63,.03)]:
        y+=amp*np.sin(2*math.pi*hz*t)*(.72+.28*np.sin(2*math.pi*.075*t))
    # Quiet original soft noise sweeps at cuts; deterministic and royalty-free.
    rng=np.random.default_rng(93)
    for onset in (4.3,13.8,20.8,28.2,36.7):
        start=round(onset*rate); length=round(.45*rate);end=min(start+length,n)
        if end<=start: continue
        k=np.arange(end-start,dtype=np.float32)/(length-1)
        y[start:end]+=(rng.standard_normal(end-start).astype(np.float32)*.025*np.sin(np.pi*k)**2)
    fade=np.minimum(1,np.minimum(t/1.5,(seconds-t)/1.5)).clip(0,1);y*=fade
    with path.open('xb') as f,wave.open(f,'wb') as w:
        w.setnchannels(1);w.setsampwidth(2);w.setframerate(rate);w.writeframes((np.clip(y,-1,1)*32767).astype('<i2').tobytes())
    return {'license':'CC0-1.0, original generated tones and synthetic noise','seconds':seconds}
