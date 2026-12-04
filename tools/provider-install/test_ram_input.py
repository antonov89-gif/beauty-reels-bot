import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import ram_input as r
class MemorySafety(unittest.TestCase):
 def test_host_memory_required(self):
  with self.assertRaisesRegex(ValueError,'available RAM'):r.memory_gate('MemAvailable: 1048576 kB\n','max',0)
 def test_cgroup_limit_required(self):
  with self.assertRaisesRegex(ValueError,'cgroup'):r.memory_gate('MemAvailable: 8388608 kB\n',str(4*1024**3),2*1024**3)
 def test_unknown_memory_fails_closed(self):
  with self.assertRaises(ValueError):r.memory_gate('MemTotal: 8388608 kB\n','max',0)
 def test_no_extra_resource_allocation(self):
  value=r.memory_gate('MemAvailable: 8388608 kB\n','max',2*1024**3)
  self.assertEqual(value['tmpfs_limit'],256*1024**2);self.assertEqual(value['required_headroom'],3*1024**3)
 def test_exact_run_boundary(self):
  for run in ('','../root','1/2','１２','1'*21):
   with self.subTest(run=run),self.assertRaises(ValueError):r.target(run)
 def test_existing_input_never_reused(self):
  with patch.object(r,'memory_gate',return_value={}),patch.object(r.os,'geteuid',return_value=0),patch.object(r.Path,'mkdir',side_effect=FileExistsError),patch.object(r.subprocess,'run') as command:
   with self.assertRaises(FileExistsError):r.prepare('123',1000,1000)
   command.assert_not_called()
 def test_only_proven_unlimited_root_accepted(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp)/'cgroup';root.mkdir();membership=Path(tmp)/'membership';mounts=Path(tmp)/'mounts'
   (root/'cgroup.controllers').write_text('cpu memory pids');(root/'memory.current').write_text('123')
   membership.write_text('0::/');mounts.write_text('1 0 0:1 / '+str(root)+' rw - cgroup2 cgroup rw\n')
   self.assertEqual(r.cgroup_limits(root,membership,mounts),('max',123))
   membership.write_text('0::/limited-child')
   with self.assertRaises(ValueError):r.cgroup_limits(root,membership,mounts)
 def test_finite_limit_never_replaced_with_unlimited(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);(root/'memory.max').write_text('4096');(root/'memory.current').write_text('2048')
   membership=root/'membership';membership.write_text('0::/')
   mounts=root/'mounts';mounts.write_text('1 0 0:1 / '+str(root)+' rw - cgroup2 cgroup rw\n')
   self.assertEqual(r.cgroup_limits(root,membership,mounts),('4096',2048))
 def test_legacy_ancestor_headroom_is_not_ignored(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);base=root/'memory';leaf=base/'runner';leaf.mkdir(parents=True)
   for p,limit,used in ((base,4096,4000),(leaf,2048,256)):
    (p/'memory.limit_in_bytes').write_text(str(limit));(p/'memory.usage_in_bytes').write_text(str(used))
   membership=root/'membership';membership.write_text('2:cpu:/\n3:memory:/runner\n')
   mounts=root/'mounts';mounts.write_text('1 0 0:1 / '+str(base)+' rw - cgroup cgroup rw,memory\n')
   self.assertEqual(r.cgroup_limits(root/'unified',membership,mounts),('4096',4000))
 def test_actual_v2_service_membership_and_parent_limit(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);base=root/'cgroup';leaf=base/'system.slice/hosted-compute-agent.service';leaf.mkdir(parents=True)
   (base/'cgroup.controllers').write_text('cpu memory');(base/'memory.current').write_text('10000')
   for p,limit,used in ((leaf.parent,4096,4000),(leaf,2048,256)):
    (p/'memory.max').write_text(str(limit));(p/'memory.current').write_text(str(used))
   membership=root/'membership';membership.write_text('0::/system.slice/hosted-compute-agent.service')
   mounts=root/'mounts';mounts.write_text('1 0 0:1 / '+str(base)+' rw - cgroup2 cgroup rw\n')
   self.assertEqual(r.cgroup_limits(base,membership,mounts),('4096',4000))
if __name__=='__main__':unittest.main()
