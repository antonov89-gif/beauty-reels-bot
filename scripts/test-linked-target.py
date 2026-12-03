"""Prove a user-owned managed copy preserves the original multiply linked package."""
import hashlib,importlib.util,os,shutil,sys,tempfile
from pathlib import Path
spec=importlib.util.spec_from_file_location('maintenance',Path(__file__).with_name('opencode-binary-maintenance.py'))
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
stock,candidate=map(lambda p:Path(p).resolve(),sys.argv[1:3])
with tempfile.TemporaryDirectory(prefix='linked-target-review-') as temp:
 root=Path(temp);original=root/'npm-original';original.mkdir()
 first=original/'opencode.exe';second=original/'package-opencode'
 shutil.copy2(stock,first);first.chmod(0o755);os.link(first,second)
 before=(first.stat().st_ino,first.stat().st_nlink,m.sha256(first),m.sha256(second))
 try:
  m.check_target(first)
  raise AssertionError('Multiply linked executable was accepted')
 except ValueError as error:
  assert 'singly linked' in str(error)
 managed=root/'managed';managed.mkdir(mode=0o700)
 target=managed/'opencode';shutil.copy2(first,target);target.chmod(0o755)
 assert m.sha256(target)==m.sha256(first) and target.stat().st_nlink==1
 m.check_target(target)
 print('PASS original two-link target refused; identical one-link managed copy accepted',flush=True)
 expected='938cf18046d56d445f7478cde3ebee3e7218094a5a84cc4472e9bcdcce496478'
 m.apply(target,candidate,expected,root/'backup')
 assert m.sha256(target)==expected
 assert before==(first.stat().st_ino,first.stat().st_nlink,m.sha256(first),m.sha256(second))
 print('PASS approved binary replacement leaves both original hard links byte-identical',flush=True)
 m.rollback(target,root/'backup')
 assert m.sha256(target)==m.sha256(first)
 assert before==(first.stat().st_ino,first.stat().st_nlink,m.sha256(first),m.sha256(second))
 print('PASS rollback restores only managed executable; original package remains unchanged',flush=True)
print('SUMMARY: linked target review OK',flush=True)
