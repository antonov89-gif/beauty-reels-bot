"""Isolated proof for the proposed, not yet authorized, diagnostic archival."""
from pathlib import Path
import gzip,os,subprocess,tempfile,unittest

class ArchiveFormat(unittest.TestCase):
    def test_preservation_and_negative_checks(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);source=root/'diagnostic';source.mkdir(mode=0o700)
            file=source/'state.json';file.write_bytes(b'private-fixture-only\n');file.chmod(0o600)
            os.utime(file,(1700000000,1700000000))
            os.link(file,source/'hardlink');(source/'symlink').symlink_to('state.json')
            external=root/'outside';external.write_text('never follow this link')
            (source/'external-link').symlink_to(external)
            tar=subprocess.run(['tar','--sort=name','--numeric-owner','--acls','--xattrs','--format=posix','--pax-option=exthdr.name=%d/PaxHeaders/%f,delete=atime,delete=ctime','-C',str(root),'-cf','-','diagnostic'],capture_output=True,check=True).stdout
            archive=root/'diagnostic.tar.gz';archive.write_bytes(gzip.compress(tar,mtime=0,compresslevel=1))
            self.assertEqual(subprocess.run(['tar','--compare','--acls','--xattrs','-zf',str(archive),'-C',str(root)],capture_output=True).returncode,0)
            restore=root/'restore';restore.mkdir()
            subprocess.run(['tar','-xzf',str(archive),'-C',str(restore)],check=True)
            restored=restore/'diagnostic'/'state.json'
            self.assertEqual(restored.read_bytes(),file.read_bytes())
            self.assertEqual(restored.stat().st_mode&0o777,0o600)
            self.assertEqual(restored.stat().st_mtime,1700000000)
            self.assertEqual(restored.stat().st_ino,(restore/'diagnostic'/'hardlink').stat().st_ino)
            self.assertEqual((restore/'diagnostic'/'symlink').readlink(),Path('state.json'))
            self.assertEqual((restore/'diagnostic'/'external-link').readlink(),external)
            self.assertNotIn(b'never follow this link',gzip.decompress(archive.read_bytes()))
            file.write_bytes(b'changed-state\n')
            self.assertNotEqual(subprocess.run(['tar','--compare','--acls','--xattrs','-zf',str(archive),'-C',str(root)],capture_output=True).returncode,0)
            archive.write_bytes(archive.read_bytes()[:-8])
            self.assertNotEqual(subprocess.run(['tar','-tzf',str(archive)],capture_output=True).returncode,0)

if __name__=='__main__':unittest.main()
