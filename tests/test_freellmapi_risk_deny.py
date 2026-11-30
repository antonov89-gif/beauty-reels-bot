import importlib.util,sqlite3,tempfile,unittest
from pathlib import Path
s=importlib.util.spec_from_file_location('risk',Path(__file__).resolve().parents[1]/'scripts/freellmapi-risk-deny.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
class RiskTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.db=self.root/'db.sqlite';c=sqlite3.connect(self.db)
  c.executescript('''CREATE TABLE models(id INTEGER PRIMARY KEY,platform TEXT,model_id TEXT,enabled INTEGER);CREATE TABLE api_keys(id INTEGER PRIMARY KEY,platform TEXT,base_url TEXT,enabled INTEGER);CREATE TABLE fallback_config(id INTEGER PRIMARY KEY,model_db_id INTEGER,enabled INTEGER);CREATE TABLE profile_models(id INTEGER PRIMARY KEY,model_db_id INTEGER,enabled INTEGER);INSERT INTO models VALUES(1,'kilo','nvidia/nemotron-3.5-super-vl:free',1),(2,'aihorde','something',1),(3,'openrouter','vendor/KiMi-risk',1);INSERT INTO api_keys VALUES(1,'kilo',NULL,1),(2,'aihorde',NULL,1),(3,'custom','https://oai.aihorde.net/v1',1);INSERT INTO fallback_config VALUES(1,2,1);INSERT INTO profile_models VALUES(1,3,1);''');c.commit();c.close()
 def tearDown(self):self.tmp.cleanup()
 def test_backup_and_deny_with_free_model_preserved(self):
  name,counts=m.apply(self.db,self.root);self.assertEqual(counts,{'models':2,'keys':2});c=sqlite3.connect(self.db);b=sqlite3.connect(self.root/name/'database.sqlite3')
  self.assertEqual(c.execute('select enabled from models order by id').fetchall(),[(1,),(0,),(0,)]);self.assertEqual(b.execute('select count(*) from models where enabled=1').fetchone()[0],3)
  self.assertEqual(c.execute('select enabled from fallback_config').fetchone()[0],0);self.assertEqual(c.execute('select enabled from profile_models').fetchone()[0],0)
  for sql in ("UPDATE models SET enabled=1 WHERE id=2","INSERT INTO models VALUES(4,'kilo','anything-KIMI',1)","UPDATE api_keys SET enabled=1 WHERE id=2","INSERT INTO api_keys VALUES(4,'custom','https://oai.aihorde.net/v1',1)","UPDATE fallback_config SET enabled=1 WHERE id=1","UPDATE profile_models SET enabled=1 WHERE id=1"):
   with self.assertRaises(sqlite3.IntegrityError):c.execute(sql)
  c.execute("UPDATE models SET enabled=1 WHERE id=1");c.close();b.close()
 def test_existing_guard_refuses_repeat(self):
  m.apply(self.db,self.root)
  with self.assertRaisesRegex(RuntimeError,'existing_guard'):m.apply(self.db,self.root)
if __name__=='__main__':unittest.main()
