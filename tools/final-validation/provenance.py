"""Read-only local Git and Antigravity memory reference inventory. No cloud search.
Does not classify unavailable /mnt/agents/output as data loss. No recreation.
"""
import hashlib, json, os, re, stat, subprocess, sys, time
from pathlib import Path
os.umask(0o077)
run=sys.argv[1];assert run.isdigit();home=Path.home()
out={'mode':'read-only-local-provenance','master_context_origin':'main ChatGPT conversation, per owner',
     'kimi_source':{'repository':'antonov89-gif/youtube-content-factory','branch':'unified-content-factory-v8-review','commit':'461c1f7300d398164bba39261fe52518c14933f8'},
     'kimi_output_origin':'/mnt/agents/output belongs to Kimi cloud, not this Codespace',
     'originals_status':'unknown; not declared lost','repositories':[],'memory_references':[],'archives':[],'errors':[],'bounded':False}
deadline=time.monotonic()+75
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def git(root,*args):
    p=subprocess.run(['git','-C',str(root),*args],env={**os.environ,'GIT_OPTIONAL_LOCKS':'0','GIT_TERMINAL_PROMPT':'0'},capture_output=True,text=True,timeout=10)
    return p.returncode,p.stdout[:512*1024]
skip={'.git','node_modules','.venv','venv','.cache','__pycache__','.rustup','.cargo','nvm','.nvm','.npm','.bun','models','opencode-rollout','opencode-bootstrap-inputs','opencode-managed-inputs','opencode-file-archives','opencode-cold-inputs','opencode-cold-validation'}
repos=set();visited=0
for base in (Path('/workspaces'),home):
    for root,dirs,files in os.walk(base,followlinks=False):
        visited+=1;p=Path(root)
        if time.monotonic()>deadline or visited>30000:out['bounded']=True;break
        if '.git' in dirs or '.git' in files:repos.add(p)
        dirs[:]=[d for d in dirs if d not in skip and not (p/d).is_symlink()]
        if p==home/'.local/state':dirs[:]=[]
        for name in files:
            if re.search(r'(kimi|dragon|planet|cosm|architect|ab13833|animation.pilot|last.spark)',name,re.I) and re.search(r'\.(zip|tar|tgz|gz|xz|7z)$',name,re.I):
                q=p/name
                try:out['archives'].append({'path':str(q),'bytes':q.stat().st_size,'sha256':sha(q) if q.stat().st_size<16*1024**2 else None})
                except OSError as e:out['errors'].append({'path':str(q),'class':type(e).__name__})
for root in sorted(repos):
    row={'path':str(root)}
    try:
        code,head=git(root,'rev-parse','HEAD');row['head']=head.strip() if code==0 else None
        code,refs=git(root,'for-each-ref','--format=%(refname) %(objectname)');row['refs']=refs.splitlines()
        code,commit=git(root,'rev-parse','--verify','ab13833^{commit}');row['ab13833']=commit.strip() if code==0 else None
        code,status=git(root,'status','--porcelain=v1','--untracked-files=normal','--ignored=matching');row['working_tree']=status.splitlines();row['status_code']=code
        code,names=git(root,'ls-tree','-r','--name-only','HEAD');row['creative_name_candidates']=[s for s in names.splitlines() if re.search(r'(kimi|dragon|planet|cosm|architect|ab13833|hyperframes.pilot|last.spark)',s,re.I)]
    except Exception as e:row['error_class']=type(e).__name__
    out['repositories'].append(row)
pattern=re.compile(r'ab13833|/mnt/agents/output|architecture|cosmos|planet|dragon|архитект|планет|дракон|космич|Last.Spark|Animation.Pilot',re.I)
memory=Path('/workspaces/.arena-shared-memory');out['shared_memory_present']=memory.is_dir();count=0
if memory.is_dir():
    out['snapshots']=sorted(p.name for p in (memory/'snapshots').iterdir())
    for p in memory.rglob('*'):
        if time.monotonic()>deadline or count>=1500:out['bounded']=True;break
        if p.is_symlink() or not p.is_file() or p.suffix.lower() not in ('.md','.json','.txt','.jsonl'):continue
        if p.stat().st_size>4*1024**2:continue
        count+=1
        try:
            lines=p.read_text(errors='replace').splitlines();hits=[i+1 for i,line in enumerate(lines) if pattern.search(line)]
            if hits:out['memory_references'].append({'path':str(p),'sha256':sha(p),'line_numbers':hits,'bytes':p.stat().st_size})
        except OSError as e:out['errors'].append({'path':str(p),'class':type(e).__name__})
out['memory_files_checked']=count;out['directories_inspected']=visited
out['search_limitations']=['No search of Kimi external cloud; owner says independent search in progress','Name/reference search cannot establish authorship or complete creative project preservation','Archives are inventoried, not extracted; no assumption that reports are original media']
folder=home/'.local/state/opencode-archive-diagnostics'/run;folder.mkdir(mode=0o700,exist_ok=True)
path=folder/'report.json';path.write_text(json.dumps(out,ensure_ascii=False));path.chmod(0o600)
print(json.dumps({'status':'read-only-provenance-saved','repositories':len(out['repositories']),'memory_reference_files':len(out['memory_references']),'report_sha256':sha(path),'originals_status':'unknown-not-lost'}))
