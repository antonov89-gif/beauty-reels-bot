#!/usr/bin/env python3
"""Run original V9.2 offline speech stages, normally inside a network namespace."""
import argparse,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'v9_2_engine'))
from audio import synthesize,transcribe
p=argparse.ArgumentParser();p.add_argument('stage',choices=['voice','whisper']);p.add_argument('--text',required=True);p.add_argument('--output',required=True);p.add_argument('--model');p.add_argument('--voice');p.add_argument('--wav');p.add_argument('--whisper')
a=p.parse_args();text=Path(a.text).read_text(encoding='utf8')
if a.stage=='voice':result=synthesize(text,a.model,a.voice,a.output)
else:result=transcribe(a.wav,a.whisper,a.output,text)
print(json.dumps(result,allow_nan=False))
