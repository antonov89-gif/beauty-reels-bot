#!/usr/bin/env python3
"""Bounded metadata-only search. No configuration, history, session, or secret content is printed."""
import os, re, shutil, time
from collections import Counter
home=os.path.expanduser('~'); roots=[('/workspaces','workspace'),(home,'home')]
exclude={'.git','.ssh','.gnupg','.aws','.azure','.kube','.npm','.cache','.local/share/Trash','proc','sys','dev','node_modules','.venv','venv','__pycache__'}
needles={'freellmapi':('freellmapi','free-llm-api'),'openmontage':('openmontage',),'hyperframes':('hyperframes',),'codemode':('code-mode','codemode'),'speckit':('spec-kit','speckit'),'graphify':('graphify',),'antigravity':('antigravity',),'skill':('skills','skill'),'agents':('agents','agent'),'mcp':('mcp',)}
counts=Counter(); seen=0; deadline=time.monotonic()+30; truncated=False
for root,label in roots:
    if not os.path.isdir(root):continue
    stack=[(root,0)]
    while stack:
        if seen>=100000 or time.monotonic()>deadline:truncated=True;break
        path,depth=stack.pop();seen+=1
        try:
            with os.scandir(path) as it: entries=list(it)
        except OSError:counts[label+'_denied']+=1;continue
        names={e.name for e in entries}
        if '.git' in names:counts[label+'_git_roots']+=1
        if {'AGENTS.md','GLOBAL_MEMORY.md'} <= names:counts[label+'_factory_signature']+=1
        if {'AGENTS.md','memory','scripts'} <= names:counts[label+'_factory_structure']+=1
        if {'package.json','server','client'} <= names and 'freellmapi' in path.lower():counts[label+'_freeapi_tree_signature']+=1
        for entry in entries:
            name=entry.name.lower()
            for key,values in needles.items():
                if any(v==name or name.startswith(v+'-') for v in values):counts[label+'_'+key+'_named']+=1
            try: isdir=entry.is_dir(follow_symlinks=False)
            except OSError:continue
            if not isdir or depth>=6 or entry.name in exclude:continue
            if entry.name.startswith('.') and entry.name not in {'.config','.local','.opencode','.claude','.agents','.github'}:continue
            stack.append((entry.path,depth+1))
for root,label in roots:
    for k in ('git_roots','factory_signature','factory_structure','freeapi_tree_signature','freellmapi_named','openmontage_named','hyperframes_named','codemode_named','speckit_named','graphify_named','antigravity_named','skill_named','agents_named','mcp_named','denied'):
        print(label+'_'+k+'='+str(counts[label+'_'+k]))
for name in ('opencode','antigravity','graphify','specify','hyperframes'):
    print('path_'+name+'='+str(bool(shutil.which(name))))
for name,path in {'opencode_config':'.config/opencode','opencode_data':'.local/share/opencode','opencode_sessions':'.local/share/opencode/storage/session','antigravity_config':'.config/Antigravity','antigravity_hidden':'.antigravity','home_agents':'.agents','home_claude':'.claude','bash_history':'.bash_history','zsh_history':'.zsh_history'}.items():
    print('exists_'+name+'='+str(os.path.exists(os.path.join(home,path))))
print('dirs_visited='+str(seen));print('scan_truncated='+str(truncated))
