#!/usr/bin/env python3
"""Generate an original small procedural RGBE environment for local HDRI testing (CC0)."""
import argparse, math
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--out',required=True);a=p.parse_args();out=Path(a.out)
if out.exists() or out.is_symlink():p.error('output already exists')
w,h=64,32
with out.open('xb') as f:
    f.write(f'#?RADIANCE\nFORMAT=32-bit_rle_rgbe\n\n-Y {h} +X {w}\n'.encode())
    for y in range(h):
        for x in range(w):
            sun=12.0 if (x-16)**2+(y-10)**2<9 else 0.0
            rgb=(.2+sun,.3+sun*.8,.6+sun*.55)
            m=max(rgb)
            if m<1e-32:f.write(b'\0\0\0\0');continue
            scale,exp=math.frexp(m);factor=scale*256/m
            f.write(bytes([min(255,int(v*factor)) for v in rgb]+[exp+128]))
