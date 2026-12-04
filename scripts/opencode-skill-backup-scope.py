"""Physical backup roots for Skill.Info; virtual skills stay in API inventory."""
import os,stat
from pathlib import Path
VIRTUAL='<built-in>'
def physical_roots(items):
 roots=set()
 for item in items:
  location=item.get('location')
  if location==VIRTUAL:continue
  if not isinstance(location,str) or not location or '\0' in location:raise ValueError('Skill has no valid physical location')
  path=Path(location)
  if not path.is_absolute() or '..' in path.parts:raise ValueError('Physical Skill path must be absolute without traversal')
  target=path.resolve(strict=True)
  if not target.is_file():raise ValueError('Physical Skill location must be an existing regular file')
  root=path.parent.resolve(strict=True)
  if root==Path(root.anchor) or not target.is_relative_to(root):raise ValueError('Skill file escapes its backup directory')
  def visit(p,ancestors):
   resolved=p.resolve(strict=True)
   if not resolved.is_relative_to(root):raise ValueError('Skill symlink escapes its backup directory')
   info=resolved.stat()
   if stat.S_ISREG(info.st_mode):return
   if not stat.S_ISDIR(info.st_mode) or resolved in ancestors:raise ValueError('Special file or recursive Skill symlink')
   for child in p.iterdir():visit(child,ancestors|{resolved})
  # Retain the absolute lexical root so the existing backup manifest also
  # fingerprints a safe directory alias, rather than silently losing that link.
  visit(root,set());roots.add(path.parent)
 return roots
def check_boundaries(paths,controller):
 controller=Path(controller).resolve(strict=True)
 for entries in paths.values():
  for path in entries:
   root=Path(path).resolve(strict=True)
   if controller.is_relative_to(root) or root.is_relative_to(controller):raise ValueError('Backup source intersects the controller directory')
