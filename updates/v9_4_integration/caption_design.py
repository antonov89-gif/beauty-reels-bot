"""Convert validated SRT word cues into fixed local ASS animated captions."""
import re,unicodedata
from scene_audio import SRT_TIME,validate_subtitles

def ass_time(groups):
 h,m,s,ms=map(int,groups);cs=round((h*3600+m*60+s+ms/1000)*100)
 return f'{cs//360000}:{cs//6000%60:02}:{cs//100%60:02}.{cs%100:02}'
def sanitize(text):
 # Reject ASS override injection while keeping the original human-readable words.
 text=unicodedata.normalize('NFC',text)
 text=''.join(c for c in text if not unicodedata.category(c).startswith('C'))
 text=text.replace('\\',' ').replace('{','(').replace('}',')')
 text=re.sub(r'<[^>]{0,32}>','',text)
 return ' '.join(text.split())[:240]
def convert(path,duration):
 validate_subtitles(path,duration)
 blocks=re.split(r'\n\s*\n',path.read_text(encoding='utf-8-sig').replace('\r\n','\n').strip())
 header='''[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
ScaledBorderAndShadow: yes
WrapStyle: 0
[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding
Style: Caption,DejaVu Sans,76,&H00FFFFFF,&H000000FF,&H00101A20,&H80000000,-1,0,0,0,100,100,0,0,1,4,2,2,78,78,250,1
[Events]
Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text
'''
 lines=[]
 for block in blocks:
  data=block.strip().splitlines();match=SRT_TIME.fullmatch(data[1].strip());txt=sanitize(' '.join(data[2:]))
  if not txt:raise ValueError('empty caption after sanitization')
  # Pop on entry; opacity fades within the cue, no untrusted overrides.
  lines.append('Dialogue: 0,'+ass_time(match.groups()[:4])+','+ass_time(match.groups()[4:])+',Caption,,0,0,0,,{\\fad(90,90)\\fscx85\\fscy85\\t(0,180,\\fscx100\\fscy100)}'+txt)
 return header+'\n'.join(lines)+'\n'
