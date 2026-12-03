"""Apply only the audited Skill-source correction to pinned bootstrap source."""
from pathlib import Path
import sys
def patch(path):
 old=path.read_text()
 anchors=[('audit = module("opencode-state-audit")','audit = module("opencode-state-audit")\nskill_scope = module("opencode-skill-backup-scope")'),
          ('skills.update(Path(item["location"]).parent for item in value if item.get("location"))','skills.update(skill_scope.physical_roots(value))'),
          ('    if any(folder.resolve().is_relative_to(p.resolve()) for entries in paths.values() for p in entries):','    skill_scope.check_boundaries(paths, folder)\n    if any(folder.resolve().is_relative_to(p.resolve()) for entries in paths.values() for p in entries):')]
 for before,after in anchors:
  if old.count(before)!=1:raise ValueError('Pinned bootstrap source no longer matches the audited patch')
  old=old.replace(before,after)
 compile(old,str(path),'exec');path.write_text(old)
def patch_dispatch(path):
 text=path.read_text()
 managed='cp scripts/opencode-admission-fence.py "$folder/"'
 if managed in text:
  if text.count(managed)!=1:raise ValueError('Pinned managed dispatch source differs')
  path.write_text(text.replace(managed,managed+'\ncp scripts/opencode-skill-backup-scope.py "$folder/"\npython3 scripts/patch-opencode-skill-scope.py "$folder/opencode-bootstrap-approved.py" "$folder/opencode-managed-transition.py"'))
  return
 anchor='cp "$source_dir"/{opencode-bootstrap-maintenance,opencode-admission-fence,opencode-codespace-rollout,opencode-binary-maintenance,opencode-state-audit}.py "$input/"'
 if text.count(anchor)!=1:raise ValueError('Pinned dispatch source differs')
 path.write_text(text.replace(anchor,anchor+'\ncp "$source_dir/opencode-skill-backup-scope.py" "$input/"'))
if __name__=='__main__':
 for name in sys.argv[1:]:
  path=Path(name)
  if path.name.endswith('.sh'):patch_dispatch(path)
  elif path.name=='opencode-managed-transition.py':
   text=path.read_text();anchor='    paths=fields(server,contexts,skills,guardian,testing)\n'
   if text.count(anchor)!=1:raise ValueError('Pinned managed controller source differs')
   path.write_text(text.replace(anchor,anchor+'    m.skill_scope.check_boundaries(paths,folder)\n'))
  else:patch(path)
