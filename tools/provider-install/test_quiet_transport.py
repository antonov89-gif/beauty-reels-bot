"""Targeted transport regression only; no OpenCode, model or production state."""
import contextlib,importlib.util,io,json,os,shutil,subprocess,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
spec=importlib.util.spec_from_file_location('quiet_check',HERE/'quiet_check.py');q=importlib.util.module_from_spec(spec);spec.loader.exec_module(q)
path=ROOT/'scripts/stage-opencode-quiet-observation.py'
if not path.exists():path=HERE/'quiet-stage.py'
spec=importlib.util.spec_from_file_location('quiet_stage',path);stage=importlib.util.module_from_spec(spec);spec.loader.exec_module(stage)
class QuietTransport(unittest.TestCase):
 def test_provider_stage_only_two_transport_edits(self):
  with tempfile.TemporaryDirectory() as tmp:
   source=(HERE/'dispatch.sh').read_text();p=Path(tmp)/'dispatch.sh';p.write_text(source);stage.stage(p);text=p.read_text()
   self.assertIn('sleep 3; exec "$@"',text);self.assertIn('quiet-observation-window',text)
   self.assertEqual(text.count('sleep 10'),1);self.assertEqual(text.count('for _ in $(seq 1 90); do'),1)
   self.assertIn('str(root/\'opencode-bootstrap-maintenance.py\')',text)
   subprocess.run(['bash','-n',str(p)],check=True)
 def test_repeated_provider_stage_refused(self):
  with tempfile.TemporaryDirectory() as tmp:
   p=Path(tmp)/'dispatch.sh';shutil.copyfile(HERE/'dispatch.sh',p);stage.stage(p);before=p.read_bytes()
   with self.assertRaises(ValueError):stage.stage(p)
   self.assertEqual(before,p.read_bytes())
 def test_unexpected_provider_stage_refused(self):
  with tempfile.TemporaryDirectory() as tmp:
   p=Path(tmp)/'dispatch.sh';p.write_text((HERE/'dispatch.sh').read_text().replace('seq 1 90','seq 1 89'));before=p.read_bytes()
   with self.assertRaises(ValueError):stage.stage(p)
   self.assertEqual(before,p.read_bytes())
 def fixture(self,root,exit_code):
  root.chmod(0o700)
  (root/'opencode-bootstrap-maintenance.py').write_text("from pathlib import Path\nimport sys\np=Path(__file__).with_name('calls');p.write_text(p.read_text()+'x' if p.exists() else 'x')\nprint('synthetic private checker output')\nassert sys.argv[1]=='check'\nsys.exit("+str(exit_code)+")\n")
 def test_full_check_called_once_after_quiet_delay(self):
  with tempfile.TemporaryDirectory() as tmp,patch.object(q,'time') as wait:
   root=Path(tmp);self.fixture(root,0);result=q.worker(root)
   self.assertEqual(result['status'],'passed');self.assertEqual((root/'calls').read_text(),'x');wait.sleep.assert_called_once_with(3)
   with contextlib.redirect_stdout(io.StringIO()):self.assertEqual(q.read(root),0)
 def test_failed_check_preserved_never_labelled_passed(self):
  with tempfile.TemporaryDirectory() as tmp,patch.object(q,'time'):
   root=Path(tmp);self.fixture(root,17);result=q.worker(root);self.assertEqual(result['status'],'blocked');self.assertEqual(result['returncode'],17)
   self.assertEqual((root/'calls').read_text(),'x');self.assertIn('synthetic private checker output',(root/'check.log').read_text())
   out=io.StringIO()
   with contextlib.redirect_stdout(out):self.assertEqual(q.read(root),1)
   self.assertNotIn('synthetic private checker output',out.getvalue())
 def test_timeout_fails_closed_without_retry(self):
  with tempfile.TemporaryDirectory() as tmp,patch.object(q,'time'),patch.object(q.subprocess,'run',side_effect=subprocess.TimeoutExpired(['checker'],150)) as command:
   result=q.worker(Path(tmp));self.assertEqual(result['status'],'blocked');self.assertEqual(result['error_class'],'TimeoutExpired');command.assert_called_once()
 def test_source_symlink_directory_refused(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);(root/'real').mkdir();(root/'link').symlink_to(root/'real',target_is_directory=True)
   with self.assertRaises(ValueError):q.private(root/'link')
 def test_accepted_check_never_launched_twice(self):
  with tempfile.TemporaryDirectory() as tmp,patch.object(q.subprocess,'Popen') as start,contextlib.redirect_stdout(io.StringIO()):
   q.launch(Path(tmp))
   with self.assertRaises(FileExistsError):q.launch(Path(tmp))
   start.assert_called_once()
 def test_shell_has_no_observer_during_quiet_interval(self):
  text=(HERE/'quiet-preflight.sh').read_text();window=text.split('for quiet_tick in ',1)[1].split('done',1)[0]
  self.assertNotIn('gh ',window);self.assertIn('sleep 5',window);self.assertIn('before-archive|before-apply',text)
  subprocess.run(['bash','-n',str(HERE/'quiet-preflight.sh')],check=True)
if __name__=='__main__':
 os.umask(0o077);unittest.main()
