import os,sys,tempfile,unittest
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'/'studio'))
import private_handoff as h
class PrivateHandoffTests(unittest.TestCase):
 def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.p=Path(self.tmp.name)
 def tearDown(self):self.tmp.cleanup()
 def test_two_agents_handoff_and_history(self):
  t=h.acquire(self.p,'job','arena',now=100);a=h.commit(self.p,'job','arena',t,0,{'status':'unfinished','step':1},now=101);h.release(self.p,'job','arena',t)
  t=h.acquire(self.p,'job','opencode',now=102);self.assertEqual(h.read(self.p,'job')['payload']['step'],1)
  b=h.commit(self.p,'job','opencode',t,1,{'status':'done','step':2},now=103)
  self.assertEqual((a['revision'],b['revision']),(1,2));self.assertEqual(h.read(self.p,'job')['payload']['status'],'done')
  self.assertEqual(oct((self.p/'handoff.sqlite3').stat().st_mode & 0o777),'0o600')
 def test_locked_and_stale_writers_refused(self):
  a=h.acquire(self.p,'job','a',seconds=10,now=100)
  with self.assertRaises(h.LeaseError):h.acquire(self.p,'job','b',now=105)
  b=h.acquire(self.p,'job','b',now=111)
  with self.assertRaises(h.LeaseError):h.commit(self.p,'job','a',a,0,{'x':1},now=112)
  h.commit(self.p,'job','b',b,0,{'x':1},now=112)
  with self.assertRaises(h.Conflict):h.commit(self.p,'job','b',b,0,{'x':2},now=113)
  with self.assertRaises(h.Conflict):h.commit(self.p,'job','b',b,1,{'x':1},now=113)
 def test_renew_and_atomic_checkpoint_handoff(self):
  token=h.acquire(self.p,'job','a',seconds=10,now=100)
  self.assertEqual(h.renew(self.p,'job','a',token,seconds=20,now=105),125)
  with self.assertRaises(h.LeaseError):h.renew(self.p,'job','a','bad',now=106)
  with self.assertRaises(h.Conflict):h.commit(self.p,'job','a',token,1,{'next':'render'},now=107,release_after=True)
  with self.assertRaises(h.LeaseError):h.acquire(self.p,'job','b',now=108)
  h.commit(self.p,'job','a',token,0,{'next':'render'},now=109,release_after=True)
  other=h.acquire(self.p,'job','b',now=110)
  self.assertEqual(h.read(self.p,'job')['payload']['next'],'render')
  with self.assertRaises(h.LeaseError):h.renew(self.p,'job','a',token,now=111)
  with self.assertRaises(h.LeaseError):h.renew(self.p,'job','b',other,now=411)
 def test_concurrent_lease_one_wins(self):
  h.read(self.p,'job')
  def attempt(owner):
   try:h.acquire(self.p,'job',owner);return True
   except h.LeaseError:return False
  with ThreadPoolExecutor(max_workers=2) as ex:results=list(ex.map(attempt,['a','b']))
  self.assertEqual(sum(results),1)
 def test_refuse_git_and_nonprivate(self):
  (self.p/'.git').mkdir()
  with self.assertRaises(ValueError):h.read(self.p,'job')
  os.chmod(self.p,0o755)
  with self.assertRaises(ValueError):h.read(self.p,'job')
 def test_integrity_and_limits(self):
  t=h.acquire(self.p,'job','a')
  with self.assertRaises(ValueError):h.commit(self.p,'job','a',t,0,{'x':'a'*260000})
  h.commit(self.p,'job','a',t,0,{'x':1})
  import sqlite3
  c=sqlite3.connect(self.p/'handoff.sqlite3');c.execute("UPDATE revisions SET payload='{}'");c.commit();c.close()
  with self.assertRaises(ValueError):h.read(self.p,'job')
if __name__=='__main__':unittest.main()
