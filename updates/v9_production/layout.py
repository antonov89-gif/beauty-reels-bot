"""Locate existing studio layouts without copying, replacing, or installing tools."""
from pathlib import Path

class LayoutError(ValueError):
    pass

def discover(project_root):
    project=Path(project_root).resolve(strict=True)
    candidates=[project, project/'integrations'/'arena-v8']
    matches=[]
    for base in candidates:
        studio=base/'scripts'/'studio'
        if all((studio/f).is_file() for f in ('media.py','subtitle_check.py')):
            matches.append((base,studio))
    if len(matches)>1:
        raise LayoutError('multiple studio layouts found; pass the intended integration directory explicitly')
    if not matches:
        raise LayoutError('existing studio not found in project or integrations/arena-v8')
    return matches[0]
