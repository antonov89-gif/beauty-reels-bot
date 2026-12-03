import importlib.util,json,os,tempfile,time,unittest
from types import SimpleNamespace
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def load(name):
 import sys
 s=importlib.util.spec_from_file_location(name,ROOT/'scripts'/(name+'.py'));v=importlib.util.module_from_spec(s);sys.modules[name]=v;s.loader.exec_module(v);return v
c=load('opencode-catalog-consistency')
class Tests(unittest.TestCase):
 def test_symlink_dotdot_cannot_hide_a_different_native_mutable_root(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);target=root/'elsewhere/child';target.mkdir(parents=True);(root/'alias').symlink_to(target,target_is_directory=True)
   server=SimpleNamespace(env={'HOME':'/home/codespace'},cwd=Path('/home/codespace/project'),database=lambda:Path('/home/codespace/data/opencode.db'),base=lambda _:root/'alias/../target')
   with self.assertRaisesRegex(c.CatalogError,'Ambiguous'):c.preflight_scope(server,[])
 def test_invalid_cache_cannot_be_mistaken_for_compiled_fallback(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);env,cache=self.setup_fixture(root)
   for raw in ('null','[]','false','{"fixture": NaN}'):
    cache.write_text(raw)
    with self.assertRaises(c.CatalogError):c.Lease(env,root)
    self.assertFalse(c.paths(env)[2].exists())
 def test_native_key_uses_node_lexical_path_not_realpath(self):
  _,cache,lock=c.paths({'HOME':'/home/codespace','XDG_CACHE_HOME':'//home/codespace/.cache/../cache-catalog','XDG_STATE_HOME':'/home/codespace/.state/../state-catalog'})
  self.assertEqual(str(cache),'/home/codespace/cache-catalog/opencode/models.json')
  import hashlib
  self.assertEqual(lock.name,hashlib.sha1(('models-dev:'+str(cache)).encode()).hexdigest()+'.lock')
  self.assertEqual(str(lock.parent),'/home/codespace/state-catalog/opencode/locks')
  with self.assertRaises(c.CatalogError):c.paths({'HOME':'/home/codespace','OPENCODE_MODELS_PATH':''})
  with self.assertRaises(c.CatalogError):c.paths({'HOME':'/home/codespace','OPENCODE_MODELS_PATH':'/home/codespace/alias/../.cache/opencode/models.json'})
 def test_cold_database_or_config_outside_cow_rejected_before_launch(self):
  server=SimpleNamespace(env={'HOME':'/home/codespace'},cwd=Path('/home/codespace/project'),database=lambda:Path('/var/tmp/real.db'),base=lambda _:Path('/home/codespace/.cache'))
  with self.assertRaises(c.CatalogError):c.preflight_scope(server,[])
  server.database=lambda:Path('/home/codespace/.local/share/opencode/opencode.db');server.env['OPENCODE_CONFIG_DIR']='/var/tmp/real-config'
  with self.assertRaises(c.CatalogError):c.preflight_scope(server,[])
 def setup_fixture(self,root):
  env={'HOME':str(root),'OPENCODE_MODELS_URL':'http://127.0.0.1:1234'};_,cache,_=c.paths(env)
  cache.parent.mkdir(parents=True);cache.write_text('{"fixture":{"models":{}}}');return env,cache
 def test_provenance_and_full_equality(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);env,cache=self.setup_fixture(root);before=dict(env)
   lease=c.Lease(env,root);lease.compare({'models':[{'price':1}]},{'models':[{'price':1}]})
   self.assertEqual(lease.sha,c.digest(cache));self.assertEqual(lease.snapshot.stat().st_mode&0o777,0o400)
   self.assertEqual(json.loads((root/'catalog-manifest.json').read_text())['catalog_version'],'sha256:'+lease.sha)
   lease.release();self.assertEqual(env,before);self.assertFalse(lease.lock.exists())
 def test_price_and_order_not_excluded(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);env,_=self.setup_fixture(root);lease=c.Lease(env,root)
   for x,y in (({'price':1},{'price':2}),([1,2],[2,1])):
    with self.assertRaises(c.CatalogError):lease.compare(x,y)
   self.assertTrue((root/'catalog-preflight-diff.json').exists());lease.release()
 def test_busy_native_lease_not_broken(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);env,_=self.setup_fixture(root);lease=c.Lease(env,root)
   with self.assertRaises(c.CatalogError):c.Lease(env,root)
   lease.check();lease.release()
 def test_noncooperative_cache_change_rejected(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);env,cache=self.setup_fixture(root);lease=c.Lease(env,root);cache.write_text('{}')
   with self.assertRaises(c.CatalogError):lease.check()
   lease.release()
 def test_custom_path_fail_closed(self):
  with tempfile.TemporaryDirectory() as tmp:
   env,cache=self.setup_fixture(Path(tmp));env['OPENCODE_MODELS_PATH']=str(cache.parent/'custom.json')
   with self.assertRaises(c.CatalogError):c.paths(env)
 def test_bounded_lease(self):
  with tempfile.TemporaryDirectory() as tmp:
   env,_=self.setup_fixture(Path(tmp))
   with self.assertRaises(c.CatalogError):c.Lease(env,Path(tmp),seconds=1000)
 def test_target_patch_keeps_gate_and_lock_order(self):
  diag=load('patch-opencode-state-diff');patch=load('patch-opencode-catalog-consistency')
  with tempfile.TemporaryDirectory() as tmp:
   path=Path(tmp)/'controller.py';path.write_text((ROOT/'scripts/opencode-managed-transition.py').read_text());diag.patch(path);patch.patch(path);text=path.read_text()
   self.assertLess(text.index('fence.quiesce()'),text.index('catalog=catalog_consistency.Lease'))
   self.assertLess(text.index('catalog_consistency.preflight'),text.index('m.graceful_stop(server)'))
   self.assertIn("if actual!=projects or actual_database!=baseline['database'] or actual_files!=expected:",text)
   self.assertLess(text.index('catalog.release();catalog=None'),text.index("journal['committed']=True"))
   with self.assertRaises(ValueError):patch.patch(path)
 def test_approved_installer_keeps_all_fields_and_restores_lease(self):
  patch=load('patch-opencode-catalog-consistency')
  source=ROOT/'scripts/opencode-bootstrap-approved.py'
  if not source.exists():self.skipTest('Pinned bootstrap staged by CI')
  with tempfile.TemporaryDirectory() as tmp:
   path=Path(tmp)/'approved.py';path.write_text(source.read_text());patch.bootstrap(path);text=path.read_text()
   self.assertIn('if after != projects:',text)
   self.assertIn('Session database differs from backup',text)
   self.assertIn('Memory or configuration differs from backup',text)
   self.assertLess(text.index('catalog_consistency.preflight'),text.index('        graceful_stop(server)'))
   self.assertLess(text.index('catalog_consistency.d.record'),text.index('if after != projects:'))
   with self.assertRaises(ValueError):patch.bootstrap(path)
if __name__=='__main__':unittest.main()
