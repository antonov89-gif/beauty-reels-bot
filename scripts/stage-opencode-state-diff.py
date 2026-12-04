"""Stage the unchanged, rollback-tested diagnostic patch in the existing dispatch."""
from pathlib import Path
import sys

def stage(path):
    text=path.read_text()
    anchor='python3 scripts/patch-opencode-skill-scope.py "$folder/opencode-bootstrap-approved.py" "$folder/opencode-managed-transition.py"'
    addition='\ncp scripts/opencode-state-diff.py "$folder/"\npython3 scripts/patch-opencode-state-diff.py "$folder/opencode-managed-transition.py"'
    if text.count(anchor)!=1 or 'patch-opencode-state-diff.py' in text:
        raise ValueError('Unexpected dispatch; refusing to omit or double-apply diagnostics')
    path.write_text(text.replace(anchor,anchor+addition))

if __name__=='__main__':
    stage(Path(sys.argv[1]))
