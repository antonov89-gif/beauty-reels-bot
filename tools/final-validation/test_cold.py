"""New host handoff gate: never stop on stale/recovered/uncertain readiness."""
import contextlib, importlib.util, io, json, tempfile, time, unittest
from pathlib import Path
from unittest.mock import patch
spec=importlib.util.spec_from_file_location('cold',Path(__file__).with_name('cold.py'))
c=importlib.util.module_from_spec(spec);spec.loader.exec_module(c)
class HandoffGate(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.home=Path(self.tmp.name)
        self.folder=self.home/'.local/state/opencode-cold-validation/123';self.folder.mkdir(parents=True)
        self.ready={'expires_ns':time.time_ns()+90*10**9,'sessions':136,'sha256':c.EXPECTED}
        self.write_ready()
    def tearDown(self):self.tmp.cleanup()
    def write_ready(self):(self.folder/'ready.json').write_text(json.dumps(self.ready))
    def call(self):
        out=io.StringIO()
        with patch.object(c.Path,'home',return_value=self.home),contextlib.redirect_stdout(out):c.ready('123')
        return json.loads(out.getvalue())
    def test_valid_handoff_contains_no_environment(self):
        value=self.call();self.assertEqual(set(value),{'status','backup_verified','sessions','sha256'});self.assertEqual(value['sessions'],136)
    def test_expired_or_too_close_never_stops(self):
        for seconds in (-1,0,14):
            self.ready['expires_ns']=time.time_ns()+seconds*10**9;self.write_ready()
            with self.assertRaises(c.r.Gate):self.call()
    def test_keeper_recovery_invalidates_readiness(self):
        (self.folder/'keeper-closed.json').write_text('{}')
        with self.assertRaises(c.r.Gate):self.call()
    def test_final_result_invalidates_readiness(self):
        (self.folder/'result.json').write_text('{}')
        with self.assertRaises(c.r.Gate):self.call()
    def test_controller_error_invalidates_readiness(self):
        (self.folder/'handoff-error.json').write_text('{}')
        with self.assertRaises(c.r.Gate):self.call()
    def test_missing_or_malformed_readiness_fails_closed(self):
        (self.folder/'ready.json').unlink()
        with self.assertRaises(c.r.Gate):self.call()
        (self.folder/'ready.json').write_text('{')
        with self.assertRaises(ValueError):self.call()
    def test_verified_backup_space_keeps_64_mib(self):
        database=self.home/'db';database.write_bytes(b'd'*100);asset=self.home/'skill';asset.write_bytes(b'a'*200)
        files={'skills':{str(asset):{'sha256':'placeholder'}}}
        for free,allowed in ((300+64*1024**2,True),(299+64*1024**2,False)):
            with patch.object(c.shutil,'disk_usage',return_value=type('Usage',(),{'free':free})()):
                if allowed:c.ensure_backup_space(self.folder,database,files)
                else:
                    with self.assertRaises(c.r.Gate):c.ensure_backup_space(self.folder,database,files)
if __name__=='__main__':unittest.main()
