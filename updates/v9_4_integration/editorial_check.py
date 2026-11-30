"""Offline editorial contract validator. Structural checks only."""
import json, re, sys
from pathlib import Path

def validate(doc):
    errors, warnings = [], []
    if not isinstance(doc, dict):
        return {'errors':['expected object'], 'warnings':[], 'status':'FAIL'}
    fps, frames, beats = doc.get('fps'), doc.get('total_frames'), doc.get('beats')
    if doc.get('schema') != 'factory-editorial/1': errors.append('invalid schema')
    if doc.get('language') != 'en-US': errors.append('expected en-US')
    if type(fps) is not int or not 1 <= fps <= 60 or type(frames) is not int or frames <= 0:
        errors.append('invalid format'); fps=30; frames=0
    if not isinstance(beats,list) or not beats:
        errors.append('beats missing'); beats=[]
    if doc.get('mode') not in ('fiction','factual'): errors.append('invalid mode')
    claims=doc.get('claims',{})
    if not isinstance(claims,dict): errors.append('invalid claims'); claims={}
    previous=0; ids=set(); words=0; summaries=[]
    for i,b in enumerate(beats):
        if not isinstance(b,dict): errors.append(f'beat {i}: invalid object'); continue
        sid=b.get('id'); label=f'beat {i+1}'
        if not isinstance(sid,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,64}',sid) or sid in ids: errors.append(label+': invalid or duplicate id')
        else: ids.add(sid)
        a,z=b.get('start_frame'),b.get('end_frame')
        if type(a) is not int or type(z) is not int or a != previous or z<=a or z>frames:
            errors.append(label+': invalid contiguous frame range'); duration=0
        else: previous=z; duration=(z-a)/fps
        for k in ('purpose','visual','camera','audio'):
            if not isinstance(b.get(k),str) or not b[k].strip(): errors.append(label+': missing '+k)
        voice=b.get('narration')
        if not isinstance(voice,str): errors.append(label+': invalid narration'); voice=''
        n=len(re.findall(r"\b[\w]+(?:['’][\w]+)*\b",voice)); words+=n
        if n>duration*165/60: warnings.append(label+': draft speech exceeds estimated 165 wpm budget')
        refs=b.get('claim_ids',[])
        if not isinstance(refs,list) or any(not isinstance(x,str) or x not in claims for x in refs): errors.append(label+': invalid claim references')
        elif doc.get('mode')=='factual' and voice and not refs: warnings.append(label+': review narration for uncited factual claims')
        summaries.append({'id':sid,'seconds':round(duration,3),'words':n})
    if previous!=frames: errors.append('timeline does not end at total_frames')
    if beats and isinstance(beats[0],dict):
        if beats[0].get('purpose')!='hook': errors.append('first beat must be hook')
        if type(beats[0].get('end_frame')) is int and beats[0]['end_frame']>3*fps: warnings.append('hook beat exceeds 3 seconds; check opening promise')
    if beats and isinstance(beats[-1],dict) and beats[-1].get('purpose')!='payoff': errors.append('final beat must be payoff')
    for k,c in claims.items():
        if not isinstance(c,dict) or not isinstance(c.get('claim'),str) or not isinstance(c.get('sources'),list): errors.append('invalid claim '+k); continue
        urls=c['sources']
        if any(not isinstance(u,str) or not u.startswith('https://') for u in urls): errors.append('invalid source '+k)
        elif doc.get('mode')=='factual' and len(set(urls))<2: errors.append('fewer than two distinct source URLs for '+k)
    return {'status':'FAIL' if errors else 'STRUCTURAL_PASS','errors':errors,'warnings':warnings,'words':words,'beats':summaries,'unverified':['factual accuracy and source independence','actual speech duration','retention and artistic quality','renderer compatibility']}

def main():
    try:
        p=Path(sys.argv[1]);
        if p.stat().st_size>1000000: raise ValueError('input too large')
        result=validate(json.loads(p.read_text(encoding='utf8')))
    except (OSError,ValueError,IndexError): result={'status':'FAIL','errors':['unreadable or invalid input']}
    print(json.dumps(result,indent=2)); return int(result['status']=='FAIL')
if __name__=='__main__': sys.exit(main())
