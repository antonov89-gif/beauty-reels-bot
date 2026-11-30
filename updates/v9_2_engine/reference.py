"""Run pinned, unmodified simcraft Reverse Engineer Video; no substitutes."""
import json, os, subprocess, sys
from pathlib import Path
from audio import digest
PIN={'analyze.py':'b5a926df69c946b3082cbb1841593b132257c296cb297d4cb1d1850c5831a450','audio.py':'bbb62b3064f7c169ead0fe0f84eafec198bc5ade21b8c7f2b65fb1b0f02c7542','common.py':'62f792c42eeb16e3c4c72b17623dbb958df3abe38c26b145734475690a6d3f9b','compare.py':'0476a49e780c1fc49c167f82fac281870014b415910ad3ab32708fb9c8ae556c','cuts.py':'5fbfaeccd7bfdd3970e01aba02bdef8572827281bdf90162ec2d64455cec7068','motion.py':'f27de5a55303163c586bc060e247e2e345e32b178edda0c21cd46ca0294cb8e1','ocr.py':'4209b070aadc1eb14009dc467bb8f5985a4bf638c61686e00288ed765e4c7b69','sheets.py':'d86d039ff9145d75018b20124520664597d2933e1d760e8735487c381726c44f'}

def analyze(video,script,ffmpeg,out):
    script=Path(script); video=Path(video);out=Path(out)
    if not video.is_file():raise ValueError('reference video missing')
    for name,sha in PIN.items():
        f=script.parent/name
        if not f.is_file() or digest(f)!=sha:raise ValueError('original simcraft source not verified: '+name)
    if out.exists() or out.is_symlink():raise ValueError('reference output already exists')
    env=dict(os.environ,FFMPEG=str(ffmpeg))
    r=subprocess.run([sys.executable,str(script),str(video),'-o',str(out),'--no-transcript','--no-ocr'],env=env,capture_output=True,text=True,timeout=300)
    data=out/'breakdown.json'
    if r.returncode or not data.is_file():raise ValueError('original analyzer failed; check FFmpeg drawtext support')
    doc=json.loads(data.read_text());return {'status':'PASS','sha256':digest(data),'shots':len(doc.get('shots',[])),'note':'original simcraft; no OCR/transcript; human style review still required'}
