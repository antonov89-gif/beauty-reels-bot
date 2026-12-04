"""Prepare existing dispatch copies; does not execute or authorize maintenance."""
from pathlib import Path
import sys
def stage(path,mode):
 text=path.read_text()
 if mode=='managed':
  anchor='python3 scripts/patch-opencode-state-diff.py "$folder/opencode-managed-transition.py"'
  extra='\ncp scripts/opencode-catalog-consistency.py scripts/opencode-catalog-preflight.py scripts/opencode-state-diff-isolated.py "$folder/"\npython3 scripts/patch-opencode-catalog-consistency.py "$folder/opencode-managed-transition.py"'
 elif mode=='bootstrap':
  anchor='cp "$source_dir/opencode-skill-backup-scope.py" "$input/"'
  extra='\ncp "$source_dir"/{opencode-catalog-consistency,opencode-catalog-preflight,opencode-state-diff-isolated,opencode-state-diff,opencode-managed-transition}.py "$input/"\ncp "$source_dir/opencode-bootstrap-maintenance.py" "$input/opencode-bootstrap-approved.py"'
 else:raise ValueError('Unknown deployment stage')
 if text.count(anchor)!=1 or 'opencode-catalog-preflight' in text:raise ValueError('Unreviewed or already staged dispatch')
 path.write_text(text.replace(anchor,anchor+extra))
if __name__=='__main__':stage(Path(sys.argv[2]),sys.argv[1])
