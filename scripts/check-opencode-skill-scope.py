"""Read-only coverage check against the actual existing Codespace inventory."""
import importlib.util,json,os,sys
from pathlib import Path
def mod(name):
 s=importlib.util.spec_from_file_location(name,Path(__file__).with_name(name+'.py'));v=importlib.util.module_from_spec(s);sys.modules[name]=v;s.loader.exec_module(v);return v
t=mod('opencode-managed-transition');m=t.m;r=m.r;scope=m.skill_scope;transport=mod('opencode-orphan-transport')
def main(run):
 os.umask(0o077);server=r.Server.discover();server.health();contexts=r.inventory(server);inventory,roots=m.project_state(server,contexts)
 items=[v for context in inventory.values() for v in context['/skill'].values()]
 physical={Path(v['location']) for v in items if v['location']!='<built-in>'};virtual={v['name'] for v in items if v['location']=='<built-in>'}
 if 'customize-opencode' not in virtual:raise ValueError('Expected builtin no longer available')
 if any(not any(file.resolve().is_relative_to(root.resolve()) for root in roots) for file in physical):raise ValueError('A real Skill is absent from backup coverage')
 guardian=Path(server.env['HOME'])/'.local/bin/opencode-guardian.sh'
 raw={Path(v['location']).parent for v in items}
 old=t.fields(server,contexts,raw,guardian,False);new=t.fields(server,contexts,roots,guardian,False)
 if any(old[k]!=new[k] for k in old if k!='skills'):raise ValueError('Non-Skill backup scope changed')
 scope.check_boundaries(new,r.state_root())
 out={'status':'passed','physical_skill_files':len(physical),'physical_backup_roots':len(roots),'virtual_skills':sorted(virtual),
      'inventory_counts':[len(v['/skill']) for v in inventory.values()],'real_skills_covered':True,'memory_project_config_scopes_unchanged':True,
      'controller_disjoint':True,'physical_files':sorted(map(str,physical)),'backup_roots':{k:list(map(str,v)) for k,v in new.items()}}
 folder=Path.home()/'.local/state/opencode-archive-diagnostics'/run;folder.mkdir(mode=0o700);transport.private_save(folder/'report.json',out)
 print(json.dumps({k:v for k,v in out.items() if k not in ('physical_files','backup_roots')}))
if __name__=='__main__':main(sys.argv[1])
